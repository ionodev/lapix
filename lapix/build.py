"""Builds games: puts the engine, compiled once, beside what game.py makes. Finished games bring their own Python along."""
import contextlib
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor

from . import system

TARGETS = ("linux", "windows", "mac", "web")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = system.CACHE


class BuildError(Exception):
    pass


@contextlib.contextmanager
def _lock(name):
    os.makedirs(CACHE, exist_ok=True)
    with system.locked(os.path.join(CACHE, name + ".lock")):
        yield


def say(*words):
    print("lapix:", *words, file=sys.stderr, flush=True)


# --- Lapix, the engine in engine/ ------------------------------------------

ENGINE = os.path.join(ROOT, "engine")
READY = os.path.join(ROOT, "ready")                          # In a download: what others have to compile, see tools/package.py
OURS = {"lapix", "lapix-debug", "lapix.exe", "lapix-debug.exe", "python312.dll", "python3.dll", "python312._pth", "vcruntime140.dll", "vcruntime140_1.dll", "play.sh", "play.bat", "build.txt", ".lapix", "live.txt", "index.html", "play.js", "lapix.js", "lapix_bg.wasm"}                    # What build.py puts beside a game


def replace(path, content):
    """Writes a file, unless it is the same already."""
    try:
        with open(path, "rb") as file:
            if file.read() == content:
                return
    except FileNotFoundError:
        pass
    with contextlib.suppress(FileNotFoundError):
        os.remove(path)                                       # It may be a link to something that must not change
    with open(path, "wb") as file:
        file.write(content)


def link(source, to):
    """The same file in another place, without copying where the disk can do that."""
    with contextlib.suppress(FileNotFoundError):
        if os.path.samefile(source, to):
            return
        os.remove(to)
    try:
        os.link(source, to)
    except OSError:
        shutil.copy2(source, to)


def _fresh(program):
    """Whether it was made from the engine's code as it is now."""
    sources = [os.path.join(here, name) for folder in ("src", "python") for here, _, names in os.walk(os.path.join(ENGINE, folder)) for name in names]
    sources += [os.path.join(ENGINE, "Cargo.toml"), os.path.join(ENGINE, "build.rs")]
    return os.path.exists(program) and os.path.getmtime(program) >= max(os.path.getmtime(s) for s in sources if os.path.exists(s))


def private():
    """Words for cargo: error messages in the programs name files, and nobody shall read there what somebody's home folder is called."""
    home, crates = os.path.expanduser("~"), os.path.join(os.environ.get("CARGO_HOME") or os.path.expanduser("~/.cargo"), "registry", "src")
    flags = json.dumps(["--remap-path-prefix=%s=%s" % one for one in ((home, "~"), (crates, "crates"), (ROOT, "lapix"))])         # The last one that fits counts
    return [word for target in ("x86_64-unknown-linux-gnu", "x86_64-pc-windows-msvc", "aarch64-apple-darwin", "x86_64-apple-darwin", "wasm32-unknown-unknown") for word in ("--config", "target.%s.rustflags=%s" % (target, flags))]


def _compile(program, *words, into=None):
    """Runs cargo if the engine's code is newer than what was made from it. into: a copy that says how old it is, if several are made in the same place."""
    if _fresh(into or program):
        return False
    if not shutil.which("cargo"):
        raise BuildError("Lapix has to be compiled once, which needs Rust: https://rustup.rs")
    say("Lapix is compiled. That is only needed when the engine itself changed")
    done = subprocess.run(["cargo", "build", "--release", "-j", str(max(2, (os.cpu_count() or 4) // 2)), *private(), *words], cwd=ENGINE, capture_output=True, text=True)
    if done.returncode:
        raise BuildError("Lapix couldn't be compiled:\n" + done.stderr[-3000:])
    os.utime(program)
    return True


def engine(debug=False):
    """The engine's program for this computer. debug: with the debugger in it."""
    if os.path.isdir(READY):
        return os.path.join(READY, system.HERE, system.engine_name(system.HERE, debug))
    program = os.path.join(ENGINE, "target", "release", system.engine_name(system.HERE, debug))
    _compile(program, "--bin", "lapix" + "-debug" * debug, *["--features", "debugger"] * debug)
    return program


def own_shaders(game):
    """The files with shaders of the game's own."""
    return sorted({material["shader"] for world in game.worlds for material in world.materials.values() if material.get("shader")})


def shader_mistakes(game):
    """The same for  lapix check,  which doesn't build the game: what is wrong, a text for each mistake. Nothing if the engine isn't compiled."""
    ready = os.path.isdir(READY)
    program, files = os.path.join(READY, system.HERE, system.engine_name(system.HERE)) if ready else os.path.join(ENGINE, "target", "release", system.engine_name(system.HERE)), own_shaders(game)
    if not files or not ready and not _fresh(program):
        return []
    with tempfile.TemporaryDirectory() as folder:
        for name in files:
            there, content = os.path.join(folder, *name.split("/")), game.companions.get(name)
            os.makedirs(os.path.dirname(there), exist_ok=True)
            if content is None:
                shutil.copyfile(os.path.join(game.folder, name), there)
            else:
                with open(there, "wb") as file:
                    file.write(content)
        with open(os.path.join(folder, "game.json"), "w", encoding="utf-8") as file:
            json.dump({**game.describe(), "things": []}, file)
        done = subprocess.run([program, folder, "--shaders"], capture_output=True, text=True)
    return re.split(r"\n(?=\S)", done.stderr.strip()) if done.returncode else []


def shaders(game, folder, program=None):
    """Tells what is wrong with the game's own shaders, before anybody sees a wrong picture. A game without them doesn't wait for it."""
    if not own_shaders(game):
        return
    done = subprocess.run([program or engine(), folder, "--shaders"], capture_output=True, text=True)
    if done.returncode:
        raise BuildError(done.stderr.strip() or "the shaders of the game couldn't be checked")


def web_engine(falling=False):
    """The folder with the engine for browsers: lapix.js and lapix_bg.wasm. falling: with bodies that fall, which makes it larger to load."""
    if os.path.isdir(READY):
        return os.path.join(READY, "web" + "-bodies" * falling)
    made, out = os.path.join(ENGINE, "target", "wasm32-unknown-unknown", "release", "lapix.wasm"), os.path.join(ENGINE, "target", "web" + "-bodies" * falling)
    if _compile(made, "--lib", "--target", "wasm32-unknown-unknown", "--no-default-features", *["--features", "bodies"] * falling, into=os.path.join(out, "lapix_bg.wasm")):
        tool = shutil.which("wasm-bindgen") or os.path.expanduser("~/.cargo/bin/wasm-bindgen")
        if not os.path.exists(tool):
            raise BuildError("browser games need the tool wasm-bindgen: cargo install wasm-bindgen-cli")
        done = subprocess.run([tool, "--target", "web", "--no-typescript", "--out-dir", out, "--out-name", "lapix", made], capture_output=True, text=True)
        if done.returncode:
            raise BuildError("Lapix couldn't be prepared for browsers:\n" + done.stderr[-3000:])
    return out


SERVE = b"""#!/bin/bash
# Browsers don't load games straight from the disk, so this serves the folder to this computer only. Ctrl+C stops it.
cd "$(dirname "$(realpath "$0")")"
(sleep 1; $(command -v xdg-open || echo open) http://127.0.0.1:8765/) &
exec python3 -m http.server 8765 --bind 127.0.0.1
"""
SERVE_WINDOWS = b"""@echo off\r\ncd /d "%~dp0"\r\nstart http://127.0.0.1:8765/\r\npy -m http.server 8765 --bind 127.0.0.1\r\n"""


PACKED = ".ply", ".solid", ".b3d"                            # Models for browsers are .gz files, see web/play.js


def _packed(folder):
    """Packs the models of a game for browsers. What was packed before is kept beside the cache."""
    kept = os.path.join(CACHE, "packed")
    os.makedirs(kept, exist_ok=True)

    def pack(path):
        with open(path, "rb") as file:
            data = file.read()
        there = os.path.join(kept, hashlib.sha1(data).hexdigest()[:24] + ".gz")
        if not os.path.exists(there):
            replace(there, gzip.compress(data, 6, mtime=0))
        os.remove(path)                                       # In our own folder: another name of the file, or a copy
        with contextlib.suppress(FileNotFoundError):
            os.remove(path + ".gz")
        shutil.copy2(there, path + ".gz")
    paths = [os.path.join(here, name) for here, _, names in os.walk(folder) for name in names if name.endswith(PACKED)]
    with ThreadPoolExecutor(max(1, min(6, (os.cpu_count() or 2) // 2))) as pool:
        list(pool.map(pack, paths))


def can_make(target):
    """Whether everything for games of this kind is here."""
    if target == "web":
        return pythons.ready("web")
    return target == system.NAME or all(os.path.isdir(os.path.join(READY, one)) for one in system.ENGINES.get(target, ("nothing",)))


def make(game, target, to=None, debug=False):
    """Builds a game and returns its folder. to: for a finished game. debug: with the debugger in it (lapix/debug.py)."""
    if debug and (target != system.NAME or to):
        raise ValueError("only games for this computer can be debugged, and finished games never have the debugger")
    if target not in TARGETS:
        raise BuildError("Lapix makes games for %s, not for %s" % (", ".join(TARGETS), target))
    if target not in (system.NAME, "web") and not can_make(target):
        raise BuildError("games for %s need the Lapix that is installed from its download, not the one from the source" % target)
    since, own, web = time.monotonic(), not to, target == "web"
    if web or not own and not os.path.isdir(READY):
        pythons.folder(target)                                # Told before the engine is compiled
    to = to or os.environ.get("LAPIX_AGAIN") or os.path.join(CACHE, "games", re.sub(r"\W+", "_", game.name) + "-" + hashlib.sha1(game.script.encode()).hexdigest()[:8], "lapix" + "-web" * web + "-debug" * debug)
    if os.path.isdir(to) and os.listdir(to) and not os.path.exists(os.path.join(to, ".lapix")):
        raise BuildError("%s has files that Lapix didn't make: choose another folder" % to)
    os.makedirs(to, exist_ok=True)
    replace(os.path.join(to, ".lapix"), b"lapix\n")
    with _lock("build"):
        if web:
            made = web_engine(any(world.falling for world in game.worlds))
            _fill(game, target, to, own)
            _packed(to)
            for part in [os.path.join(made, n) for n in ("lapix.js", "lapix_bg.wasm")] + [os.path.join(ENGINE, "web", n) for n in ("index.html", "play.js")]:
                (link if own else shutil.copy2)(part, os.path.join(to, os.path.basename(part)))
            shutil.copytree(pythons.folder("web"), os.path.join(to, "python"), dirs_exist_ok=True)
            replace(os.path.join(to, "play.sh"), SERVE)
            os.chmod(os.path.join(to, "play.sh"), 0o755)
            replace(os.path.join(to, "play.bat"), SERVE_WINDOWS)
            replace(os.path.join(to, "build.txt"), b"%x\n" % time.time_ns())                # Last: see index.html
        elif own:
            _fill(game, target, to, own)
            program = engine(debug)
            link(program, os.path.join(to, os.path.basename(program)))
            _own_python(to)
        else:
            {"linux": _linux, "windows": _windows, "mac": _mac}[target](game, to)
    if "LAPIX_AGAIN" not in os.environ:
        say("%s: ready for %s in %.1f seconds" % (game.name, target, time.monotonic() - since))
    return to


def _fill(game, target, to, own):
    """Everything of the game itself, and the licences of what comes with it, see tools/licences.py."""
    game.write(to, copy=not own, web=target == "web")
    shaders(game, to)
    if not own:
        with open(os.path.join(ROOT, "LICENSE"), "rb") as ours:
            text = ours.read()
        others = os.path.join(ENGINE, "licences", target + ".txt")
        with open(others if os.path.exists(others) else os.path.join(ENGINE, "licences", "linux.txt"), "rb") as file:
            replace(os.path.join(to, "licences.txt"), text + b"\n" + b"=" * 100 + b"\n\n" + file.read())


def _own_python(to):
    """A game that is tried out uses Python where it is."""
    beside = pythons.beside()
    for path in beside:
        link(path, os.path.join(to, os.path.basename(path)))
    ready, python = os.path.join(READY, system.HERE, "python"), os.path.join(to, "python")
    if not os.path.isdir(ready):
        return
    if system.WINDOWS:                                        # Links need special rights there
        shutil.copytree(ready, python, dirs_exist_ok=True, copy_function=link)
    elif not os.path.lexists(python):
        os.symlink(ready, python)


def _engine_into(where, to):
    """The engine and its Python for a system, as a finished game brings them along."""
    ready = os.path.join(READY, where)
    if os.path.isdir(ready):
        for name in os.listdir(ready):
            if name not in ("python", "window") and not name.startswith(("lapix-debug", "scenery")):
                shutil.copy2(os.path.join(ready, name), os.path.join(to, name))
        shutil.copytree(os.path.join(ready, "python"), os.path.join(to, "python"), dirs_exist_ok=True)
    else:
        shutil.copy2(engine(), to)
        for path in pythons.beside():
            shutil.copy2(path, to)
        shutil.copytree(pythons.folder(system.NAME), os.path.join(to, "python"), dirs_exist_ok=True)


def _linux(game, to):
    _fill(game, "linux", to, False)
    _engine_into("linux", to)
    replace(os.path.join(to, "play.sh"), b'#!/bin/bash\ncd "$(dirname "$(realpath "$0")")"\nexec ./lapix . "$@"\n')
    for name in "lapix", "play.sh":
        os.chmod(os.path.join(to, name), 0o755)


def file_name(game):
    """The game's name, as a file can have it on every system."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", game.name).strip(" .") or "Game"


def _windows(game, to):
    """Its program has the name of the game, and plays what is beside it."""
    _fill(game, "windows", to, False)
    _engine_into("windows", to)
    program = os.path.join(to, file_name(game) + ".exe")
    if os.path.exists(program):
        os.remove(program)
    os.rename(os.path.join(to, "lapix.exe"), program)


MAC_START = """#!/bin/sh
here="$(cd "$(dirname "$0")" && pwd)"
machine="$(uname -m)"; [ -d "$here/$machine" ] || machine="$(ls "$here" | grep -m 1 -E '^(arm64|x86_64)$')"
exec "$here/$machine/lapix" "$here/../Resources/game" "$@"
"""
MAC_ABOUT = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>%(name)s</string>
<key>CFBundleDisplayName</key><string>%(name)s</string>
<key>CFBundleIdentifier</key><string>lapix.%(mark)s</string>
<key>CFBundleExecutable</key><string>start</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>LSMinimumSystemVersion</key><string>11.0</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
"""


def _mac(game, to):
    """GAME.app for both kinds of Macs, and the same as a .zip, which keeps what may be started when it is sent."""
    from xml.sax.saxutils import escape
    name = file_name(game)
    whole = os.path.join(to, name + ".app")
    shutil.rmtree(whole, ignore_errors=True)
    programs, files = os.path.join(whole, "Contents", "MacOS"), os.path.join(whole, "Contents", "Resources", "game")
    os.makedirs(files)
    _fill(game, "mac", files, False)
    for where in system.ENGINES["mac"] if os.path.isdir(READY) else [system.HERE]:
        there = os.path.join(programs, where[4:])
        os.makedirs(there)
        _engine_into(where, there)
        os.chmod(os.path.join(there, "lapix"), 0o755)
    replace(os.path.join(programs, "start"), MAC_START.encode())
    os.chmod(os.path.join(programs, "start"), 0o755)
    replace(os.path.join(whole, "Contents", "Info.plist"), (MAC_ABOUT % {"name": escape(game.name), "mark": re.sub(r"[^a-z0-9]+", "-", game.name.lower()).strip("-") or "game"}).encode())
    zipped(whole, os.path.join(to, name + "-mac.zip"), lambda path: os.path.basename(path) in ("start", "lapix"))


def zipped(folder, to, starts):
    """A folder as a .zip. starts: which files are programs. Windows doesn't know that, and a Mac wants to be told."""
    above = os.path.dirname(folder)
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED) as out:
        for here, folders, names in os.walk(folder):
            folders.sort()
            for name in sorted(names):
                path = os.path.join(here, name)
                about = zipfile.ZipInfo(os.path.relpath(path, above).replace(os.sep, "/"), time.localtime(os.path.getmtime(path))[:6])
                about.create_system, about.external_attr, about.compress_type = 3, (0o100755 if starts(path) else 0o100644) << 16, zipfile.ZIP_DEFLATED
                with open(path, "rb") as file:
                    out.writestr(about, file.read())


from . import pythons  # noqa: E402  (it uses what is above)

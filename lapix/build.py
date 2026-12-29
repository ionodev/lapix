"""Builds games: puts the engine, compiled once, beside what game.py makes. Finished games bring their own Python along."""
import contextlib
import fcntl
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
from concurrent.futures import ThreadPoolExecutor

TARGETS = ("linux", "web")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "lapix")


class BuildError(Exception):
    pass


@contextlib.contextmanager
def _lock(name):
    os.makedirs(CACHE, exist_ok=True)
    with open(os.path.join(CACHE, name + ".lock"), "w") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        yield


def say(*words):
    print("lapix:", *words, file=sys.stderr, flush=True)


# --- Lapix, the engine in engine/ ------------------------------------------

ENGINE = os.path.join(ROOT, "engine")
READY = os.path.join(ROOT, "ready")                          # In a download: what others have to compile, see tools/package.py
OURS = {"lapix", "lapix-debug", "play.sh", "build.txt", ".lapix", "index.html", "play.js", "lapix.js", "lapix_bg.wasm"}                    # What build.py puts beside a game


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
    return [word for target in ("x86_64-unknown-linux-gnu", "wasm32-unknown-unknown") for word in ("--config", "target.%s.rustflags=%s" % (target, flags))]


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
        return os.path.join(READY, "lapix" + "-debug" * debug)
    program = os.path.join(ENGINE, "target", "release", "lapix" + "-debug" * debug)
    _compile(program, "--bin", "lapix" + "-debug" * debug, *["--features", "debugger"] * debug)
    return program


def own_shaders(game):
    """The files with shaders of the game's own."""
    return sorted({material["shader"] for world in game.worlds for material in world.materials.values() if material.get("shader")})


def shader_mistakes(game):
    """The same for  lapix check,  which doesn't build the game: what is wrong, a text for each mistake. Nothing if the engine isn't compiled."""
    ready = os.path.isdir(READY)
    program, files = os.path.join(READY, "lapix") if ready else os.path.join(ENGINE, "target", "release", "lapix"), own_shaders(game)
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
(sleep 1; xdg-open http://127.0.0.1:8765/) &
exec python3 -m http.server 8765 --bind 127.0.0.1
"""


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


def make(game, target, to=None, debug=False):
    """Builds a game and returns its folder. to: for a finished game. debug: with the debugger in it (lapix/debug.py)."""
    if debug and (target != "linux" or to):
        raise ValueError("only games for this computer can be debugged, and finished games never have the debugger")
    if target not in ("linux", "web"):
        raise BuildError("Lapix can't make games for %s yet, only for linux and web" % target)
    since, own = time.monotonic(), not to
    brings = None if target == "linux" and own else pythons.folder(target)       # Told before the engine is compiled
    to = to or os.path.join(CACHE, "games", re.sub(r"\W+", "_", game.name) + "-" + hashlib.sha1(game.script.encode()).hexdigest()[:8], "lapix" + "-web" * (target == "web") + "-debug" * debug)
    if os.path.isdir(to) and os.listdir(to) and not os.path.exists(os.path.join(to, ".lapix")):
        raise BuildError("%s has files that Lapix didn't make: choose another folder" % to)
    os.makedirs(to, exist_ok=True)
    replace(os.path.join(to, ".lapix"), b"lapix\n")
    with _lock("build"):
        if target == "web":
            made = web_engine(any(world.falling for world in game.worlds))
            parts = [os.path.join(made, n) for n in ("lapix.js", "lapix_bg.wasm")] + [os.path.join(ENGINE, "web", n) for n in ("index.html", "play.js")]
        else:
            parts = [engine(debug)]
        game.write(to, copy=not own, web=target == "web")
        shaders(game, to, parts[0] if target != "web" and not debug else None)
        if target == "web":
            _packed(to)
        for part in parts:
            (shutil.copy2 if not own else link)(part, os.path.join(to, os.path.basename(part)))
        if target == "web":
            shutil.copytree(brings, os.path.join(to, "python"), dirs_exist_ok=True)
        elif not own:                                         # A finished game brings its own Python
            shutil.copytree(brings, os.path.join(to, "python"), dirs_exist_ok=True)
        elif os.path.isdir(READY) and not os.path.lexists(os.path.join(to, "python")):
            os.symlink(os.path.join(READY, "python-linux"), os.path.join(to, "python"))
        if not own:                                           # And the licences of all that is in it, see tools/licences.py
            with open(os.path.join(ROOT, "LICENSE"), "rb") as ours, open(os.path.join(ENGINE, "licences", target + ".txt"), "rb") as others:
                replace(os.path.join(to, "licences.txt"), ours.read() + b"\n" + b"=" * 100 + b"\n\n" + others.read())
        if target == "web":                                   # Last: see index.html
            replace(os.path.join(to, "build.txt"), b"%x\n" % time.time_ns())
        replace(os.path.join(to, "play.sh"), SERVE if target == "web" else b'#!/bin/bash\ncd "$(dirname "$(realpath "$0")")"\nexec ./lapix%s . "$@"\n' % (b"-debug" * debug))
        os.chmod(os.path.join(to, "play.sh"), 0o755)
    say("%s: ready for %s in %.1f seconds" % (game.name, target, time.monotonic() - since))
    return to


def start(folder, wait=True):
    program = subprocess.Popen(["bash", os.path.join(folder, "play.sh")])
    if not wait:
        return program
    try:
        return program.wait()
    except KeyboardInterrupt:
        program.terminate()
        return program.wait()


from . import pythons  # noqa: E402  (it uses what is above)

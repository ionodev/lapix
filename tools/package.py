"""Makes the downloads of Lapix, which need neither Rust nor a Python on the computer. Each system makes its own engine, and then one of each kind is put
into all of them, so that everybody can make games for all systems. GitHub does it all: .github/workflows/downloads.yml.

python3 tools/package.py web                           dist/parts/web, web-bodies and python-web
python3 tools/package.py engine PYTHON [ZIG]           dist/parts/SYSTEM: the engine for this computer's system, and the Python that games bring along
python3 tools/package.py app PYTHON WHEELS [ZIG]       dist/lapix-linux.run, lapix-windows.exe or lapix-mac-....dmg, with all parts that are there

PYTHON: the folder of a standalone CPython (python-build-standalone, install_only). WHEELS: a folder with the wheels of numpy and Pillow for it.
ZIG: the folder with zig, and cargo-zigbuild on the PATH: then the engine for Linux runs on every one since 2018."""
import glob
import hashlib
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lapix import build, monaco, pythons, scenery, system  # noqa: E402

ENGINE, DIST = os.path.join(ROOT, "engine"), os.path.join(ROOT, "dist")
PARTS, GLIBC, TARGET = os.path.join(DIST, "parts"), "2.28", "x86_64-unknown-linux-gnu"
LEFT_OUT = {"test", "tests", "idlelib", "tkinter", "turtledemo", "turtle.py", "ensurepip", "lib2to3", "pydoc_data", "__pycache__", "site-packages"}
# Linked into the standalone Python. Their licences are on every Debian and Ubuntu
INSIDE = "libssl3", "libssl3t64", "libsqlite3-0", "libbz2-1.0", "liblzma5", "libffi8", "zlib1g", "libexpat1", "libuuid1"

LAUNCHER = """#!/bin/sh
here="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 exec "$here/ready/cpython/bin/python3" "$here/bin/lapix.py" "$@"
"""
LAUNCHER_WINDOWS = '@set PYTHONNOUSERSITE=1\r\n@set PYTHONDONTWRITEBYTECODE=1\r\n@"%~dp0..\\ready\\cpython\\python.exe" "%~dp0lapix.py" %*\r\n'

INSTALLER = """#!/bin/sh
# Installs Lapix for you alone. Look inside first:  sh FILE --unpack FOLDER
set -e
fail() { echo "lapix: $1" >&2; exit 1; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || fail "this is for Linux on x86-64"
unpack() {
    # First its own Python, which every Linux can unpack, and that does the rest
    tail -c +FIRST "$file" | head -c LONG | tar -xzf - -C "$1" 2> /dev/null &&
    "$1/ready/cpython/bin/python3" -I -c '
import sys, tarfile
with open(sys.argv[1], "rb") as file:
    file.seek(int(sys.argv[3]))
    try:
        with tarfile.open(fileobj=file, mode="r|xz") as rest:
            rest.extractall(sys.argv[2], filter="tar")
    except (EOFError, tarfile.TarError, OSError) as problem:
        sys.exit(1)' "$file" "$1" SECOND
}
file="$0"
if [ "$1" = --unpack ]; then [ -n "$2" ] || fail "where to?"; mkdir -p "$2"; unpack "$2" || fail "this file isn't complete"; exit 0; fi
app="${XDG_DATA_HOME:-$HOME/.local/share}/lapix/app"
rm -rf "$app.new"; mkdir -p "$app.new"
unpack "$app.new" || { rm -rf "$app.new"; fail "this file isn't complete"; }
rm -rf "$app.old"; [ ! -e "$app" ] || mv "$app" "$app.old"
mv "$app.new" "$app"; rm -rf "$app.old"
exec "$app/bin/lapix" install
"""


# One step: it asks nothing, needs no administrator, and can be removed like every program
SETUP = r"""Unicode true
Name "Lapix"
OutFile "{to}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\Lapix"
SetCompressor /SOLID lzma
Icon "{icon}"
UninstallIcon "{icon}"
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles
AutoCloseWindow true
Section
  SetOutPath "$INSTDIR"
  RMDir /r "$INSTDIR\ready"
  RMDir /r "$INSTDIR\lapix"
  File /r "{folder}\*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\Lapix.lnk" "$INSTDIR\ready\cpython\pythonw.exe" '"$INSTDIR\bin\lapix.py"' "$INSTDIR\lapix.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Lapix" "DisplayName" "Lapix"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Lapix" "DisplayVersion" "{version}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Lapix" "Publisher" "Varden Games"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Lapix" "DisplayIcon" "$INSTDIR\lapix.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Lapix" "UninstallString" '"$INSTDIR\uninstall.exe"'
  nsExec::ExecToLog '"$INSTDIR\ready\cpython\python.exe" "$INSTDIR\bin\lapix.py" install'
SectionEnd
Function .onInstSuccess
  IfSilent done
  Exec '"$INSTDIR\ready\cpython\pythonw.exe" "$INSTDIR\bin\lapix.py"'
  done:
FunctionEnd
Section "Uninstall"
  nsExec::ExecToLog '"$INSTDIR\ready\cpython\python.exe" "$INSTDIR\bin\lapix.py" uninstall'
  Delete "$SMPROGRAMS\Lapix.lnk"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Lapix"
  RMDir /r "$INSTDIR"
SectionEnd
"""

MAC_START = """#!/bin/sh
app="$(cd "$(dirname "$0")/../Resources/app" && pwd)"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
exec "$app/ready/cpython/bin/python3" "$app/bin/lapix.py" edit
"""


OLDEST_MAC = 11, 0                                            # As lapix/build.py promises in the Info.plist of games
if system.MAC:                                                # Otherwise everything needs the macOS of the computer that builds it
    os.environ["MACOSX_DEPLOYMENT_TARGET"] = "%d.%d" % OLDEST_MAC


def for_old_macs(folder):
    """Stops if a program or library in this folder needs a newer macOS than OLDEST_MAC."""
    wrong = []
    for here, _, names in os.walk(folder):
        for path in (os.path.join(here, name) for name in names):
            if os.path.islink(path):
                continue
            with open(path, "rb") as file:
                head = file.read(32)
                if head[:4] != b"\xcf\xfa\xed\xfe":
                    continue
                count, long = struct.unpack_from("<2I", head, 16)
                orders, at = file.read(long), 0
            for _ in range(count):
                kind, size = struct.unpack_from("<2I", orders, at)
                if kind in (0x32, 0x24):                      # LC_BUILD_VERSION and the older LC_VERSION_MIN_MACOSX
                    needs = struct.unpack_from("<I", orders, at + (12 if kind == 0x32 else 8))[0]
                    if (needs >> 16, needs >> 8 & 255) > OLDEST_MAC:
                        wrong.append("%s needs macOS %d.%d" % (os.path.relpath(path, folder), needs >> 16, needs >> 8 & 255))
                at += size
    if wrong:
        sys.exit("\n".join(wrong))


def run(*words, **more):
    print("+", *words[:6], flush=True)
    subprocess.run(words, check=True, **more)


def fresh(folder):
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    return folder


def interpreter(python): return os.path.join(python, "python.exe") if system.WINDOWS else os.path.join(python, "bin", "python3")


def web():
    for part, falling in (("web", False), ("web-bodies", True)):
        made, to = build.web_engine(falling), fresh(os.path.join(PARTS, part))
        for file in "lapix.js", "lapix_bg.wasm":
            shutil.copy2(os.path.join(made, file), to)
    shutil.rmtree(os.path.join(PARTS, "python-web"), ignore_errors=True)
    shutil.copytree(pythons.fetch(), os.path.join(PARTS, "python-web"))


def compiled(python, zig):
    """The folder with lapix and lapix-debug."""
    out = os.environ.get("CARGO_TARGET_DIR") or os.path.join(ENGINE, "target", "portable")
    env = {**os.environ, "PYO3_PYTHON": interpreter(python), "CARGO_TARGET_DIR": out}
    made, words = os.path.join(out, "release"), ["cargo", "build"]
    if zig:
        env.update(PATH=zig + os.pathsep + os.environ["PATH"], LAPIX_PORTABLE="1")
        made, words = os.path.join(out, TARGET, "release"), ["cargo", "zigbuild", "--target", TARGET + "." + GLIBC]
    if system.WINDOWS:                                        # Its build looks for Python's library
        env["PATH"] = python + os.pathsep + env["PATH"]
    programs = [os.path.join(made, system.engine_name(system.HERE, debug)) for debug in (False, True)]
    source = [os.path.join(ENGINE, n) for n in ("Cargo.toml", "Cargo.lock", "build.rs")] + [n for part in ("src", "python") for n in glob.glob(os.path.join(ENGINE, part, "**", "*.*"), recursive=True)]
    if not all(map(os.path.exists, programs)) or min(map(os.path.getmtime, programs)) < max(map(os.path.getmtime, source)):
        for more in ["--bin", "lapix"], ["--bin", "lapix-debug", "--features", "debugger"]:
            run(*words, "--release", *(["--offline", "-j", "4"] if zig and "CI" not in os.environ else []), *build.private(), *more, cwd=ENGINE, env=env)
    return programs


def engine(python, zig=None):
    python, to = os.path.abspath(python), fresh(os.path.join(PARTS, system.HERE))
    for path in compiled(python, zig and os.path.abspath(zig)):
        shutil.copy2(path, to)
        if not system.WINDOWS:
            run("strip", *["-x"] * system.MAC, os.path.join(to, os.path.basename(path)))
    own = os.path.join(to, "python")
    os.mkdir(own)
    # Made by the Python that goes into the games, so that it fits. Without lapix/__init__.py, which wants numpy
    code = ("import os, sys, types, shutil; sys.modules['lapix'] = here = types.ModuleType('lapix'); here.__path__ = [%r]; from lapix import pythons; pythons.collect(sys.argv[1]); "
            "[shutil.copy(path, sys.argv[2]) for path in pythons.beside()]" % os.path.join(ROOT, "lapix"))
    run(interpreter(python), "-I", "-c", code, own, to)
    library = os.path.join(to, system.library("scenery"))
    if zig:
        run(os.path.join(os.path.abspath(zig), "zig"), "cc", "-target", "x86_64-linux-gnu." + GLIBC, "-O3", "-shared", "-fPIC", "-s", os.path.join(ROOT, "lapix", "scenery.c"), "-o", library, "-lm")
    else:
        scenery.compile_c(os.path.join(ROOT, "lapix", "scenery.c"), library)
    if system.WINDOWS:                                        # Python looks here for everything else, and nowhere else on the computer
        with open(os.path.join(to, "python312._pth"), "w") as file:
            file.write("python\\python312.zip\npython\n")
    if system.MAC:
        run("swiftc", "-O", "-target", "%s-apple-macosx%d.%d" % (platform.machine(), *OLDEST_MAC), os.path.join(ROOT, "tools", "window.swift"), "-o", os.path.join(to, "window"))
        for name in "lapix", "lapix-debug":
            path = os.path.join(to, name)
            for line in subprocess.run(["otool", "-L", path], capture_output=True, text=True, check=True).stdout.splitlines()[1:]:
                there = line.split()[0]
                if "libpython" in there and not there.startswith("@rpath/"):
                    run("install_name_tool", "-change", there, "@rpath/" + os.path.basename(there), path)
        for path in glob.glob(os.path.join(to, "**", "*"), recursive=True):
            if os.path.isfile(path) and (path.endswith((".dylib", ".so")) or os.path.basename(path) in ("lapix", "lapix-debug", "window")):
                run("codesign", "--force", "--sign", "-", path)            # A Mac with Apple's own chips starts nothing without
    if system.MAC:
        for_old_macs(to)
    print("made", to, os.listdir(to))


def tracked():
    """What is in the repository, without what only its developers need."""
    names = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    return [n for n in names if n and not re.match(r"tests/|tools/|\.git|engine/(src|tests|build\.rs|Cargo\.lock|\.cargo)", n)]


def python_into(python, to, wheels):
    if system.WINDOWS:
        shutil.copytree(python, to, ignore=lambda here, names: [n for n in names if n in LEFT_OUT | {"tcl", "include", "libs", "Scripts"} or n.startswith(("_tkinter", "tcl", "tk", "_test"))])
        library = os.path.join(to, "Lib")
    else:
        version = os.path.basename(glob.glob(os.path.join(python, "lib", "python3.*"))[0])
        os.makedirs(os.path.join(to, "bin"))
        shutil.copy2(os.path.join(python, "bin", version), os.path.join(to, "bin", "python3"))
        library = os.path.join(to, "lib", version)
        shutil.copytree(os.path.join(python, "lib", version), library, symlinks=True, ignore=lambda _, names: [n for n in names if n in LEFT_OUT or n.startswith("config-") or n.startswith("_tkinter")])
        for name in glob.glob(os.path.join(python, "lib", "libpython%s.*" % version[6:])):
            if name.endswith((".so.1.0", ".dylib")):
                shutil.copy2(name, os.path.join(to, "lib"))
    packages = os.path.join(library, "site-packages")
    os.makedirs(packages, exist_ok=True)
    for wheel in sorted(glob.glob(os.path.join(wheels, "*.whl"))):
        with zipfile.ZipFile(wheel) as opened:
            opened.extractall(packages)
    for here, folders, _ in os.walk(packages):
        for name in [f for f in folders if f == "tests"]:
            shutil.rmtree(os.path.join(here, name))
            folders.remove(name)
    with open(os.path.join(to, "licences.txt"), "w", encoding="utf-8") as file:
        with open(next(path for path in (os.path.join(library, "LICENSE.txt"), os.path.join(python, "LICENSE.txt")) if os.path.exists(path)), encoding="utf-8") as own:
            file.write(own.read())
        for name in INSIDE:
            path = "/usr/share/doc/%s/copyright" % name
            if os.path.exists(path):
                file.write("\n%s\n%s\n\n%s" % ("=" * 100, name, open(path, encoding="utf-8").read()))
    return library


def app(python, wheels, zig=None):
    changed = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    if changed:                                               # Otherwise a new file could be missing in it
        raise SystemExit("commit this first:\n" + changed)
    with open(os.path.join(ENGINE, "Cargo.toml"), encoding="utf-8") as file:
        version = re.search(r'^version = "(.+?)"', file.read(), re.M).group(1)
    python, to = os.path.abspath(python), fresh(os.path.join(DIST, "lapix-" + version))
    for path in tracked():
        os.makedirs(os.path.dirname(os.path.join(to, path)), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, path), os.path.join(to, path))
    ready = os.path.join(to, "ready")
    for path in glob.glob(os.path.join(PARTS, "licences", "*.txt")):
        shutil.copy2(path, os.path.join(to, "engine", "licences"))
    for part in sorted(set(os.listdir(PARTS)) - {"licences"}):
        # The debugger and the scenery are only for the system where games are made
        shutil.copytree(os.path.join(PARTS, part), os.path.join(ready, part), ignore=lambda _, names, part=part: [] if part in (system.HERE, "web", "web-bodies", "python-web") else [n for n in names if n.startswith(("lapix-debug", "scenery")) or n == "window"])
        for name in "lapix", "lapix-debug", "window":         # What GitHub keeps between two machines forgets that these are programs
            if os.path.isfile(os.path.join(ready, part, name)):
                os.chmod(os.path.join(ready, part, name), 0o755)
    shutil.copytree(monaco.fetch(), os.path.join(ready, "monaco"))
    library = python_into(python, os.path.join(ready, "cpython"), wheels)
    os.rename(os.path.join(to, "bin", "lapix"), os.path.join(to, "bin", "lapix.py"))
    with open(os.path.join(to, "bin", "lapix.cmd" if system.WINDOWS else "lapix"), "w", newline="") as file:
        file.write(LAUNCHER_WINDOWS if system.WINDOWS else LAUNCHER)
    os.chmod(file.name, 0o755)
    # Compiled in advance, or every command would take two seconds in a folder that can't be written to. What somebody changes is still noticed
    run(interpreter(os.path.join(ready, "cpython")), "-I", "-B", "-m", "compileall", "-q", "-f", "-j", "4", "-s", to, "-p", "lapix", "--invalidation-mode", "checked-hash", library, os.path.join(to, "lapix"), os.path.join(to, "crocotile"))
    home = os.path.expanduser("~").encode()
    tells = [path for here, _, names in os.walk(to) for path in (os.path.join(here, n) for n in names) if not os.path.islink(path) and home in open(path, "rb").read()]
    if tells and "CI" not in os.environ:                      # A machine of GitHub has a home, too, but it is nobody's
        raise SystemExit("these name your home folder: " + ", ".join(tells))
    whole = {"linux": linux, "windows": windows, "mac": mac}[system.NAME](to, version)
    with open(whole, "rb") as file:
        mark = hashlib.sha256(file.read()).hexdigest()
    with open(whole + ".sha256", "w") as file:
        file.write("%s  %s\n" % (mark, os.path.basename(whole)))
    print("%s: %.0f MB, unpacked %.0f MB" % (whole, os.path.getsize(whole) / 1e6, sum(os.lstat(os.path.join(h, f)).st_size for h, _, fs in os.walk(to) for f in fs) / 1e6))


def linux(to, version):
    whole = os.path.join(DIST, "lapix-linux.run")             # Without its number: the address of the newest one stays the same
    neat = lambda one: one.replace(uname="", gname="", uid=0, gid=0, deep=False)
    own = lambda one: one.name.startswith("./ready/cpython") and "site-packages" not in one.name
    with tempfile.TemporaryFile() as small, tempfile.TemporaryFile() as large:
        with tarfile.open(fileobj=small, mode="w:gz") as out:
            out.add(to, ".", filter=lambda one: neat(one) if own(one) or one.name in (".", "./ready") else None)
        with subprocess.Popen(["xz", "-6", "-T4", "-c"], stdin=subprocess.PIPE, stdout=large) as press:
            with tarfile.open(fileobj=press.stdin, mode="w|") as out:
                out.add(to, ".", filter=lambda one: neat(one) if one.isdir() or not own(one) else None)
            press.stdin.close()
        if press.returncode:
            raise SystemExit("xz failed")
        numbers = {"FIRST": 0, "LONG": small.seek(0, 2), "SECOND": 0}
        for _ in range(3):                                                     # The numbers are in the text whose length they tell
            head = INSTALLER
            for word, number in numbers.items():
                head = head.replace(word, str(number))
            numbers.update(FIRST=len(head.encode()) + 1, SECOND=len(head.encode()) + numbers["LONG"])
        with open(whole + ".new", "wb") as file:
            file.write(head.encode())
            for part in small, large:
                part.seek(0)
                shutil.copyfileobj(part, file)
    os.chmod(whole + ".new", 0o755)
    os.replace(whole + ".new", whole)
    return whole


def windows(to, version):
    from PIL import Image
    whole, icon, script = os.path.join(DIST, "lapix-windows.exe"), os.path.join(to, "lapix.ico"), os.path.join(DIST, "setup.nsi")
    with Image.open(os.path.join(ROOT, "lapix", "editor", "static", "icon.png")) as picture:
        picture.resize((256, 256), Image.NEAREST).save(icon, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    text = SETUP
    for word, value in {"to": whole, "icon": icon, "folder": to, "version": version}.items():
        text = text.replace("{%s}" % word, value)
    with open(script, "w", encoding="utf-8-sig") as file:
        file.write(text)
    maker = shutil.which("makensis") or os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "NSIS", "makensis.exe")
    run(maker, "/V2", script)
    return whole


def mac(to, version):
    from PIL import Image
    folder = fresh(os.path.join(DIST, "mac"))
    inside = os.path.join(folder, "Lapix.app", "Contents")
    os.makedirs(os.path.join(inside, "MacOS"))
    os.makedirs(os.path.join(inside, "Resources"))
    shutil.copytree(to, os.path.join(inside, "Resources", "app"), symlinks=True)
    with Image.open(os.path.join(ROOT, "lapix", "editor", "static", "icon.png")) as picture:
        picture.resize((512, 512), Image.NEAREST).save(os.path.join(inside, "Resources", "lapix.icns"))
    with open(os.path.join(inside, "MacOS", "start"), "w") as file:
        file.write(MAC_START)
    os.chmod(file.name, 0o755)
    with open(os.path.join(inside, "Info.plist"), "w") as file:
        file.write((build.MAC_ABOUT % {"name": "Lapix", "mark": "editor"}).replace("<key>CFBundlePackageType", "<key>CFBundleIconFile</key><string>lapix</string>\n<key>CFBundlePackageType"))
    os.symlink("/Applications", os.path.join(folder, "Applications"))
    for_old_macs(folder)
    run("codesign", "--force", "--deep", "--sign", "-", os.path.join(folder, "Lapix.app"))
    whole = os.path.join(DIST, "lapix-%s.dmg" % system.HERE)
    if os.path.exists(whole):
        os.remove(whole)
    run("hdiutil", "create", "-volname", "Lapix", "-srcfolder", folder, "-format", "UDZO", "-ov", whole)
    return whole


if __name__ == "__main__":
    {"web": web, "engine": engine, "app": app}[sys.argv[1]](*sys.argv[2:])

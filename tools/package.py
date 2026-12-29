"""python3 tools/package.py PYTHON ZIG [WHEELS]: makes dist/lapix-linux.run, one file that installs a Lapix which needs neither Rust nor a Python on the computer:  sh lapix-linux.run

PYTHON: the folder of a standalone CPython (python-build-standalone, install_only). ZIG: the folder with zig, and cargo-zigbuild on the PATH.
WHEELS: a folder with the wheels of numpy and Pillow for that Python. The browser engines have to be compiled before: any export for web does it."""
import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lapix import build, monaco, pythons  # noqa: E402

ENGINE, GLIBC, TARGET = os.path.join(ROOT, "engine"), "2.28", "x86_64-unknown-linux-gnu"
LEFT_OUT = {"test", "tests", "idlelib", "tkinter", "turtledemo", "turtle.py", "ensurepip", "lib2to3", "pydoc_data", "__pycache__", "site-packages"}
# Linked into the standalone Python. Their licences are on every Debian and Ubuntu
INSIDE = "libssl3", "libssl3t64", "libsqlite3-0", "libbz2-1.0", "liblzma5", "libffi8", "zlib1g", "libexpat1", "libuuid1"

LAUNCHER = """#!/bin/sh
here="$(dirname "$(dirname "$(readlink -f "$0")")")"
PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 exec "$here/ready/cpython/bin/python3" "$here/bin/lapix.py" "$@"
"""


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


def run(*words, **more):
    subprocess.run(words, check=True, **more)


def compiled(python, zig):
    """The programs, for every Linux that has at least this glibc."""
    out = os.environ.get("CARGO_TARGET_DIR") or os.path.join(ENGINE, "target", "portable")
    env = {**os.environ, "PATH": zig + os.pathsep + os.environ["PATH"], "PYO3_PYTHON": os.path.join(python, "bin", "python3"), "CARGO_TARGET_DIR": out, "LAPIX_PORTABLE": "1"}
    made = os.path.join(out, TARGET, "release")
    source = [os.path.join(ENGINE, n) for n in ("Cargo.toml", "Cargo.lock", "build.rs")] + [n for part in ("src", "python") for n in glob.glob(os.path.join(ENGINE, part, "**", "*.*"), recursive=True)]
    programs = [os.path.join(made, n) for n in ("lapix", "lapix-debug")]
    if all(map(os.path.exists, programs)) and min(map(os.path.getmtime, programs)) > max(map(os.path.getmtime, source)):
        return made
    for words in ["--bin", "lapix"], ["--bin", "lapix-debug", "--features", "debugger"]:
        run("cargo", "zigbuild", "--offline", "--release", "-j", "4", "--target", TARGET + "." + GLIBC, *build.private(), *words, cwd=ENGINE, env=env)
    return made


def tracked():
    """What is in the repository, without what only its developers need."""
    names = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    return [n for n in names if n and not re.match(r"tests/|tools/|\.git|engine/(src|tests|build\.rs|Cargo\.lock|\.cargo)", n)]


def python_into(python, to, wheels):
    version = os.path.basename(glob.glob(os.path.join(python, "lib", "python3.*"))[0])
    os.makedirs(os.path.join(to, "bin"))
    shutil.copy2(os.path.join(python, "bin", version), os.path.join(to, "bin", "python3"))
    library = os.path.join(to, "lib", version)
    shutil.copytree(os.path.join(python, "lib", version), library, symlinks=True, ignore=lambda _, names: [n for n in names if n in LEFT_OUT or n.startswith("config-") or n.startswith("_tkinter")])
    for name in glob.glob(os.path.join(python, "lib", "libpython%s.so.1.0" % version[6:])):
        shutil.copy2(name, os.path.join(to, "lib"))
    packages = os.path.join(library, "site-packages")
    os.makedirs(packages)
    for wheel in sorted(glob.glob(os.path.join(wheels, "*.whl"))) if wheels else []:
        with zipfile.ZipFile(wheel) as opened:
            opened.extractall(packages)
    for here, folders, _ in os.walk(packages):
        for name in [f for f in folders if f == "tests"]:
            shutil.rmtree(os.path.join(here, name))
            folders.remove(name)
    with open(os.path.join(to, "licences.txt"), "w", encoding="utf-8") as file:
        file.write(open(os.path.join(library, "LICENSE.txt"), encoding="utf-8").read())
        for name in INSIDE:
            path = "/usr/share/doc/%s/copyright" % name
            if os.path.exists(path):
                file.write("\n%s\n%s\n\n%s" % ("=" * 100, name, open(path, encoding="utf-8").read()))


def main(python, zig, wheels=None):
    python, zig = os.path.abspath(python), os.path.abspath(zig)
    version = re.search(r'^version = "(.+?)\.0"', open(os.path.join(ENGINE, "Cargo.toml")).read(), re.M).group(1)
    name = "lapix-%s-linux" % version
    to = os.path.join(ROOT, "dist", name)
    changed = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    if changed:                                               # Otherwise a new file could be missing in it
        raise SystemExit("commit this first:\n" + changed)
    programs = compiled(python, zig)
    shutil.rmtree(to, ignore_errors=True)
    for path in tracked():
        os.makedirs(os.path.dirname(os.path.join(to, path)), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, path), os.path.join(to, path))
    ready = os.path.join(to, "ready")
    os.makedirs(ready)
    for program in "lapix", "lapix-debug":
        shutil.copy2(os.path.join(programs, program), ready)
        run("strip", os.path.join(ready, program))
    for part in "web", "web-bodies":
        os.makedirs(os.path.join(ready, part))
        for file in "lapix.js", "lapix_bg.wasm":
            shutil.copy2(os.path.join(ENGINE, "target", part, file), os.path.join(ready, part))
    run(os.path.join(zig, "zig"), "cc", "-target", "x86_64-linux-gnu." + GLIBC, "-O3", "-shared", "-fPIC", "-s", os.path.join(ROOT, "lapix", "scenery.c"), "-o", os.path.join(ready, "scenery.so"), "-lm")
    python_into(python, os.path.join(ready, "cpython"), wheels)
    # The Pythons that finished games bring along: made by the one in the package, so that they fit the programs
    # Without lapix/__init__.py, which wants numpy
    code = "import os, sys, types; sys.modules['lapix'] = here = types.ModuleType('lapix'); here.__path__ = [%r]; from lapix import pythons; os.mkdir(sys.argv[1]); pythons._linux(sys.argv[1])" % os.path.join(ROOT, "lapix")
    run(os.path.join(python, "bin", "python3"), "-I", "-c", code, os.path.join(ready, "python-linux"))
    os.symlink("python-linux", os.path.join(ready, "python"))
    shutil.copytree(pythons.fetch(), os.path.join(ready, "python-web"))
    shutil.copytree(monaco.fetch(), os.path.join(ready, "monaco"))
    os.rename(os.path.join(to, "bin", "lapix"), os.path.join(to, "bin", "lapix.py"))
    with open(os.path.join(to, "bin", "lapix"), "w") as file:
        file.write(LAUNCHER)
    os.chmod(file.name, 0o755)
    # Compiled in advance, or every command would take two seconds in a folder that can't be written to. What somebody changes is still noticed
    run(os.path.join(ready, "cpython", "bin", "python3"), "-I", "-B", "-m", "compileall", "-q", "-f", "-j", "4", "-s", to, "-p", name, "--invalidation-mode", "checked-hash", os.path.join(ready, "cpython", "lib"), os.path.join(to, "lapix"), os.path.join(to, "crocotile"))
    home = os.path.expanduser("~").encode()
    tells = [path for here, _, names in os.walk(to) for path in (os.path.join(here, n) for n in names) if not os.path.islink(path) and home in open(path, "rb").read()]
    if tells:
        raise SystemExit("these name your home folder: " + ", ".join(tells))
    whole = os.path.join(ROOT, "dist", "lapix-linux.run")                      # Without its number: the address of the newest one stays the same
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
    with open(whole, "rb") as file:
        mark = hashlib.sha256(file.read()).hexdigest()
    with open(whole + ".sha256", "w") as file:
        file.write("%s  %s\n" % (mark, os.path.basename(whole)))
    print("%s: %.0f MB, unpacked %.0f MB" % (whole, os.path.getsize(whole) / 1e6, sum(os.lstat(os.path.join(h, f)).st_size for h, _, fs in os.walk(to) for f in fs) / 1e6))


if __name__ == "__main__":
    main(*sys.argv[1:])

"""The Python that finished games bring along, so that players need none: this computer's own for Linux, and Pyodide for browsers. Collected once."""
import hashlib
import io
import os
import py_compile
import shutil
import sys
import sysconfig
import tarfile
import tempfile
import urllib.request
import zipfile

from . import build, system

VERSION = "314.0.8"
ADDRESS = "https://github.com/pyodide/pyodide/releases/download/%s/pyodide-core-%s.tar.bz2" % (VERSION, VERSION)
CHECK = "ff3e5f9d9bc8e98ff30b99515535fc24d375994f47a978c61975d653e162ca37"       # SHA-256
FOLDER = os.path.join(system.DATA, "python")
WEB = "pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"
MODULES = "_json", "_asyncio", "_contextvars", "_decimal", "_queue", "_zoneinfo", "_bz2", "_lzma", "_ctypes", "_multiprocessing", "mmap"
# Built into some Pythons and separate in others
MODULES += ("array", "binascii", "_bisect", "_blake2", "cmath", "_codecs_cn", "_codecs_hk", "_codecs_iso2022", "_codecs_jp", "_codecs_kr", "_codecs_tw", "_csv", "_datetime", "_elementtree", "fcntl", "_heapq", "math",
            "_md5", "_multibytecodec", "_opcode", "_pickle", "_posixshmem", "_posixsubprocess", "pyexpat", "_random", "select", "_sha1", "_sha2", "_sha3", "_socket", "_statistics", "_struct", "unicodedata", "zlib")
LIBRARIES = "libbz2.so.1.0", "libexpat.so.1", "libffi.so.8", "liblzma.so.5", "libz.so.1"
LEFT_OUT = {"test", "tests", "tkinter", "turtle.py", "idlelib", "ensurepip", "venv", "curses", "dbm", "sqlite3", "lib-dynload", "site-packages", "dist-packages", "__pycache__", "pydoc_data", "sitecustomize.py", "lib2to3"}


def ready(target):
    return os.path.isdir(os.path.join(build.READY, "python-" + target)) or os.path.isdir(os.path.join(FOLDER, target))


def beside():
    """What has to lie beside the engine's program and not in python/: Windows looks for Python's library only there."""
    if not system.WINDOWS:
        return []
    ready = os.path.join(build.READY, "windows")
    if os.path.isdir(ready):
        return [os.path.join(ready, name) for name in os.listdir(ready) if name != "python" and not name.endswith(".exe") and not name.startswith("scenery")]
    names = "python%d%d.dll" % sys.version_info[:2], "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"
    return [os.path.join(sys.base_prefix, name) for name in names if os.path.exists(os.path.join(sys.base_prefix, name))]


def folder(target):
    """Where the Python for "web" or for this computer's system is. This one is collected the first time a game is exported."""
    ready = os.path.join(build.READY, "python-web") if target == "web" else os.path.join(build.READY, system.HERE, "python")
    if os.path.isdir(ready):
        return ready
    there = os.path.join(FOLDER, target)
    if not os.path.isdir(there):
        if target == "web":
            raise build.BuildError("browser games bring a Python for browsers along. Get it once with:  lapix get-python")
        _new(there, collect)
    return there


def _new(there, make):
    os.makedirs(FOLDER, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=FOLDER) as work:
        making = os.path.join(work, "new")
        os.mkdir(making)
        make(making)
        os.chmod(making, 0o755)
        shutil.rmtree(there, ignore_errors=True)
        os.rename(making, there)


def _licence():
    """The text of Python's own licence."""
    library = sysconfig.get_paths()["stdlib"]
    for path in (os.path.join(library, "LICENSE.txt"), os.path.join(library, "..", "..", "LICENSE"), os.path.join(sys.base_prefix, "LICENSE.txt"), "/usr/share/doc/python%d.%d/copyright" % sys.version_info[:2]):
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as file:
                return file.read()
    raise build.BuildError("this Python has no licence file, so a game can't bring it along")


def collect(to):
    """The Python that runs this, as small as a game needs it."""
    library = sysconfig.get_paths()["stdlib"]
    if system.WINDOWS:
        parts = os.path.join(sys.base_prefix, "DLLs")
        for name in sorted(os.listdir(parts)):
            if name.split(".")[0] in MODULES or name.startswith(("libffi", "zlib")) and name.endswith(".dll"):
                shutil.copy(os.path.join(parts, name), to)
    else:
        known = sysconfig.get_config_vars()
        places = [os.path.join(known["LIBDIR"], known.get("MULTIARCH") or ""), known["LIBDIR"], os.path.join(sys.base_prefix, "lib")]

        def there(name, needed=True):
            found = next((os.path.join(place, name) for place in places if os.path.exists(os.path.join(place, name))), None)
            if needed and not found:
                raise build.BuildError("%s isn't on this computer. A finished game needs it" % name)
            return found
        shutil.copy(there("libpython%s.dylib" % known["VERSION"] if system.MAC else "libpython%s.so.1.0" % known["VERSION"]), to)
        for name in () if system.MAC else LIBRARIES:
            if there(name, False):
                shutil.copy(there(name), to)
        parts = os.path.join(library, "lib-dynload")
        for name in sorted(os.listdir(parts)):
            if name.split(".")[0] in MODULES:
                shutil.copy(os.path.join(parts, name), to)
    with open(os.path.join(to, "python-license.txt"), "w", encoding="utf-8") as file:
        file.write(_licence())
    with zipfile.ZipFile(os.path.join(to, "python%d%d.zip" % sys.version_info[:2]), "w", zipfile.ZIP_DEFLATED) as out, tempfile.TemporaryDirectory() as work:
        for here, folders, names in os.walk(library):
            folders[:] = sorted(f for f in folders if f not in LEFT_OUT and not f.startswith("config-"))
            for name in sorted(names):
                if name.endswith(".py") and name not in LEFT_OUT:
                    inside = os.path.relpath(os.path.join(here, name), library).replace(os.sep, "/")
                    done = py_compile.compile(os.path.join(here, name), os.path.join(work, "x.pyc"), inside, doraise=True, optimize=0, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                    with open(done, "rb") as file:
                        out.writestr(zipfile.ZipInfo(inside + "c"), file.read(), zipfile.ZIP_DEFLATED)


def fetch(archive=None):
    """Downloads Python for browsers, about 5 MB, unless it is there already. archive: the file, if it was downloaded some other way."""
    if archive is None and os.path.isdir(os.path.join(FOLDER, "web")):
        return os.path.join(FOLDER, "web")
    if archive:
        with open(archive, "rb") as file:
            data = file.read()
    else:
        with urllib.request.urlopen(ADDRESS, timeout=60) as file:
            data = file.read(1 << 26)
    if hashlib.sha256(data).hexdigest() != CHECK:
        raise build.BuildError("this isn't the expected file %s, so it wasn't used" % ADDRESS.rsplit("/", 1)[1])

    def web(to):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:bz2") as opened:
            for name in WEB:
                with open(os.path.join(to, name), "wb") as file:
                    file.write(opened.extractfile("pyodide/" + name).read())
        with open(os.path.join(to, "python-license.txt"), "w", encoding="utf-8") as file:
            file.write("Pyodide %s, Python for the browser. Mozilla Public License 2.0, source: https://github.com/pyodide/pyodide. Python itself:\n%s" % (VERSION, _licence()))
    _new(os.path.join(FOLDER, "web"), web)
    return os.path.join(FOLDER, "web")

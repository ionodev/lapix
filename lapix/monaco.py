"""Monaco, the code editor of VS Code, for the Code page. Fetched once, by  lapix get-monaco  (MIT licence)."""
import base64
import hashlib
import io
import os
import shutil
import tarfile
import urllib.request

from . import build

VERSION = "0.58.0"
ADDRESS = "https://registry.npmjs.org/monaco-editor/-/monaco-editor-%s.tgz" % VERSION
CHECK = "Lj5hlfT4zdM5GSG9VxTHslWnwibGBvO6d9Mq/+9zmb1CkTZnib4+uAZUKl1zg+tMHRgY2OGax6hHKZNBtldR1g=="       # SHA-512
FOLDER = os.path.join(build.READY, "monaco") if os.path.isdir(os.path.join(build.READY, "monaco")) else os.path.join(build.CACHE, "monaco-" + VERSION)
WANTED = "package/min/vs/", "package/LICENSE", "package/ThirdPartyNotices.txt"


def ready():
    return os.path.isfile(os.path.join(FOLDER, "vs", "loader.js"))


def fetch(address=ADDRESS):
    """Downloads it, about 15 MB, unless it is there already."""
    if ready():
        return FOLDER
    with urllib.request.urlopen(address, timeout=60) as file:
        data = file.read(1 << 26)
    if base64.b64encode(hashlib.sha512(data).digest()).decode() != CHECK:
        raise build.BuildError("the downloaded Monaco isn't the expected file, so it wasn't used")
    making = FOLDER + ".new"
    shutil.rmtree(making, ignore_errors=True)
    os.makedirs(making)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        archive.extractall(making, [m for m in archive if m.isfile() and m.name.startswith(WANTED)], filter="data")
    shutil.rmtree(FOLDER, ignore_errors=True)
    os.makedirs(FOLDER)
    os.rename(os.path.join(making, "package", "min", "vs"), os.path.join(FOLDER, "vs"))
    for name in os.listdir(os.path.join(making, "package")):
        if name != "min":
            os.rename(os.path.join(making, "package", name), os.path.join(FOLDER, name))
    shutil.rmtree(making)
    return FOLDER

"""lapix install and lapix uninstall: the command and an entry in the menu, for this user only. What tools/package.py makes calls it after unpacking."""
import os
import shutil
import subprocess

from . import build

DATA = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
APP = os.path.join(DATA, "lapix", "app")                      # Where the download unpacks itself
COMMAND = os.path.expanduser("~/.local/bin/lapix")
MENU = os.path.join(DATA, "applications", "lapix.desktop")
ICON = os.path.join(DATA, "icons", "hicolor", "256x256", "apps", "lapix.png")
ENTRY = """[Desktop Entry]
Type=Application
Name=Lapix
Exec="%s"
Icon=lapix
Categories=Development;Game;
StartupWMClass=lapix
"""


def _tell_the_desktop():
    for words in ["update-desktop-database", os.path.dirname(MENU)], ["gtk-update-icon-cache", "-q", "-t", os.path.join(DATA, "icons", "hicolor")]:
        if shutil.which(words[0]):
            subprocess.run(words, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def install():
    program = os.path.join(build.ROOT, "bin", "lapix")
    if os.path.lexists(COMMAND) and not os.path.islink(COMMAND):
        raise build.BuildError("%s is something else already: move it away first" % COMMAND)
    for path in COMMAND, MENU, ICON:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.lexists(COMMAND):
        os.remove(COMMAND)
    os.symlink(program, COMMAND)
    build.replace(MENU, (ENTRY % program.replace("\\", "\\\\").replace('"', '\\"')).encode())
    with open(os.path.join(build.ROOT, "lapix", "editor", "static", "icon.png"), "rb") as file:
        build.replace(ICON, _square(file.read()))
    _tell_the_desktop()
    known = os.path.dirname(COMMAND) in os.environ.get("PATH", "").split(os.pathsep)
    print("Lapix is installed. Open it from the menu, or with:  %s" % ("lapix" if known else COMMAND))


def _square(data):
    """The icon in the size that its folder says."""
    import io
    from PIL import Image
    made = io.BytesIO()
    Image.open(io.BytesIO(data)).resize((256, 256), Image.NEAREST).save(made, "PNG")
    return made.getvalue()


def uninstall():
    """Your games, their saves and the list of your games stay."""
    if os.path.islink(COMMAND) and os.path.realpath(COMMAND) == os.path.realpath(os.path.join(build.ROOT, "bin", "lapix")):
        os.remove(COMMAND)
    for path in MENU, ICON:
        if os.path.exists(path):
            os.remove(path)
    if os.path.realpath(build.ROOT) == os.path.realpath(APP):
        shutil.rmtree(APP)
    _tell_the_desktop()
    print("Lapix is gone. Your games are still there")

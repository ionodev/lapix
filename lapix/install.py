"""lapix install and lapix uninstall: the command and an entry in the menu, for this user only. The downloads call it after unpacking."""
import os
import shutil
import subprocess

from . import build, system

SHARE = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
APP = os.path.join(SHARE, "lapix", "app")                     # Where the download for Linux unpacks itself
COMMAND = os.path.expanduser("~/.local/bin/lapix")
MENU = os.path.join(SHARE, "applications", "lapix.desktop")
ICON = os.path.join(SHARE, "icons", "hicolor", "256x256", "apps", "lapix.png")
ENTRY = """[Desktop Entry]
Type=Application
Name=Lapix
Exec="%s"
Icon=lapix
Categories=Development;Game;
StartupWMClass=lapix
"""


def install():
    if system.WINDOWS:                                        # The entry in the menu comes from the installer
        _windows_path(True)
        return print("Lapix is installed. A new terminal knows the command  lapix")
    program = os.path.join(build.ROOT, "bin", "lapix")
    if os.path.lexists(COMMAND) and not os.path.islink(COMMAND):
        raise build.BuildError("%s is something else already: move it away first" % COMMAND)
    os.makedirs(os.path.dirname(COMMAND), exist_ok=True)
    if os.path.lexists(COMMAND):
        os.remove(COMMAND)
    os.symlink(program, COMMAND)
    if not system.MAC:                                        # There it is Lapix.app
        for path in MENU, ICON:
            os.makedirs(os.path.dirname(path), exist_ok=True)
        build.replace(MENU, (ENTRY % program.replace("\\", "\\\\").replace('"', '\\"')).encode())
        with open(os.path.join(build.ROOT, "lapix", "editor", "static", "icon.png"), "rb") as file:
            build.replace(ICON, _square(file.read()))
        _tell_the_desktop()
    known = os.path.dirname(COMMAND) in os.environ.get("PATH", "").split(os.pathsep)
    print("Lapix is installed. Open it %swith:  %s" % ("" if system.MAC else "from the menu, or ", "lapix" if known else COMMAND))


def uninstall():
    """Your games, their saves and the list of your games stay."""
    if system.WINDOWS:
        _windows_path(False)
        return print("The command is gone. The rest goes with Windows' own list of programs")
    if os.path.islink(COMMAND) and os.path.realpath(COMMAND) == os.path.realpath(os.path.join(build.ROOT, "bin", "lapix")):
        os.remove(COMMAND)
    for path in MENU, ICON:
        if os.path.exists(path):
            os.remove(path)
    if os.path.realpath(build.ROOT) == os.path.realpath(APP):
        shutil.rmtree(APP)
    if not system.MAC:
        _tell_the_desktop()
    print("Lapix is gone. Your games are still there")


def _tell_the_desktop():
    for words in ["update-desktop-database", os.path.dirname(MENU)], ["gtk-update-icon-cache", "-q", "-t", os.path.join(SHARE, "icons", "hicolor")]:
        if shutil.which(words[0]):
            subprocess.run(words, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _square(data):
    """The icon in the size that its folder says."""
    import io
    from PIL import Image
    made = io.BytesIO()
    Image.open(io.BytesIO(data)).resize((256, 256), Image.NEAREST).save(made, "PNG")
    return made.getvalue()


def _windows_path(there):
    """Adds the folder of the command to this user's list of folders with programs, or takes it out."""
    import ctypes
    import winreg
    mine = os.path.join(build.ROOT, "bin")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            known, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            known, kind = "", winreg.REG_EXPAND_SZ
        folders = [one for one in known.split(";") if one and os.path.normcase(one) != os.path.normcase(mine)]
        winreg.SetValueEx(key, "Path", 0, kind, ";".join(folders + [mine] * there))
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "Environment", 2, 1000, None)        # Programs that run hear of it

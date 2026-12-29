"""python3 tools/try_download.py: installs dist/lapix-... on this computer and uses it as somebody new would: makes, checks, plays and exports a game,
and starts the finished one. For the machines of GitHub, which are empty afterwards."""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
TEST = """
hold("w", 0.4); expect(ask("lapix.player.position")[2] > -45, "walks"); picture("walks")
set("Camera.place", (50, 13, 58)); until("count('Light') == 2", 5); expect(ask("found") == 1, "a light was taken")
lapix_saved = ask("lapix.save('a', 1)"); restart(); expect(ask("lapix.load('a')") == 1, "saved")
"""
bad = []


def run(*words, may_fail=False, **more):
    print("\n+", *[os.path.basename(words[0]), *words[1:]], flush=True)
    done = subprocess.run(words, **more)
    if done.returncode:
        print("ended with", done.returncode, flush=True)
        if not may_fail:
            bad.append(words)
    return done


def installed():
    """The command lapix, after installing."""
    if sys.platform == "win32":
        run(os.path.join(DIST, "lapix-windows.exe"), "/S")
        return os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Lapix", "bin", "lapix.cmd")
    if sys.platform == "darwin":
        there = tempfile.mkdtemp()
        run("hdiutil", "attach", glob.glob(os.path.join(DIST, "lapix-mac-*.dmg"))[0], "-mountpoint", there, "-nobrowse")
        app = os.path.join(tempfile.mkdtemp(), "Lapix.app")
        shutil.copytree(os.path.join(there, "Lapix.app"), app, symlinks=True)
        run("codesign", "--verify", "--deep", app)
        return os.path.join(app, "Contents", "Resources", "app", "bin", "lapix")
    run("sh", os.path.join(DIST, "lapix-linux.run"))
    return os.path.expanduser("~/.local/bin/lapix")


def main():
    lapix, place = installed(), tempfile.mkdtemp()
    os.chdir(place)
    run(lapix, "version")
    run(lapix, "new", "--events", "mine")
    with open("test.py", "w") as file:
        file.write(TEST)
    run(lapix, "check", "mine/game.py")
    run(lapix, "play", "mine/game.py", "test.py")
    targets = [target for target, part in (("linux", "linux"), ("windows", "windows"), ("mac", "mac-arm64"), ("web", "web")) if os.path.isdir(os.path.join(DIST, "parts", part))]
    run(lapix, "export", "mine/game.py", *targets)
    for target in targets:
        print(target, sorted(os.listdir(os.path.join("mine", "export", target)))[:12])
    own = {"win32": "mine/export/windows/mine.exe", "darwin": "mine/export/mac/mine.app/Contents/MacOS/start"}.get(sys.platform, "mine/export/linux/lapix")
    run(os.path.abspath(own), "--pictures", os.path.join(place, "finished"), "60")
    if not os.path.exists("finished_60.png"):
        bad.append("the finished game drew nothing")
    print("\nFAILED: %s" % bad if bad else "\nEverything went well")
    sys.exit(bool(bad))


main()

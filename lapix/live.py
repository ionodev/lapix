"""Changes show in the running game. `lapix run` watches the game's folder: when a file was saved, the same command runs once more in the background,
but only builds the game into the folder where it is played. Then the game takes over what changed, see engine/src/live.rs."""
import os
import re
import subprocess
import sys
import threading
import time

from . import build, system

LEFT_OUT = {"export", "reports", "backups", "pictures", "saved", "__pycache__", "node_modules"}
WRITTEN = ".py", ".frame3d", ".events", ".lapix", ".wgsl"                          # Only people write these. Building may write others


def files(folder):
    """{path: when it was changed, and its size}"""
    found, todo = {}, [folder]
    while todo:
        try:
            for one in os.scandir(todo.pop()):
                if one.name.startswith(".") or one.name in LEFT_OUT:
                    continue
                if one.is_dir(follow_symlinks=False):
                    todo.append(one.path)
                elif not one.name.endswith(("~", ".tmp")):
                    about = one.stat()
                    found[one.path] = about.st_mtime_ns, about.st_size
        except OSError:                                       # It was removed at this moment
            pass
    return found


def mistake(said):
    """The last thing that was said, and if it is Python's, the line of the game where it happened."""
    lines = said.strip().splitlines() or ["it couldn't be built"]
    if any(line.startswith("Traceback") for line in lines):
        spots = [(path, line) for path, line in re.findall(r'^  File "(.+?)", line (\d+)', said, re.M) if not path.startswith((build.ROOT + os.sep, sys.base_prefix + os.sep, "<"))]
        if spots:
            return "%s:%s: %s" % (*spots[-1], lines[-1])
    return "\n".join(lines[-12:])


def build_again(folder):
    """The command that started this game, once more. Gives whether it worked."""
    done = subprocess.run([sys.executable, *sys.orig_argv[1:]], env={**os.environ, "LAPIX_AGAIN": folder}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    if done.returncode:
        print("lapix: the change isn't in the game yet: " + mistake(done.stdout), flush=True)
        return False
    with open(os.path.join(folder, "live.txt"), "w") as file:
        file.write("%d" % time.time_ns())
    return True


def follow(game, folder, program):
    """Until the game ends."""
    before = files(game.folder)
    while program.poll() is None:
        time.sleep(0.3)
        now = files(game.folder)
        if now == before:
            continue
        while True:                                           # Until everything is saved
            time.sleep(0.1)
            later = files(game.folder)
            if later == now:
                break
            now = later
        build_again(folder)
        after = files(game.folder)
        # What was saved while it was built has to come in as well
        before = {path: now.get(path) if path.endswith(WRITTEN) else state for path, state in after.items()}


def is_again():
    return "LAPIX_AGAIN" in os.environ


def again(game, debug=False):
    """What run() does when the game runs already."""
    for rules, script, origin in [one for frame in game.frames for one in frame.scripts]:
        line, name = origin or (1, rules.name)
        try:
            compile("\n" * (line - 1) + script, name, "exec")
        except SyntaxError as problem:
            raise build.BuildError("%s:%d: %s" % (name, problem.lineno or 1, problem.msg)) from None
    build.make(game, system.NAME, debug=debug)
    raise SystemExit(0)


def _repeat(said):
    for line in said:
        sys.stdout.buffer.write(line)
        sys.stdout.flush()


def start(game, folder, **how):
    """Starts a game that was built, and follows what is changed."""
    how["env"] = {**(how.get("env") or os.environ), "LAPIX_LIVE": "1"}
    words = [os.path.join(folder, system.engine_name(system.HERE, "LAPIX_DEBUG" in how["env"])), folder]
    heard = system.WINDOWS and "stdout" not in how                                 # A game has no terminal of its own there
    if heard:
        how.update(stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    program = subprocess.Popen(words, **how)
    if heard:
        threading.Thread(target=_repeat, args=(program.stdout,), daemon=True).start()
    threading.Thread(target=follow, args=(game, folder, program), daemon=True).start()
    return program

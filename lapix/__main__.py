"""lapix                     the editor: your games, levels, code, pictures and playing in one window
lapix new FOLDER          a small game to start from. --events: without code. --ps1: with the look of the first PlayStation
lapix run [--debug] GAME.py  build a game and play it. --debug: watch and change it from the terminal
lapix edit [FILE|FOLDER]     the same, with a game or one file of it: levels/town.frame3d is made if there is none. --browser: in your browser
lapix try LEVEL [FOLDER]     walk around in a level that no game uses yet
lapix check GAME.py          finds mistakes in a second, without building
lapix play GAME.py TEST.py   builds the game and plays it as the test says, without a window (see lapix/play.py). TEST.py can be -
lapix events LIST.events     shows the Python that an event list becomes
lapix features [WORDS]       searches everything a game can do. --rules: only inside the game, --making: only outside, --all: no limit
lapix export GAME.py [linux] [windows] [mac] [web]
lapix assets find WORDS      free pictures, with previews. Then: assets get NUMBER, add, check, credits (see lapix/library.py)
lapix get-python [FILE]      the Python for browser games (7 MB, once). FILE: if you downloaded it yourself
lapix get-monaco             the code editor that the Code page uses (15 MB, once)
lapix link                   lets every Python script of yours  import lapix
lapix install                the command and an entry in the menu, for you only
lapix uninstall              takes them away again, and a Lapix that was installed
lapix version"""
import os
import re
import runpy
import site
import subprocess
import sys

from . import build, check, debug, editor, install, monaco, play, pythons, starter
from .game import Game

def game_in(path):
    """Runs a game's file without its own game.run(), and returns its Game."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    names = runpy.run_path(path, run_name="lapix_game")
    games = [thing for thing in names.values() if isinstance(thing, Game)]
    if not games:
        raise SystemExit("%s makes no Game" % path)
    games[0].folder = os.path.dirname(os.path.abspath(path))
    return games[0]


def main(words):
    command, rest = (words or ["edit"])[0], words[1:]
    if command == "new" and len([w for w in rest if w not in ("--events", "--ps1")]) == 1:
        marks, rest = rest, [w for w in rest if w not in ("--events", "--ps1")]
        path = starter.make(rest[0], "--events" in marks, "--ps1" in marks)
        print("Made {0}. Play it with:  lapix run {0}\nOr open everything in the editor:  lapix edit {1}".format(path, rest[0]))
    elif command == "run" and len(rest) == 1:
        game_in(rest[0]).run()
    elif command == "run" and len(rest) == 2 and rest[0] in ("--debug", "--debug-editor"):
        if rest[0] == "--debug":
            game_in(rest[1]).run(debug=True)
        else:                                                 # How the editor starts it
            debug.serve(*debug.start(game_in(rest[1]), stdin=subprocess.DEVNULL))
    elif command == "play" and len(rest) == 2:
        return play.play(rest[0], rest[1], game_in)
    elif command == "check" and len(rest) == 1:
        found = check.check(rest[0], game_in)
        print("\n".join(map(str, found)) or "No mistakes found")
        return int(any(one["bad"] for one in found))
    elif command == "features":
        from .editor import features
        marks, words = [w for w in rest if w.startswith("--")], [w for w in rest if not w.startswith("--")]
        if set(marks) - {"--rules", "--making", "--all"}:
            raise SystemExit(__doc__)
        print(features.listing(" ".join(words), 10 ** 6 if "--all" in marks else 40, rules=True if "--rules" in marks else False if "--making" in marks else None))
    elif command == "export" and rest:
        print("\n".join(game_in(rest[0]).export(*rest[1:])))
    elif command == "edit" and len([w for w in rest if w != "--browser"]) <= 1:
        editor.edit(*[w for w in rest if w != "--browser"], browser="--browser" in rest)
    elif command == "try" and len(rest) in (1, 2):
        editor.try_out(*rest)
    elif command == "assets":
        from . import library
        return library.main(rest)
    elif command == "get-python" and len(rest) <= 1:
        print("Python for browser games is in", pythons.fetch(*rest))
    elif command == "get-monaco" and not rest:
        print("Monaco is in", monaco.fetch())
    elif command == "events" and len(rest) == 1:
        from . import events
        script, _, mistakes = events.Rules(events.load(rest[0])).write()
        print(script + "".join("event %d: %s\n" % one for one in mistakes), end="")
        return int(bool(mistakes))
    elif command in ("install", "uninstall") and not rest:
        getattr(install, command)()
    elif command in ("version", "--version") and not rest:
        with open(os.path.join(build.ENGINE, "Cargo.toml"), encoding="utf-8") as file:
            print("Lapix", re.search(r'^version = "(.+?)"', file.read(), re.M)[1])
    elif command == "link" and not rest:
        folder = site.getusersitepackages()
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "lapix.pth"), "w") as file:
            file.write(build.ROOT + "\n")
        print("Wrote %s. Delete it to undo this." % file.name)
    else:
        raise SystemExit(__doc__)


def command():
    if sys.stdout is None:                                    # Started from the menu on Windows: nobody reads what it says
        sys.stdout = sys.stderr = open(os.devnull, "w")
    try:
        sys.exit(main(sys.argv[1:]))
    except (build.BuildError, FileExistsError, FileNotFoundError, ValueError) as problem:
        raise SystemExit("lapix: %s" % problem)


if __name__ == "__main__":
    command()

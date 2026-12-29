"""lapix new FOLDER          a small game to start from
lapix run [--debug] GAME.py  build a game and play it. --debug: watch and change it from the terminal
lapix edit [LEVEL|FOLDER]    the editors: levels/town.frame3d is a level, made if there is none
lapix try LEVEL [FOLDER]     walk around in a level that no game uses yet
lapix check GAME.py          finds mistakes in a second, without building
lapix play GAME.py TEST.py   builds the game and plays it as the test says, without a window (see lapix/play.py). TEST.py can be -
lapix features [WORDS]       searches everything a game can do. --rules: only inside the game, --making: only outside, --all: no limit
lapix export GAME.py [linux] [web]
lapix assets find WORDS      free pictures, with previews. Then: assets get NUMBER, add, check, credits (see lapix/library.py)
lapix get-python [FILE]      the Python for browser games (7 MB, once). FILE: if you downloaded it yourself
lapix get-monaco             the code editor that the Code page uses (15 MB, once)
lapix link                   lets every Python script of yours  import lapix"""
import os
import runpy
import shlex
import shutil
import site
import subprocess
import sys

from . import build, check, debug, editor, monaco, play, pythons
from .game import Game

STARTER = '''"""A small game: walk with W A S D and the mouse, and collect the lights."""
from lapix import *

game = Game({name!r}, 960, 540)
world = World(game.frame, background=(24, 28, 52), ambient=(70, 74, 100), fog=(120, 420))
grass = world.add_material("grass", (70, 104, 72))
brick = world.add_material("brick", (150, 92, 74))
wood = world.add_material("wood", (140, 108, 70))
shine = world.add_material("shine", (255, 210, 110), glow=(200, 150, 60))

ground = world.add_ground("Ground", 400, 400, material=grass)
house = world.add_box("House", (60, 36, 40), at=(-30, 18, 70), material=brick)
crates = world.add_box("Crate", (9, 9, 9), at=[(24, 4.5, 30), (34, 4.5, 34), (28, 13.5, 32)], material=wood)      # Several places make copies
world.add_sphere("Light", 2.5, at=[(50, 9, 60), (-70, 9, 20), (10, 9, 120)], material=shine)
world.add_light("Lamp", at=(0, 60, 20), colour=(255, 214, 160), reach=260)
world.add_textbox("Hint", 12, 12, 190, 24)

world.camera.look((0, 13, -50), (0, 13, 0))                 # Where the player starts, and looks
world.first_person(ground, house, crates, speed=40)          # What stops the player
world.add_python("Rules", "rules.py")

if __name__ == "__main__":
    game.run()
'''


RULES = '''"""What happens in the game. This runs inside it, 60 times a second."""
import lapix
found = 0


@lapix.at_start
def begin():
    lapix.text("Hint").write("Collect the {gold}lights{}")


@lapix.every_frame
def update():
    global found
    x, y, z = lapix.player.position
    for light in lapix.objects["Light"]:
        light.yaw += 2
        if abs(light.x - x) < 8 and abs(light.z - z) < 8:
            light.destroy()
            found += 1
            lapix.text("Hint").write("Found: %d of 3" % found if found < 3 else "{gold}All found!{}")
'''


def guide():
    """What a language model has to know to work on a game. No model has learnt Lapix."""
    here = os.path.dirname(os.path.abspath(__file__))
    command = "lapix" if shutil.which("lapix") else os.path.join(os.path.dirname(here), "bin", "lapix")
    with open(os.path.join(here, "AGENTS.template.md"), encoding="utf-8") as file:
        return file.read().replace("{lapix}", shlex.quote(command))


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
    command, rest = (words or [""])[0], words[1:]
    if command == "new" and len(rest) == 1:
        os.makedirs(rest[0], exist_ok=True)
        path = os.path.join(rest[0], "game.py")
        for name, text in ("game.py", STARTER.format(name=os.path.basename(os.path.abspath(rest[0])))), ("rules.py", RULES), ("AGENTS.md", guide()):
            with open(os.path.join(rest[0], name), "x", encoding="utf-8") as file:
                file.write(text)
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
    elif command == "edit" and len(rest) <= 1:
        editor.edit(*rest)
    elif command == "try" and len(rest) in (1, 2):
        editor.try_out(*rest)
    elif command == "assets":
        from . import library
        return library.main(rest)
    elif command == "get-python" and len(rest) <= 1:
        print("Python for browser games is in", pythons.fetch(*rest))
    elif command == "get-monaco" and not rest:
        print("Monaco is in", monaco.fetch())
    elif command == "link" and not rest:
        folder = site.getusersitepackages()
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "lapix.pth"), "w") as file:
            file.write(build.ROOT + "\n")
        print("Wrote %s. Delete it to undo this." % file.name)
    else:
        raise SystemExit(__doc__)


def command():
    try:
        sys.exit(main(sys.argv[1:]))
    except (build.BuildError, FileExistsError, FileNotFoundError, ValueError) as problem:
        raise SystemExit("lapix: %s" % problem)


if __name__ == "__main__":
    command()

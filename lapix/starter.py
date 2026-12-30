"""What a new game begins with."""
import os
import shlex
import shutil

from . import frame3d, project

STARTER = '''"""A small game: walk with W A S D and the mouse, and collect the lights."""
from lapix import *

game = Game({name!r}, 960, {high}{look})
world = game.open_frame("levels/start.frame3d")            # Made in the editor: lapix edit
{rules}

if __name__ == "__main__":
    game.run()
'''

OPENS = '''"""A small game: walk with W A S D and the mouse, and collect the lights."""
from lapix import *

game = open_game("game.lapix")                             # Its frames and their events, made in the editor: lapix edit
{rules}
if __name__ == "__main__":
    game.run()
'''

IN_PYTHON = """world.add_textbox("Hint", 12, 12, 190, 24)
world.add_python("Rules", "rules.py")"""
IN_EVENTS = 'world.add_events("rules.events")'

EVENTS = {
    "values": {"found": 0},
    "texts": {"Hint": [12, 12, 190, 24]},
    "events": [
        {"if": [{"is": "start"}], "do": [{"do": "write", "text": "Hint", "words": "Collect the {gold}lights{}"}]},
        {"if": [{"is": "always"}], "do": [{"do": "turn", "thing": "Light", "speed": "120"}]},
        {"if": [{"is": "near", "thing": "Light", "far": "10", "to": "Player"}],
         "do": [{"do": "destroy", "thing": "Light"}, {"do": "add", "value": "found", "number": "1"}, {"do": "write", "text": "Hint", "words": "Found: {found} of 3"}]},
        {"if": [{"is": "count", "thing": "Light", "how": "=", "number": "0"}, {"is": "once"}], "do": [{"do": "write", "text": "Hint", "words": "{gold}All found!{}"}]}]}

LEVEL = {
    "world": {"background": [24, 28, 52], "ambient": [70, 74, 100], "fog": [120, 420]},
    "camera": {"at": [0, 14, -50], "turned": [0, 0]},
    "player": {"speed": 40},
    "materials": {"grass": {"colour": [70, 104, 72]}, "brick": {"colour": [150, 92, 74]}, "wood": {"colour": [140, 108, 70]}, "shine": {"colour": [255, 210, 110], "glow": [200, 150, 60]}},
    "objects": {
        "Ground": {"kind": "ground", "width": 400, "depth": 400, "material": "grass", "solid": "still"},
        "House": {"kind": "box", "size": [60, 36, 40], "material": "brick", "solid": "still"},
        "Crate": {"kind": "box", "size": [9, 9, 9], "material": "wood", "solid": "still"},
        "Light": {"kind": "sphere", "radius": 2.5, "material": "shine"},
        "Lamp": {"kind": "light", "colour": [255, 214, 160], "reach": 260}},
    "things": [
        {"object": "Ground", "at": [0, 0, 0]}, {"object": "House", "at": [-30, 18, 70]}, {"object": "Lamp", "at": [0, 60, 20]},
        *({"object": "Crate", "at": at} for at in ([24, 4.5, 30], [34, 4.5, 34], [28, 13.5, 32])),
        *({"object": "Light", "at": at} for at in ([50, 9, 60], [-70, 9, 20], [10, 9, 120]))]}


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


def script(name, events=False, ps1=False):
    """game.py of a new game."""
    return STARTER.format(name=name, high=720 if ps1 else 540, look=", ps1=True" if ps1 else "", rules=IN_EVENTS if events else IN_PYTHON)


def make(folder, events=False, ps1=False):
    """A small game to start from, with its rules in Python or as an event list. Nothing that is there already is overwritten."""
    from . import events as lists
    os.makedirs(folder, exist_ok=True)
    name = os.path.basename(os.path.abspath(folder))
    os.makedirs(os.path.join(folder, "levels"), exist_ok=True)
    whole = project.text({"name": name, "window": [960, 720 if ps1 else 540], "look": "ps1" if ps1 else "plain", "frames": [{"file": "levels/start.frame3d", "title": "Start", "events": ["rules.events"] if events else []}]})
    opens = OPENS.format(rules="" if events else "world = game.worlds[0]                                      # Of the first frame\n%s\n" % IN_PYTHON)
    for file, text in ("game.py", opens), ("game.lapix", whole), ("rules.events", lists.text(EVENTS)) if events else ("rules.py", RULES), ("levels/start.frame3d", frame3d.text(LEVEL)), ("AGENTS.md", guide()):
        with open(os.path.join(folder, file), "x", encoding="utf-8") as made:
            made.write(text)
    return os.path.join(folder, "game.py")

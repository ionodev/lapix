"""Whether one word switches the look of the first PlayStation on, and the same game works without it."""
import os
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
from lapix import Game, World  # noqa: E402
from scenery_test import ROOM, scene  # noqa: E402


def make(folder, **how):
    game = Game("Room", 960, 720, folder=folder, **how)
    world = World(game.frame, background=(74, 60, 66), fog=(90, 400), far=900)
    stone = world.add_material("stone", picture="wall.png", lit=False)
    skin = world.add_material("skin", picture="wall.png")
    glow = world.add_material("glow", colour=(255, 180, 90), lit=False, blend="add")
    room = world.add_model("Room", "s.ply", material=stone, solid="s.solid")
    world.add_box("Crate", 6, at=(10, 3, 10), material=stone)        # The same material on something else
    world.add_box("Block", 6, at=(-10, 3, 10), material=skin)
    world.add_billboard("Glow", 10, 10, at=[(0, 20, 0), (5, 20, 0)], material=glow)
    world.add_light("Lamp", (0, 30, 0), (255, 200, 150), 80)
    world.camera.look((0, 14, -30), (0, 14, 30))
    world.first_person(room, height=14, step=4)
    world.add_python("Rules", "def every_frame(): pass")
    game.pack()
    return game, world, game._needed_files()


with tempfile.TemporaryDirectory() as folder:
    scene(folder, ROOM)
    Image.fromarray(np.random.RandomState(1).randint(0, 255, (32, 32, 3), "uint8")).save(os.path.join(folder, "wall.png"))
    game, world, files = make(folder)
    assert game.size == (960, 720) and world.ps1 is None and not any("ps1" in name for name in files), "the modern look changed"
    game, world, files = make(folder, ps1=True)
    kinds = {name: how["kind"] for name, how in world.ps1._materials.items()}
    print(game.size, kinds)
    assert tuple(game.size) == (320, 240)
    assert kinds == {"stone": "scenery", "skin": "shape", "glow": "shape", "stone (shape)": "shape"}
    data = files["s.ps1.ply"]
    if isinstance(data, str):                               # A file that was prepared before
        with open(data, "rb") as file:
            data = file.read()
    data = data() if callable(data) else data
    assert len(data) > 1000 and b"ply" in data[:10]
print("OK")

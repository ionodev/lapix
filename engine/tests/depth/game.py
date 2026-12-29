"""Things that lie close to others: a rug a hair over the floor, a sign a hair before a wall, and one right in it. depth_play.py looks at
them from many places: nothing of what is behind may come through."""
import os
import sys

import numpy as np

from lapix import *

FOLDER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(FOLDER, "..", "..", "..", "crocotile"))
from crocotile import write_ply  # noqa: E402


def model(name, *quads):
    corners, triangles = [], []
    for four, normal, colour in quads:
        n = len(corners)
        corners += [(p, normal, tuple(v / 255 for v in colour), uv) for p, uv in zip(four, ((0, 0), (0, 1), (1, 1), (1, 0)))]
        triangles += [(n, n + 2, n + 1), (n, n + 3, n + 2)]
    write_ply(os.path.join(FOLDER, name), corners, triangles)


GREEN, RED, BLUE = (0, 120, 0), (120, 0, 0), (0, 0, 120)
flat = lambda x0, x1, z0, z1, y, colour: ([(x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)], (0, 1, 0), colour)
wall = lambda x0, x1, y0, y1, z, colour: ([(x0, y0, z), (x0, y1, z), (x1, y1, z), (x1, y0, z)], (0, 0, -1), colour)
model("room.ply", flat(-300, 300, -100, 900, 0, GREEN), wall(-300, 300, 0, 120, 900, GREEN), flat(-60, 60, 0, 700, 0.1, RED), wall(-80, -20, 30, 90, 899.9, RED), wall(20, 80, 30, 90, 900, BLUE))
np.array([[0, -300, 0, -100, -300, 0, 900, 300, 0, 900], [0, -300, 0, -100, 300, 0, 900, 300, 0, -100]], "<f4").tofile(os.path.join(FOLDER, "room.solid"))
game = Game("Depth", 960, 720, ps1="draft")
world = World(game.frame, background=(0, 0, 0), ambient=(255, 255, 255), far=2000)
world.add_material("plain", colour=(255, 255, 255), lit=False)
room = world.add_model("Room", "room.ply", material="plain", solid="room.solid", still=True)
world.camera.look((0, 13, 0), (0, 13, 40))
world.first_person(room, speed=26, run=90, jump=0, height=13, step=3, ghosts=True)
world.add_python("Rules", "import lapix\n\n@lapix.every_frame\ndef update():\n    pass\n")

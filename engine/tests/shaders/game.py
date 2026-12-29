"""A game's own shaders: water, a television and a wall that burns away. shaders_play.py tries it. LOOK=ps1 shows it in the other look, LOOK=none leaves the shaders out."""
import os

import numpy as np
from PIL import Image, ImageFilter

from lapix import *

LOOK = os.environ.get("LOOK", "plain")
FOLDER = os.path.dirname(os.path.abspath(__file__))


def clouds(seed, size=64):
    """Soft noise that repeats without a seam."""
    a = np.random.default_rng(seed).random((size, size))
    tiled = Image.fromarray((np.tile(a, (3, 3)) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(3)).crop((size, size, 2 * size, 2 * size))
    b = np.asarray(tiled, float)
    return Image.fromarray(((b - b.min()) / (b.max() - b.min()) * 255).astype("uint8")).convert("RGB")


bars = Image.new("RGB", (64, 48))
for n, tone in enumerate(((235, 235, 235), (230, 220, 60), (70, 210, 220), (70, 200, 80), (210, 70, 200), (220, 60, 50), (60, 70, 210), (20, 20, 20))):
    bars.paste(tone, (n * 8, 0, n * 8 + 8, 48))
game = Game("Shaders", 960, 720, folder=FOLDER, ps1="warn" if LOOK == "ps1" else False)
world = World(game.frame, background=(30, 34, 50), ambient=(90, 90, 100), fog=(200, 700), smooth_edges=4)
own = lambda file, **values: dict(shader="shaders/%s.wgsl" % file, values=values) if LOOK != "none" else {}
world.add_material("floor", (120, 110, 100))
world.add_material("water", picture=clouds(1), **own("water", high=2.5, fast=1, deep=(0.05, 0.16, 0.25)))
world.add_material("screen", picture=bars, both_sides=True, **own("television", broken=0))
world.add_material("paper", picture=clouds(2), both_sides=True, **own("dissolve", gone=0, ember=(1, 0.55, 0.1)))
world.add_material("red", (210, 70, 60))
world.add_ground("Floor", 300, 300, (0, -8, 60), "floor")
world.add_ground("Pond", 90, 60, (-40, 4, 55), "water", repeat=2, tiles=24)
world.add_box("Set", (34, 27, 14), (28, 14, 58), "red")
world.add_billboard("Screen", 28, 21, (28, 14, 44), "screen")
world.add_box("Paper", (26, 30, 1), (62, 16, 52), "paper")
world.add_light("Lamp", (10, 60, 10), (255, 240, 210), 200)
world.camera.look((0, 30, -30), (8, 8, 50))
world.add_python("Rules", """
import lapix

water, screen, paper = (lapix.materials[name] for name in ("water", "screen", "paper"))
""" if LOOK != "none" else "import lapix\n")
if __name__ == "__main__":
    game.run()

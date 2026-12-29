"""Everything new at once: particles, water, words in the world, lamps and sounds. effects_play.py tries it. LOOK=ps1 shows it in the other look."""
import math
import os
import wave

from PIL import Image, ImageDraw, ImageFilter

from lapix import *

FOLDER = os.path.dirname(os.path.abspath(__file__))
if not os.path.exists(os.path.join(FOLDER, "beep.wav")):
    with wave.open(os.path.join(FOLDER, "beep.wav"), "wb") as sound:
        sound.setparams((1, 2, 22050, 0, "NONE", ""))
        sound.writeframes(b"".join(int(9000 * math.sin(n / 8)).to_bytes(2, "little", signed=True) for n in range(44100)))
tiles = Image.new("RGB", (64, 64), (200, 190, 160))
for n in range(0, 64, 16):
    ImageDraw.Draw(tiles).line((0, n, 64, n), (110, 90, 70))
    ImageDraw.Draw(tiles).line((n, 0, n, 64), (110, 90, 70))
glow = Image.new("L", (64, 64))
ImageDraw.Draw(glow).ellipse((10, 10, 54, 54), 255)
dot = Image.new("RGBA", (64, 64), (255, 255, 255, 0))
dot.putalpha(glow.filter(ImageFilter.GaussianBlur(7)))
game = Game("Effects", 960, 720, ps1="warn" if os.environ.get("LOOK") == "ps1" else False)
world = World(game.frame, background=(40, 45, 70), ambient=(60, 60, 70), fog=(200, 900), smooth_edges=4)
world.add_material("tiles", picture=tiles)
world.add_material("dot", picture=dot, lit=False, blend="add")
world.add_material("smoke", picture=dot, lit=False, blend="picture")
world.add_material("water", picture=Image.new("RGBA", (8, 8), (60, 120, 170, 150)), blend="picture", shiny=30)
world.add_material("red", colour=(220, 60, 50), shiny=30)
world.add_ground("Floor", 200, 200, (0, 0, 0), "tiles", repeat=10)
world.add_sphere("Ball", 7, (0, 7, 40), "red")
world.add_water("Pond", 60, 60, (55, 2, 30), "water", waves=2, length=30)
world.add_particles("Fire", (-30, 2, 20), "dot", 60, (0.5, 1), 22, size=(6, 9), colours=((255, 120, 30), (255, 200, 80)), source=("ring", 3, 2))
world.add_particles("Smoke", (-60, 2, 40), "smoke", 20, (2, 3), 12, size=(5, 8), colours=((90, 90, 90), (130, 130, 130)), grow=3, turn=40)
world.add_particles("Sparks", (0, 20, 10), "dot", 0, (1, 1), 40, spread=180, size=(2, 3), gravity=60)
world.add_text("Sign", "Harbour\n22:30 ÆØÅ", (0, 24, 40), 26, (255, 230, 120))
world.add_light("Lamp", (-30, 14, 20), (255, 150, 60), 70, moving=True)
world.add_light("Torch", (40, 40, 0), (180, 200, 255), 120, cone=50, moving=True)
world.add_sun("Moon", (1, -2, 1), (30, 35, 60))
world.camera.look((0, 30, -60), (0, 12, 30))
game.add_sound("beep.wav", "beep")
world.add_python("Rules", """
import lapix
clock = 0

@lapix.every_frame
def update():
    global clock
    clock += 1
""")

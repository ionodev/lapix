"""Buttons, a field, a list, a menu of plain rows, a player from behind, a skybox and fades. screen_play.py tries them."""
import os
import shutil

from PIL import Image, ImageDraw

from lapix import *

HERE = os.path.dirname(os.path.abspath(__file__))
for file in "art/man.png", "models/man.b3d":                  # Of the example with people
    os.makedirs(os.path.join(HERE, os.path.dirname(file)), exist_ok=True)
    shutil.copy(os.path.join(HERE, "..", "..", "..", "examples", "people", file), os.path.join(HERE, file))


def side(colour, name):
    made = Image.new("RGB", (128, 128), colour)
    ImageDraw.Draw(made).text((40, 55), name, (255, 255, 255))
    return made


game = Game("Screen", 960, 720, level="Yard")
yard = World(game.frame, background=(130, 180, 240), ambient=(140, 140, 140))
yard.add_sky({name: side(colour, name) for name, colour in {"front": (60, 90, 200), "right": (60, 160, 60), "back": (200, 60, 60), "left": (200, 170, 40), "up": (120, 200, 240), "down": (90, 70, 50)}.items()})
grass, wood, skin = yard.add_material("grass", (80, 130, 70)), yard.add_material("wood", (170, 120, 70)), yard.add_material("man", picture="art/man.png")
floor = yard.add_ground("Floor", 300, 300, material=grass)
yard.add_body("Floor", "still", shape=("box", 300, 0.2, 300))
wall = yard.add_box("Wall", (60, 60, 4), at=(0, 30, -30), material=wood)
yard.add_box("Ball", 6, at=(0, 3, 40), material=wood)
yard.add_body("Ball", weight=1)
man = yard.add_model("Man", "models/man.b3d", at=(0, 0, 0), material=skin, animated=True)
yard.add_light("Sun", at=(0, 120, -20), reach=500)
yard.add_button("Play", "Play", 110, 60, 100)
yard.add_field("Name", 110, 90, 100, hint="Name", most=12)
yard.add_list("Colours", 110, 120, 100, 51, ["Red", "Green", "Blue", "Black", "White"])
yard.add_menu("Pause", 90, 70, 140, 66)
yard.camera.look((0, 14, 0), (0, 14, 40))
yard.third_person(man, floor, wall, speed=40, run=80, distance=45, moves={"stand": (0, 60), "walk": (61, 77)})
cellar = World(game.add_level("Cellar"), background=(16, 14, 24))
stone = cellar.add_ground("Floor", 200, 200, material=cellar.add_material("stone", (110, 110, 130)))
cellar.camera.look((0, 14, 0), (0, 12, 40))
cellar.first_person(stone)

yard.add_python("Rules", """
import lapix
log = []

@lapix.at_start
def begin():
    lapix.menu("Pause").title, lapix.menu("Pause").rows = "Pause", ["Go on", "Quit"]

@lapix.every_frame
def update():
    if lapix.button("Play").pressed:
        log.append("play " + lapix.field("Name").value)
        for name in "Play", "Name", "Colours":
            lapix.button(name).hide()
    if lapix.field("Name").entered:
        log.append("entered")
    if lapix.list("Colours").pressed:
        log.append(lapix.list("Colours").value)
    if lapix.menu("Pause").picked:
        log.append(lapix.menu("Pause").picked)
""")

if __name__ == "__main__":
    game.run()

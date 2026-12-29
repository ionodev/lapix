"""A room to report faults in. reporter_play.py tries it with the bug reporter. LOOK=ps1 shows it in the other look."""
import os

from lapix import *

PS1 = os.environ.get("LOOK") == "ps1"
game = Game("Reporter", 960, 720, ps1="warn" if PS1 else False)
world = World(game.frame, background=(60, 70, 100), ambient=(110, 110, 120), fog=(300, 900))
for name, tone in dict(red=(220, 60, 50), blue=(60, 110, 220), green=(70, 180, 90), wood=(190, 140, 80), grey=(130, 130, 135)).items():
    world.add_material(name, colour=tone)
floor = world.add_ground("Floor", 300, 300, (0, 0, 0), "grey")
world.add_box("Table", (40, 3, 24), (0, 14, 60), "wood")
world.add_box("Cup", (4, 6, 4), [(-12, 18.5, 56), (0, 24.5, 60), (12, 18.5, 64)], "blue")            # The second one floats: a fault to report
world.add_sphere("Ball", 6, (40, 6, 60), "red")
world.add_box("Hidden", (4, 4, 4), (0, 7, 90), "green")                                              # Behind the table
world.add_light("Lamp", (-30, 40, 60), (255, 240, 210), 200)
if PS1:
    world.add_textbox("Words", 10, 200, 300, 32)
world.camera.look((0, 25, 0), (0, 18, 60))
world.first_person(floor, height=25, unfinished=True)
world.add_python("Rules", """
import lapix
ticks, taps = 0, 0


@lapix.every_frame
def update():
    global ticks, taps
    ticks += 1
    taps += lapix.key_down("enter") or lapix.key_down("escape")
    lapix.objects["Ball"][0].x = 40 + ticks % 60 / 60
""")

if __name__ == "__main__":
    game.run()

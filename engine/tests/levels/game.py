"""A yard and a cellar. levels_play.py goes from one to the other. LOOK=ps1 shows it in the other look."""
import os

from lapix import *

game = Game("Levels", 960, 720, level="Yard", ps1="warn" if os.environ.get("LOOK") == "ps1" else False)
yard = World(game.frame, background=(130, 180, 240), ambient=(130, 130, 130))
grass, wood, brass = yard.add_material("floor", (80, 130, 70)), yard.add_material("wood", (170, 120, 70)), yard.add_material("brass", (230, 190, 70), glow=(80, 60, 0))
floor = yard.add_ground("Floor", 300, 300, material=grass)
yard.add_body("Floor", "still", shape=("box", 300, 0.2, 300))
yard.add_box("Crate", 8, at=[(20, 4, 40), (32, 4, 40)], material=wood)
yard.add_box("Gate", (12, 14, 1), at=(-20, 9, 40), material=wood)
yard.add_body("Gate", weight=5)
yard.add_joint("hinge", "Gate", at=(-26, 9, 40), limits=(-120, 120), damping=5)
yard.add_sphere("Lantern", 1.5, at=(4, 6, 20), material=brass)
yard.add_light("Sun", at=(0, 120, -20), reach=500)
yard.add_textbox("Hint", 12, 12, 150, 21)
yard.camera.look((0, 14, 0), (0, 12, 40))
yard.first_person(floor, speed=40)

cellar = World(game.add_level("Cellar"), background=(16, 14, 24), ambient=(60, 60, 80), fog=(40, 160))
stone, red = cellar.add_material("floor", (110, 110, 130)), cellar.add_material("red", (190, 60, 50))
ground = cellar.add_ground("Floor", 120, 120, material=stone)
cellar.add_box("Crate", 12, at=(0, 6, 40), material=red)
cellar.add_box("Barrel", 6, at=(20, 30, 40), material=red)
cellar.add_body("Barrel", weight=3)
cellar.add_body("Floor", "still", shape=("box", 120, 0.2, 120))
cellar.add_light("Lamp", at=(0, 40, 10), colour=(255, 190, 120), reach=120)
cellar.camera.look((0, 12, -20), (0, 10, 40))
cellar.first_person(ground, speed=20, height=12)

void = World(game.add_level("Void"), background=(90, 20, 60))
void.add_text("Words", "Nobody walks here", at=(0, 0, 40), size=30)

yard.add_python("Rules", """
import lapix
log = []

@lapix.on_enter("Yard")
def outside():
    log.append("yard")
    lapix.text("Hint").write("The yard")

@lapix.on_enter("Cellar")
def below():
    log.append("cellar")
    lapix.text("Hint").write("The cellar")

ticks = 0

@lapix.every_frame
def update():
    global ticks
    ticks += 1
    if lapix.level == "Cellar":
        lapix.objects["Crate"].yaw += 1
""")

if __name__ == "__main__":
    game.run()

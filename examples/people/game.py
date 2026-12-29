from lapix import *

game = Game("People", 960, 720, ps1=True)
world = World(game.frame, background=(150, 180, 210), ambient=(120, 120, 130))
grass = world.add_material("grass", (96, 124, 84))
ground = world.add_ground("Ground", 300, 300, material=grass)

for who in "man", "woman":
    for face in "", "_blink", "_talk":
        world.add_material(who + face, picture="art/%s%s.png" % (who, face))
world.add_model("Man", "models/man.b3d", at=(-40, 0, 40), material="man", animated=True, looks=("man_blink", "man_talk"))
world.add_model("Woman", "models/woman.b3d", at=(10, 0, 40), turned=(0, 180, 0), material="woman", animated=True, looks=("woman_blink", "woman_talk"))

world.add_light("Lamp", at=(-30, 70, -20), colour=(255, 236, 210), reach=260)
world.add_textbox("Hint", 116, 204, 88, 21)
world.add_textbox("Talk", 16, 168, 288, 51)
world.camera.look((0, 14, -10), (0, 9, 40))
world.first_person(ground)
world.add_python("Rules", "rules.py")

if __name__ == "__main__":
    game.run()

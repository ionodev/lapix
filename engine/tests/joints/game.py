"""A door, a chain, a bridge and a spring. joints_play.py tries them."""
from lapix import *

game = Game("Joints", 960, 720)
world = World(game.frame, background=(60, 70, 100), ambient=(120, 120, 130))
stone, wood, iron, red = (world.add_material(name, colour) for name, colour in (("stone", (150, 150, 140)), ("wood", (170, 120, 70)), ("iron", (110, 115, 125)), ("red", (200, 60, 50))))
floor = world.add_ground("Floor", 400, 400, material=stone)
world.add_body("Floor", "still", shape=("box", 400, 0.2, 400))

world.add_box("Door", (12, 20, 1.5), at=(-50, 10.5, 40), material=wood)
world.add_body("Door", weight=10)
world.add_joint("hinge", "Door", at=(-56, 10.5, 40), limits=(-100, 100), damping=20)

world.add_box("Link", (1.5, 4, 1.5), at=[(-20, 38 - 4 * n, 40) for n in range(5)], material=iron)
world.add_body("Link", weight=1)
world.add_joint("ball", "Link", at=(-20, 40, 40))
for n in range(1, 5):
    world.add_joint("ball", "Link#%d" % (n + 1), "Link#%d" % n, at=(-20, 40 - 4 * n, 40))
world.add_sphere("Weight", 3, at=(-20, 17, 40), material=red)
world.add_body("Weight", shape="ball", weight=5)
world.add_joint("ball", "Weight", "Link#5", at=(-20, 20, 40))

world.add_box("Post", (4, 12, 10), at=[(6, 6, 40), (54, 6, 40)], material=iron)
world.add_body("Post", "still")
world.add_box("Plank", (5.6, 1, 10), at=[(11 + 6.33 * n, 11.5, 40) for n in range(7)], material=wood)
world.add_body("Plank", weight=3)
for n in range(8):
    x = 7.8 + 6.33 * n
    world.add_joint("hinge", "Plank#%d" % min(n + 1, 7), "Plank#%d" % n if 0 < n < 7 else None, at=(x, 11.5, 40), axis=(0, 0, 1), damping=5)
world.add_box("Crate", 5, at=(30, 30, 40), material=red)
world.add_body("Crate", weight=4)

world.add_sphere("Bob", 3, at=(75, 30, 40), material=red)
world.add_body("Bob", shape="ball", weight=2)
world.add_joint("spring", "Bob", to=(75, 45, 40), length=10, stiffness=60, damping=1)

world.add_light("Lamp", at=(0, 90, -20), reach=400)
world.camera.look((5, 30, -60), (5, 18, 40))
world.add_python("Rules", """
import lapix
log = []

@lapix.when_touching("Crate", "Plank")
def landed(crate, plank):
    log.append("landed")

@lapix.when_touching("Weight", "Floor")
def down(weight, floor):
    log.append("down")

@lapix.when_touching("Weight", "Floor", ended=True)
def up(weight, floor):
    log.append("up")
""")

if __name__ == "__main__":
    game.run()

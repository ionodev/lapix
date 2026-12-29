"""Attaching, rays, the mouse, and bodies that fall, in one game. bodies_play.py tries it. LOOK=ps1 shows it in the other look. WALK=1 walks through it: walk_play.py."""
import math
import os
import struct

from PIL import Image, ImageDraw

from lapix import *

FOLDER = os.path.dirname(os.path.abspath(__file__))


def arm(path):
    """An arm of two bones that lifts its hand in 30 frames: a .b3d file as small as they get."""
    block = lambda name, data: name + struct.pack("<i", len(data)) + data
    corners, faces, hangs = [], [], {0: [], 1: []}
    for bone, low, high in ((0, 0, 10), (1, 10, 20)):
        first = len(corners)
        for y in (low, high):
            for x, z in ((-1.5, -1.5), (1.5, -1.5), (1.5, 1.5), (-1.5, 1.5)):
                hangs[bone].append(len(corners)); corners.append((x, y, z))
        for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
            faces += [(first + a, first + b + 4, first + b), (first + a, first + a + 4, first + b + 4)]
        faces += [(first + 4, first + 6, first + 5), (first + 4, first + 7, first + 6)]
    turn = lambda degrees: (math.cos(math.radians(degrees) / 2), math.sin(math.radians(degrees) / 2), 0, 0)
    node = lambda name, at, more: block(b"NODE", name + b"\0" + struct.pack("<10f", *at, 1, 1, 1, 1, 0, 0, 0) + more)
    bone = lambda n: block(b"BONE", b"".join(struct.pack("<if", c, 1) for c in hangs[n]))
    keys = lambda at, all_: block(b"KEYS", struct.pack("<i", 5) + b"".join(struct.pack("<i7f", frame, *at, *turn(much)) for frame, much in all_))
    hand = node(b"Hand", (0, 10, 0), bone(1) + keys((0, 10, 0), ((1, 0), (31, 90))))
    shoulder = node(b"Shoulder", (0, 0, 0), bone(0) + hand)
    mesh = block(b"MESH", struct.pack("<i", -1) + block(b"VRTS", struct.pack("<3i", 3, 1, 2) + b"".join(struct.pack("<12f", *c, c[0], 0, c[2], 1, 1, 1, 0, 0, 0) for c in corners)) + block(b"TRIS", struct.pack("<i", -1) + b"".join(struct.pack("<3i", *f) for f in faces)))
    with open(path, "wb") as file:
        file.write(block(b"BB3D", struct.pack("<i", 1) + node(b"Arm", (0, 0, 0), mesh + shoulder)))


def level(path):
    """A floor with a wall behind it, as numbers: 0 is a floor and 1 a wall."""
    a, b, c, d = (-150, 0, -150), (150, 0, -150), (150, 0, 150), (-150, 0, 150)
    e, f = (-150, 60, 150), (150, 60, 150)
    with open(path, "wb") as file:
        for kind, *three in ((0, a, c, b), (0, a, d, c), (1, d, f, c), (1, d, e, f)):
            file.write(struct.pack("<10f", kind, *(v for p in three for v in p)))


arm(os.path.join(FOLDER, "arm.b3d")), level(os.path.join(FOLDER, "level.solid"))
tiles = Image.new("RGB", (64, 64), (200, 190, 160))
for n in range(0, 64, 16):
    ImageDraw.Draw(tiles).line((0, n, 64, n), (110, 90, 70))
    ImageDraw.Draw(tiles).line((n, 0, n, 64), (110, 90, 70))
game = Game("Bodies", 960, 720, ps1="warn" if os.environ.get("LOOK") == "ps1" else False)
world = World(game.frame, background=(60, 70, 100), ambient=(90, 90, 100), fog=(300, 900), smooth_edges=4)
for name, tone in dict(red=(220, 60, 50), blue=(60, 110, 220), green=(70, 180, 90), wood=(190, 140, 80), skin=(230, 180, 150)).items():
    world.add_material(name, colour=tone, shiny=15)
world.add_material("tiles", picture=tiles)
floor = world.add_ground("Floor", 300, 300, (0, 0, 0), "tiles", repeat=20)
floor.ground = "level.solid"
game.add_files("level.solid")
world.add_model("Arm", "arm.b3d", (-40, 0, 40), "skin", animated=True, solid=False)
world.add_box("Torch", (1.5, 9, 1.5), (0, -50, 0), "blue")
world.add_sphere("Flame", 1.6, (0, -50, 0), "red")
world.add_box("Tool", (2, 2, 6), (0, -50, 0), "green")
world.add_box("Target", (10, 10, 10), (40, 5, 60), "blue", turned=(0, 30, 0))
world.add_sun("Sun", (1, -2, 1), (200, 200, 190))
world.camera.look((0, 40, -70), (0, 10, 40))
BODIES = os.environ.get("BODIES", "1") == "1"
if BODIES:
    world.add_box("Crate", (8, 8, 8), [(30 * math.sin(n), 14 + 9 * n, 90 + 4 * math.cos(n * 2)) for n in range(6)], "wood")
    world.add_sphere("Ball", 4, (0, 60, 30), "red")
    world.add_box("Lift", (24, 2, 24), (-90, 1, 60), "green")
    world.add_box("Zone", (30, 20, 30), (0, 10, 30))
    world.add_box("Ramp", (30, 2, 40), (90, 8, 60), "tiles", turned=(-25, 0, 0))
    world.add_body("Crate", weight=20, grip=0.6)
    world.add_body("Ball", "falls", "ball", weight=2, bounce=0.8)
    world.add_body("Lift", "moved")
    world.add_body("Ramp", "still", grip=0.1)
    world.add_body("Zone", "touch")
if os.environ.get("WALK"):
    world.first_person(floor, world["Crate"], speed=40, height=14, ghosts=True, unfinished=True)
world.add_python("Rules", """
import lapix
clock, inside = 0, set()


def wrong(does):
    try:
        does()
    except lapix.LapixError as problem:
        return str(problem)
    return "nothing was wrong"


@lapix.every_frame
def update():
    global clock
    clock += 1
    for zone in [lapix.objects[name] for name in list(lapix.objects) if name == "Zone"]:
        inside.update(thing.name for thing in zone.touching)
""")

if __name__ == "__main__":
    game.run()

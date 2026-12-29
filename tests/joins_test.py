"""Whether things that float, have no end or lid, stand inside each other or end in the air are found."""
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "crocotile")]
from crocotile import Model, normal, write_ply, write_solid  # noqa: E402
from lapix import joins, scenery  # noqa: E402


def box(m, low, high, sides="lrfbtu"):
    (x0, y0, z0), (x1, y1, z1) = low, high
    four = {"f": [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)], "b": [(x1, y0, z1), (x1, y1, z1), (x0, y1, z1), (x0, y0, z1)],
            "l": [(x0, y0, z1), (x0, y1, z1), (x0, y1, z0), (x0, y0, z0)], "r": [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)],
            "t": [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)], "u": [(x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1)]}
    for side in sides:
        m.quad(four[side], "a")


def look(*boxes):
    m = Model("none.png", {"a": (0, 0)})
    m.quad([(-60, 0, -60), (-60, 0, 60), (60, 0, 60), (60, 0, -60)], "a")
    for b in boxes:
        box(m, *b)
    vertices, triangles = [], []
    for t in m.tiles:
        n = len(vertices)
        vertices += [(c, normal(t["corners"]), (1, 1, 1), uv) for c, uv in zip(t["corners"], t["uv"])]
        triangles += [(n, n + 2, n + 1), (n, n + 3, n + 2)]
    with tempfile.TemporaryDirectory() as folder:
        ply, solid = (os.path.join(folder, "s." + kind) for kind in ("ply", "solid"))
        write_ply(ply, vertices, triangles)
        write_solid(solid, m.solids())
        s = scenery.read(ply)
        eyes = scenery.reach([(np.fromfile(solid, "<f4"), (0, 0, 0))], (0, 14, -30), 14, 4)
    return joins.backs(s, eyes, 12), joins.loose(s, 0)


whole = ((-20, 0, 10), (-10, 10, 20))
assert look(whole) == ([], []), "a whole crate on the floor isn't accepted"
backs, loose = look(whole, ((10, 0, 10), (20, 10, 20), "lrfb"))
assert not loose and len(backs) and abs(backs[0][0] - 15) < 6, "a crate without a lid isn't found: %s" % backs
backs, loose = look(whole, ((10, 20, 10), (20, 30, 20)))
assert not backs and len(loose) == 1 and loose[0][:3] == (15, 25, 15), "a crate in the air isn't found: %s" % loose
assert look(whole, ((-10, 5, 12), (0, 6, 18)))[1] == [], "a shelf on the crate counts as floating"

room = scenery.Surfaces(np.array([[(-50, -9, z), (-50, 90, z), (50, 90, z), (50, -9, z)] for z in (-50, 50)] + [[(x, -9, -50), (x, 90, -50), (x, 90, 50), (x, -9, 50)] for x in (-50, 50)], float), *[np.zeros(4)] * 5)
eyes = np.array([(0, 14, 0), (20, 14, 20)], float)
assert joins.edges(room, eyes) == [], "a closed yard isn't accepted"
room.place = room.place[:3]
found = joins.edges(room, eyes)
assert found and all(20 < way < 160 for _, way, _ in found), "the open side of a yard isn't found: %s" % found[:3]

m = Model("none.png", {"a": (0, 0)})
box(m, (0, 0, 0), (1, 20, 20))
with m.thing("sign"):
    box(m, (1, 5, 5), (3, 10, 10))
with m.thing("lamp"):
    box(m, (1, 10, 5), (3, 12, 10))
assert m.faults() == [], "things next to each other count as in the same place"
with m.thing("fan"):
    box(m, (1, 8, 8), (4, 9, 14))
assert len(m.faults()) == 1 and "sign and fan" in m.faults()[0]
for far, faults in ((10, 1), (12, 2)):                      # A rod from the wall to a post at x = 10
    n = Model("none.png", {"a": (0, 0)})
    box(n, (0, 0, 0), (1, 20, 20)); box(n, (10, 0, 0), (11, 20, 20))
    first = len(n.tiles)
    n.quad([(1, 5, 5), (1, 6, 5), (8, 6, 5), (8, 5, 5)], "a")
    n.ends(first, (1, 5, 5), (far if far == 10 else 8, 5, 5))
    assert len(n.faults()) == faults - 1, n.faults()
print("OK")

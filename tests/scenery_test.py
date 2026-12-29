"""Scenes for the PlayStation look: big surfaces are cut until they look right, and hopeless scenes are refused.   python3 tests/scenery_test.py"""
import os
import sys
import tempfile
from array import array

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "crocotile")]
import numpy as np  # noqa: E402
from crocotile import normal, write_ply, write_solid  # noqa: E402
from lapix import scenery  # noqa: E402


def box(low, high, inside=False):
    (a, b, c), (d, e, f) = low, high
    sides = [[(a, b, c), (a, e, c), (d, e, c), (d, b, c)], [(d, b, f), (d, e, f), (a, e, f), (a, b, f)], [(a, b, f), (a, e, f), (a, e, c), (a, b, c)],
             [(d, b, c), (d, e, c), (d, e, f), (d, b, f)], [(a, e, c), (a, e, f), (d, e, f), (d, e, c)], [(a, b, f), (a, b, c), (d, b, c), (d, b, f)]]
    return [side[::-1] if inside else side for side in sides]


def scene(folder, quads):
    vertices, triangles = [], []
    for q in quads:
        first = len(vertices)
        vertices += [(c, normal(q), (1, 1, 1), uv) for c, uv in zip(q, ((0, 0), (0, 1), (1, 1), (1, 0)))]
        triangles += [(first, first + 2, first + 1), (first, first + 3, first + 2)]
    write_ply(os.path.join(folder, "s.ply"), vertices, triangles)
    write_solid(os.path.join(folder, "s.solid"), quads)
    return scenery.read(os.path.join(folder, "s.ply")), np.fromfile(os.path.join(folder, "s.solid"), "<f4")


def look(quads, start=(0, 14, -30)):
    with tempfile.TemporaryDirectory() as folder:
        s, solid = scene(folder, quads)
        eyes = scenery.reach([(solid, (0, 0, 0))], start, 14, 4)
        before = scenery.look_around(s, scenery.views(eyes))
        cut, report = scenery.prepare(s, eyes)
        scenery.write(os.path.join(folder, "t.ply"), cut)
        again = scenery.read(os.path.join(folder, "t.ply"))
        area = lambda s: np.linalg.norm(scenery._way_up(s.place), axis=1).sum()        # Flat pairs of triangles are read as one surface
        assert abs(area(again) / area(cut) - 1) < 1e-4 and {*map(tuple, again.place.reshape(-1, 3).round(2))} == {*map(tuple, cut.place.reshape(-1, 3).round(2))}, "written and read is not the same"
        area = lambda x: np.linalg.norm(scenery._way_up(x.place), axis=1).sum()
        assert abs(area(cut) / area(s) - 1) < 1e-3, "cutting changed the size of the surfaces"
        return s, eyes, before, report


ROOM = box((-60, 0, -60), (60, 40, 60), inside=True) + box((-20, 0, 10), (10, 8, 30)) + box((25, 0, -20), (31, 30, 20)) + box((-58, 0, -50), (-52, 20, 58))
ROOM += [q for z in (-40, 0, 30, 50) for q in box((-51, 0, z), (-43, 9, z + 6))]


def fronts():
    """Of a box that stands ahead only the front and the top can be seen."""
    with tempfile.TemporaryDirectory() as folder:
        s, _ = scene(folder, box((-20, 0, 10), (10, 8, 30)))
        scenery._start(s, None, 320, 240, 72)
        drawn = scenery._view(((0.0, 14.0, -30.0), 0, 0))[5]
        assert drawn == 4, "%d triangles instead of 4" % drawn


def room():
    s, eyes, before, after = look(ROOM)
    print("a room of %d surfaces: wrong %.2f %% -> %.2f %%, bent %.1f %% -> %.2f %%" % (len(s), before.wrong, after.wrong, before.bent, after.bent))
    assert before.bent > scenery.BENT, "the room should be bad at first"
    scenery.complain(after)
    inside = lambda low, high: ((eyes > low) & (eyes < high)).all(1).any()
    assert not inside((-20, 0, 10), (10, 40, 30)) and not inside((25, 0, -20), (31, 40, 20)), "the player can't be in the furniture"
    assert inside((35, 0, 0), (57, 40, 20)) and inside((-20, 0, 40), (10, 40, 57)), "the player can walk around it"


def layers():
    """A sign and a rug in exactly the same place as the wall and the floor: the ones made later have to win, from everywhere."""
    sign, rug = [(-20, 10, 59.99999), (-20, 26, 59.99999), (20, 26, 59.99999), (20, 10, 59.99999)], [(-30, 0, -20), (-30, 0, 20), (30, 0, 20), (30, 0, -20)]
    s, _, before, after = look(box((-60, 0, -60), (60, 40, 60), inside=True) + [sign, rug])
    print("a sign and a rug: in the same place %.2f %% -> %.2f %%, wrong %.2f %% -> %.2f %%" % (before.ties, after.ties, before.wrong, after.wrong))
    assert before.ties > 1 and after.ties < 0.01, "they still flicker"
    scenery.complain(after)
    assert max(s.back[-2:]) < min(s.back[:-2]), "the sign and the rug aren't on top"


def hopeless():
    slabs = [q for n in range(60) for q in box((-55 + n * 1.8, 0, 6 + n % 2 * 0.4), (-54 + n * 1.8 + 12, 30, 6.3 + n % 2 * 0.4))]
    _, _, _, report = look(box((-60, 0, -60), (60, 40, 60), inside=True) + slabs)
    try:
        scenery.complain(report)
    except scenery.SceneryError as problem:
        print("walls in each other are refused:", problem)
    else:
        raise AssertionError("walls standing in each other should be refused, but: %s" % (report[:5],))


def seams():
    """A big slanted wall next to one in small parts: without sew() lines of what is behind show between them."""
    q = np.array([[(-60, 0.2, 40), (-60, 31, 47), (9.3, 31, 47), (0.3, 0.2, 40)], [(0.3, 0.2, 40), (9.3, 31, 47), (60, 31, 47), (60, 0.2, 40)], [(-900, -500, 900), (-900, 500, 900), (900, 500, 900), (900, -500, 900)]], float)
    s = scenery.Surfaces(q[:, ::-1], np.zeros((3, 4, 2)), np.full((3, 4, 3), 255.0), np.zeros(3), np.arange(3), np.zeros(3, int))
    cut = scenery.split(s, np.array([60.0, 4.4, 2000.0]))
    places = [((x * 1.3, 14 + x / 9, x / 5), x * 2, x % 7) for x in range(-12, 13)]
    before, after = (scenery.look_around(c, places).holes for c in (cut, scenery.sew(cut)))
    print("lines between neighbours: %.4f %% of the picture, sewn %.4f %%" % (before, after))
    assert before > 0.004 and after < before / 20, "sewing doesn't close the lines"
    area = lambda c: np.linalg.norm(scenery._way_up(c.place), axis=1).sum()
    assert abs(area(cut) / area(scenery.sew(cut)) - 1) < 1e-3, "sewing changes how much there is"


def under():
    """Paving that goes on under a kerb may not show through the kerb's front, though both are equally far away there."""
    q = np.array([[(24, 0, -60), (24, 0, 60), (60, 0, 60), (60, 0, -60)], [(24, -2.4, 60), (24, 0.9, 60), (24, 0.9, -60), (24, -2.4, -60)]], float)
    s = scenery.Surfaces(q, np.zeros((2, 4, 2)), np.full((2, 4, 3), 255.0), np.zeros(2), np.arange(2), np.zeros(2, int))
    if scenery._way_up(s.place)[1, 0] > 0:                  # The front looks to the player
        s.place[1] = s.place[1][::-1].copy()
    if scenery._way_up(s.place)[0, 1] < 0:
        s.place[0] = s.place[0][::-1].copy()
    cut = scenery.sew(scenery.split(s, np.array([6.0, 5.0])))
    places = [((14 - k * 0.13, 13.2, -20 + k * 0.7), 20 + k * 0.9, -24 + k * 0.2) for k in range(30)]
    count = lambda c: sum(n for (shown, front), n in scenery.look_around(c, places).blame.items() if (c.origin[shown], c.origin[front]) == (0, 1))
    before, after = count(cut), count(scenery.tuck(cut))
    seam = scenery.Surfaces(np.array([[(24, 0, 60), (24, 0.9, 60), (24, 0.9, -60), (24, 0, -60)], [(24, -2.4, 60), (24, 0, 60), (24, 0, -60), (24, -2.4, -60)],
                                      [(24, 0.9, -60), (24, 0.9, 60), (30, 0.9, 60), (30, 0.9, -60)], [(24, 0, -60), (24, 0, 60), (60, 0, 60), (60, 0, -60)]], float),
                            np.zeros((4, 4, 2)), np.full((4, 4, 3), 255.0), np.zeros(4), np.arange(4), np.zeros(4, int))
    seam.place = seam.place if scenery._way_up(seam.place)[3, 1] > 0 else seam.place[:, ::-1].copy()
    assert scenery.tuck(seam).back.tolist() == [0, 0, 0, 1], "two parts of a face: only the paving goes back, not %s" % scenery.tuck(seam).back
    print("paving through a kerb: %d pixels, tucked away %d" % (before, after))
    assert before > 20 and after < before / 10, "hidden paving shows through"


def apart():
    """What lies in exactly the same place is moved a hair forward, the later one more. Neighbours and what only looks close stay."""
    wall = lambda x0, x1, z, y1=30: [(x0, 0, z), (x0, y1, z), (x1, y1, z), (x1, 0, z)]
    q = np.array([wall(0, 40, 0), wall(40, 80, 0), wall(10, 20, 0), wall(12, 18, 0, 9), wall(30, 50, 0), wall(0, 9, -0.12), wall(60, 70, 0)[::-1]], float)
    s = scenery.Surfaces(q, np.zeros((7, 4, 2)), np.full((7, 4, 3), 255.0), np.zeros(7), np.arange(7), np.zeros(7, int))
    moved, found = scenery.apart(s)
    far = np.abs(moved.place - s.place).max((1, 2)) / scenery.APART
    print("in the same place: steps forward", far.round(2).tolist())
    assert far.round(3).tolist() == [0, 0, 1, 2, 1, 0, 0] and [n for _, n, _ in found] == [2, 3, 4]
    assert not scenery.apart(moved)[1], "they are still in the same place"


def rooms():
    """A room far away that only the game's rules enter counts as a place where the player is."""
    floor = lambda x: np.array([[0, x - 20, 0, -20, x - 20, 0, 20, x + 20, 0, 20], [0, x - 20, 0, -20, x + 20, 0, 20, x + 20, 0, -20]], "<f4").reshape(-1)
    eyes = scenery.everywhere([(floor(0), (0, 0, 0)), (floor(0), (5000, 0, 0))], (0, 13, 0), 13, 3)
    print("places at the start %d, in the far room %d" % ((eyes[:, 0] < 100).sum(), (eyes[:, 0] > 4900).sum()))
    assert (eyes[:, 0] > 4900).sum() > 20


if __name__ == "__main__":
    apart()
    rooms()
    under()
    seams()
    fronts()
    room()
    layers()
    hopeless()
    print("OK")

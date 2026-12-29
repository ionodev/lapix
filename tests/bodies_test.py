"""Whether scenery that can be walked through is found, and people are measured."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "crocotile")]
from crocotile import Model, normal, write_ply, write_solid  # noqa: E402
from lapix import Game, World  # noqa: E402


def make(folder, **how):
    """A room with a post, a crate and a small stone. how: whether the post and the crate are solid."""
    m = Model("none.png", {"a": (0, 0)})
    m.quad([(-60, 0, -60), (-60, 0, 60), (60, 0, 60), (60, 0, -60)], "a")
    for a, b in (((-60, -60), (60, -60)), ((60, -60), (60, 60)), ((60, 60), (-60, 60)), ((-60, 60), (-60, -60))):
        m.quad([(b[0], 0, b[1]), (b[0], 40, b[1]), (a[0], 40, a[1]), (a[0], 0, a[1])], "a")

    def box(x, z, wide, high, solid):
        c = [(x - wide, z - wide), (x - wide, z + wide), (x + wide, z + wide), (x + wide, z - wide)]
        for p, q in zip(c, c[1:] + c[:1]):
            m.quad([(q[0], 0, q[1]), (q[0], high, q[1]), (p[0], high, p[1]), (p[0], 0, p[1])], "a", solid=solid)
    box(20, 20, 0.5, 30, False)
    box(-20, 20, 4, 9, how.get("crate", True))
    box(0, 30, 1, 1.5, False)                               # Low enough to step over
    if how.get("post", True):
        m.block((20, 0, 20), 0.8, 30)
    vertices, triangles = [], []
    for t in m.tiles:
        n = len(vertices)
        vertices += [(c, normal(t["corners"]), (1, 1, 1), uv) for c, uv in zip(t["corners"], t["uv"])]
        triangles += [(n, n + 2, n + 1), (n, n + 3, n + 2)]
    write_ply(os.path.join(folder, "s.ply"), vertices, triangles)
    write_solid(os.path.join(folder, "s.solid"), m.solids())
    game = Game("Room", 640, 480, folder=folder)
    world = World(game.frame)
    room = world.add_model("Room", "s.ply", solid="s.solid")
    world.camera.look((0, 14, -30), (0, 14, 30))
    world.first_person(room, height=14, step=4, ghosts=how.get("ghosts", False), unfinished=True)      # Its crates have no lids
    world.add_python("Rules", "def every_frame(): pass")
    game.pack()
    try:
        game._needed_files()
    except ValueError as problem:
        return str(problem)


with tempfile.TemporaryDirectory() as folder:
    assert make(folder) is None, "a room where everything is solid isn't accepted"
    said = make(folder, post=False)
    print(said)
    assert "(20, " in said and "(-20, " not in said, "the post isn't found"
    said = make(folder, crate=False)
    print(said)
    assert "crate" not in said and "-2" in said, "the crate isn't found"
    assert make(folder, crate=False, ghosts=True) is None
print("OK")

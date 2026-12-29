"""Checks what Lapix writes for Lapix, without compiling or playing: python3 lapix_test.py"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..")]
from lapix import Game, World, build, frame3d  # noqa: E402

LEVEL = {"materials": {"plain": {"colour": [1, 2, 3], "shiny": 9, "glow": [4, 5, 6]}}, "objects": {
    "Floor": {"kind": "ground", "material": "plain", "solid": "still"}, "Lift": {"kind": "box", "material": "plain", "solid": "moves"}, "Lamp": {"kind": "light"},
    "Torch": {"kind": "light", "cone": 40}, "Sun": {"kind": "light", "sun": True}, "Pond": {"kind": "water", "material": "plain"}, "Rain": {"kind": "particles", "area": [9, 0, 9]},
    "Name": {"kind": "text", "words": "\u00c5se"}, "Start": {"kind": "marker"}, "Board": {"kind": "billboard"}},
    "things": [{"object": name, "at": [n, 0, 0]} for n, name in enumerate(("Floor", "Lift", "Lamp", "Torch", "Sun", "Pond", "Rain", "Name", "Start", "Board"))]}


class LapixTest(unittest.TestCase):
    def game(self):
        return Game("T", 640, 480, folder=self.enterContext(tempfile.TemporaryDirectory()))

    def test_a_level(self):
        game = self.game()
        with open(os.path.join(game.folder, "a.frame3d"), "w") as file:
            json.dump(LEVEL, file)
        world = game.open_frame("a.frame3d")
        world.add_python("Rules", "import lapix")
        whole = game.write(os.path.join(game.folder, "made"))
        things = {t["name"]: t for t in whole["things"]}
        self.assertEqual({n: things[n]["shape"] for n in ("Lamp", "Pond", "Rain", "Name", "Start", "Board")},
                         {"Lamp": "light", "Pond": "water", "Rain": "particles", "Name": "text", "Start": "empty", "Board": "billboard"})
        self.assertEqual(things["Torch"]["places"][0]["turned"], (90, 0, 0))              # Down
        self.assertTrue(things["Sun"]["light"]["sun"])
        self.assertEqual(things["Rain"]["particles"]["source"], {"box": (9, 0, 9)})
        self.assertIn("\u00c5", things["Name"]["text"]["letters"])
        self.assertTrue(things[frame3d.SOLID_NAME]["solid"])
        self.assertEqual(whole["look"], "plain")

    def test_mistakes(self):
        world = World(self.game().frame)
        for wrong in (lambda: world.add_light("A", sun=True, cone=9), lambda: world.add_light("B", direction=(0, 0, 0)), lambda: world.add_particles("C", source=("ring", 1)),
                      lambda: world.add_particles("D", area=(1, 1, 1), source=("ball", 1)), lambda: world.add_text("E", "\ue123")):
            self.assertRaises(ValueError, wrong)

    def test_shaders(self):
        game = self.game()
        with open(os.path.join(game.folder, "a.wgsl"), "w") as file:
            file.write("fn own(here: Here) -> Here { return here; }")
        world = World(game.frame)
        world.add_material("a", shader="a.wgsl", values=dict(fast=2, tone=(1, 0, 0.5)))
        world.add_material("b", shader="fn own(here: Here) -> Here {\n return here; }")
        world.add_box("Box", material="a")
        world.add_python("Rules", "import lapix")
        whole = game.write(os.path.join(game.folder, "made"))
        a, b = whole["materials"]
        self.assertEqual((a["shader"], a["values"]), ("a.wgsl", [("fast", [2.0]), ("tone", [1.0, 0.0, 0.5])]))
        self.assertTrue(os.path.exists(os.path.join(game.folder, "made", b["shader"])) and "values" not in b)
        self.assertEqual(build.own_shaders(game), ["a.wgsl", "shader of b.wgsl"])
        for wrong in (dict(values=dict(a=1)), dict(shader="a.wgsl", values={"Fast": 1}), dict(shader="a.wgsl", values=dict(a=(1,) * 5)), dict(shader="a.wgsl", values=dict(a=(1,) * 4, b=(1,) * 4, c=1)), dict(shader="a.wgsl", values={"for": 1})):
            self.assertRaises(ValueError, world.add_material, "c", **wrong)
        self.assertRaises(FileNotFoundError, world.add_material, "c", shader="none.wgsl")

    def test_a_shader_in_the_ps1_look(self):
        game = Game("T", 640, 480, ps1="warn", folder=self.enterContext(tempfile.TemporaryDirectory()))
        world = World(game.frame)
        world.add_material("a", shader="fn own(here: Here) -> Here {\n return here; }", values=dict(fast=2), flow=(0, 0.5), pixels=True)
        world.add_box("Box", material="a")
        world.add_ground("Floor", 90, 90, material="a")
        world.add_particles("Dust", material="a")
        for material in game.describe()["materials"]:         # Also where it had to be made twice
            self.assertEqual((material["shader"], material["values"]), ("shader of a.wgsl", [("fast", [2.0])]))
            self.assertEqual((tuple(material["flow"]), material["pixels"]), ((0, 0.5), True))

    def test_bodies(self):
        game = self.game()
        world = World(game.frame)
        for name in ("Floor", "Crate", "Ball", "Zone"):
            world.add_box(name)
        world.first_person(world["Floor"], height=14)
        self.assertNotIn("physics", game.describe())                                      # Free for those who don't use it
        world.add_body("Crate", weight=20, bounce=0.5)
        world.add_body("Ball", shape=("ball", 3))
        world.add_body("Zone", "touch")
        world.set_gravity(0, -30, 0)
        world.add_python("Rules", "import lapix")
        made = game.describe()["physics"]
        self.assertEqual((made["gravity"], made["player"], [b["things"] for b in made["bodies"]]), ((0, -30, 0), (3, 15), ["Crate", "Ball", "Zone"]))
        self.assertEqual((made["bodies"][0]["weight"], made["bodies"][1]["shape"], made["bodies"][1]["size"]), (20, "ball", [3]))
        self.assertIn("lapix.player.tumbling = ['Ball', 'Crate']", game.frame.scripts[0][0].script)
        for wrong in (dict(kind="flies"), dict(shape="egg"), dict(shape=("ball", 1, 2)), dict(shape=("ball", -1)), dict(shape="mesh"), dict(weight=0), dict(bounce=2), dict(grip=-1)):
            self.assertRaises(ValueError, lambda: world.add_body("Floor", **wrong))
        self.assertRaises(ValueError, lambda: world.add_body("Crate"))                     # Twice
        self.assertRaises(KeyError, lambda: world.add_body("Nobody"))

    def test_the_reporter(self):
        game = self.game()
        with open(os.path.join(game.folder, "a.frame3d"), "w") as file:
            json.dump(LEVEL, file)
        world = game.open_frame("a.frame3d")
        world.add_box("Own")
        world.add_python("Rules", "import lapix")
        made = lambda **how: game.write(os.path.join(game.folder, "made"), **how)
        tried, line = made(), "lapix_test.py:%d" % (sys._getframe().f_lineno - 3)
        self.assertEqual(tried["reporter"], {"key": 0x77, "folder": os.path.join(game.folder, "reports")})
        self.assertEqual({t["name"]: t["made"] for t in tried["things"] if t["name"] in ("Own", "Lift")}, {"Own": line, "Lift": "a.frame3d"})
        self.assertEqual(made(web=True)["reporter"], {"key": 0x77})                         # No folder of this computer
        finished = made(copy=True)
        self.assertNotIn("reporter", finished)
        self.assertFalse(any("made" in t for t in finished["things"]))
        game.add_reporter("Page up", finished=True)
        self.assertEqual(made(copy=True)["reporter"], {"key": 0x21})
        os.makedirs(os.path.join(game.folder, "made", "reports"))                         # Another export leaves them alone
        open(os.path.join(game.folder, "made", "reports", "001.txt"), "w").close()
        made(copy=True)
        self.assertTrue(os.path.exists(os.path.join(game.folder, "made", "reports", "001.txt")))
        game.add_reporter(None)
        self.assertNotIn("reporter", made())
        self.assertRaises(ValueError, game.add_reporter, "e")

    def test_the_debugger_stays_out(self):
        for target, to in (("web", None), ("linux", "somewhere")):
            self.assertRaises(ValueError, build.make, self.game(), target, to, debug=True)


if __name__ == "__main__":
    unittest.main()

"""Checks lapix check and the feature search: python3 check_test.py"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [ROOT]
from lapix import __main__ as main, starter  # noqa: E402
from lapix import build, check, frame3d  # noqa: E402
from lapix.editor import features  # noqa: E402

GAME = starter.script("T")


def mistakes(game=GAME, rules=starter.RULES):
    folder = tempfile.mkdtemp()
    os.mkdir(os.path.join(folder, "levels"))
    for name, text in (("game.py", game), ("rules.py", rules), ("levels/start.frame3d", frame3d.text(starter.LEVEL))):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as file:
            file.write(text)
    return list(map(str, check.check(os.path.join(folder, "game.py"), main.game_in)))


class CheckTest(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(mistakes(), [])
        for line, wanted in (
                ('lapix.objects["Lihgt"].x', "Did you mean Light?"), ("print(fuond)", "Did you mean found?"), ('lapix.key_down("spcae")', "no key 'spcae'"), ('lapix.key_pressed("spcae")', "no key 'spcae'"), ("lapix.player.on_ground = 5", "on_ground can't be changed"),
                ("lapix.player.explode()", "has no explode"), ("lapix.get_time()", "Did you mean time?"), ("x = = 2", "invalid syntax"), ("lapix.key_down()", "missing a required argument: 'key'"),
                ("lapix.objects['Light'].move_to(1)", "It takes (x, y, z)"), ("World()", "belongs into the script that makes the game"), ('lapix.text("Hint")', "from at_start on")):
            found = mistakes(rules=starter.RULES + line + "\n")
            self.assertEqual(len(found), 1, (line, found))
            self.assertIn(wanted, found[0])
            self.assertTrue(found[0].startswith("rules.py:%d:" % (starter.RULES.count("\n") + 1)), found)
        for line in ("light = lapix.objects['Light']\nlight.worth = 3\nprint(light.worth)", "[n for n in range(3)]", "len(lapix.objects['Light'])", "try:\n    pass\nexcept lapix.LapixError as wrong:\n    print(wrong)", "lapix.shared['a'] = 1",
                     "def near(name):\n    return lapix.objects[name].z"):
            self.assertEqual(mistakes(rules=starter.RULES + line + "\n"), [], line)

    def test_game(self):
        for line, wanted in (("world.add_box('X', material='gold')", "no material 'gold'"), ('world.add_model("X", "none.ply")', "none.ply"), ("oops", "NameError"), ("world.explode()", "explode"), ("(", "never closed"),
                             ("import lapix; lapix.every_frame", "only works in the rules"), ("world.add_box('X' * 24)", "up to 23 characters")):
            found = mistakes(GAME.replace("world.add_python(", line + "\nworld.add_python("))
            self.assertEqual(len(found), 1, (line, found))
            self.assertIn(wanted, found[0])
        inline = GAME.replace('"rules.py")', '"""\nimport lapix\nprint(nothing)\n""")')
        self.assertIn("game.py:%d: nothing isn't defined" % (inline[:inline.index("print(nothing)")].count("\n") + 1), mistakes(inline)[0])

    def test_rules_file_in_3d(self):
        game = 'from lapix import *\ngame = Game("T", 640, 480)\nworld = World(game.frame)\nbox = world.add_box("Box")\nworld.first_person(box)\nworld.add_python("Rules", "rules.py")\n'
        self.assertEqual(mistakes(game, 'import lapix\nbox = lapix.objects["Box"]\nbox.yaw += 1\nbox.move_to(1, 2, 3)\nprint(lapix.player.position)\n'), [])
        self.assertIn("rules.py:2: ", mistakes(game, 'import lapix\nlapix.objects["Bxo"].yaw += 1\n')[0])

    def test_shaders(self):
        """Values by their names, and a mistake in the shader itself where the engine is compiled."""
        game = """from lapix import *
game = Game("T", 640, 480)
world = World(game.frame)
world.add_material("wet", shader="wet.wgsl", values=dict(fast=1))
world.add_box("Box", material="wet")
world.add_python("Rules", "rules.py")
"""
        def found(rules, shader="fn own(here: Here) -> Here { return here; }"):
            folder = tempfile.mkdtemp()
            for name, text in (("game.py", game), ("rules.py", "import lapix\n" + rules), ("wet.wgsl", shader)):
                with open(os.path.join(folder, name), "w") as file:
                    file.write(text)
            return list(map(str, check.check(os.path.join(folder, "game.py"), main.game_in)))
        self.assertEqual(found("lapix.materials['wet'].fast = 2\nprint(lapix.materials['wet'].fast)\n"), [])
        self.assertIn("rules.py:2: the shader of 'wet' has no value called fats", found("lapix.materials['wet'].fats = 2\n")[0])
        self.assertIn("Did you mean wet?", found("lapix.materials['wett'].fast = 2\n")[0])
        if build._fresh(os.path.join(build.ENGINE, "target", "release", "lapix")):
            self.assertIn("wet.wgsl:3: there is nothing called hree", found("", "fn own(here: Here) -> Here {\n\n    return hree;\n}")[0])

    def test_attaching_rays_and_bodies(self):
        game = 'from lapix import *\ngame = Game("T", 640, 480)\nworld = World(game.frame)\nworld.add_box("Box")\nworld.add_box("Ball")\nworld.add_body("Ball")\nworld.add_python("Rules", "rules.py")\n'
        good = """import lapix
box, ball = lapix.objects["Box"], lapix.objects["Ball"]
box.attach_to(ball, at=(0, 5, 0))
box.detach()
hit = lapix.ray((0, 0, 0), (0, 0, 1), far=50, ignore=box) or lapix.under_mouse()
if hit and hit.thing:
    print(hit.place, hit.facing, hit.far)
ball.velocity = 1, 2, 3
ball.push(0, 9, 0)
print(ball.spin, len(ball.touching), box.attached_to)
lapix.gravity(0, -20, 0)
"""
        self.assertEqual(mistakes(game, good), [])
        for line, wanted in (("print(ball.velocty)", "Did you mean velocity?"), ("lapix.rey((0, 0, 0), (0, 0, 1))", "Did you mean ray?"), ("lapix.ray((0, 0, 0))", "missing a required argument"), ("box.attach_two(ball)", "Did you mean attach_to?")):
            self.assertIn(wanted, mistakes(game, good + line + "\n")[0])

    def test_saves_and_pads(self):
        game = 'from lapix import *\ngame = Game("T", 640, 480)\nworld = World(game.frame)\nworld.add_box("Box")\nworld.add_python("Rules", "rules.py")\n'
        good = """import lapix
evening = lapix.load("evening", {"lanterns": 0})
if lapix.save("evening", evening) and "evening" in lapix.saves():
    lapix.forget("evening")
right, up = lapix.pad.left
if lapix.pad_down("a") or lapix.pad.down("Left Shoulder") or lapix.pad.left_trigger > 0.5:
    print(right, up)
for pad in lapix.pads:
    print(pad.number, pad.name, pad.is_there, pad.down("start"))
"""
        self.assertEqual(mistakes(game, good), [])
        for line, wanted in (("lapix.pad_down('strat')", "Did you mean start?"), ("lapix.pad.down('q')", "has no button 'q'"), ("lapix.pad.lft", "Did you mean left?"), ("lapix.save('evening')", "missing a required argument"),
                             ("lapix.savs()", "Did you mean save"), ("for pad in lapix.pads:\n    print(pad.nme)", "Did you mean name?")):
            self.assertIn(wanted, mistakes(game, good + line + "\n")[0])
        self.assertIn("lapix.save(", features.listing("savegame", rules=True))
        self.assertIn("pad_down", features.listing("controller", rules=True))
        self.assertIn("stick(", features.listing("stick"))

    def test_features(self):
        found = lambda words, **how: [one["name"] for one in features.find(words, **how)]
        self.assertIn("ray", found("shoot"))
        self.assertEqual(found("quit"), ["quit"])
        self.assertIn("create", found("spawn", rules=True))
        self.assertIn("world.add_terrain(", features.listing("hills"))
        self.assertIn("lapix.save(", features.listing("savegame"))
        self.assertIn("until=", features.listing("hold"))
        self.assertIn("Nothing found", features.listing("xyzzy"))


if __name__ == "__main__":
    unittest.main()

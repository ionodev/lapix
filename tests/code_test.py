"""Checks the Code page's server side: python3 code_test.py"""
import ast
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..")]
from lapix import editor  # noqa: E402
from lapix.editor import code, features  # noqa: E402

GAME = '''from lapix import *
game = Game("T", 100, 100)
frame = game.frame
world = game.open_frame("town.frame3d")
man, ball = world.add_box("Man"), world.add_sphere("Ball")
rules = world.add_python("Rules", """
import lapix
man = lapix.objects["Man"]
for coin in lapix.objects["Ball"]:
    coin.x += 1
""")
'''
FRAME = '{"objects": {"Crate": {"kind": "box"}}}'


class CodeTest(unittest.TestCase):
    def setUp(self):
        self.editor = editor.Editor(tempfile.mkdtemp())
        with open(self.editor.path("town.frame3d"), "w") as file:
            file.write(FRAME)
        self.editor.do_save_text("game.py", GAME, "")

    def names(self, typed, after):
        lines = GAME.split("\n")
        lines.insert(after, typed)
        return {one["label"] for one in self.editor.do_complete("\n".join(lines), after, len(typed))}

    def test_a_script_goes_on_from_what_was_edited(self):
        with open(self.editor.path("town.py"), "w") as file:
            file.write("import json, sys\nd = json.load(open(sys.argv[1]))\nd['world']['far'] = 77\njson.dump(d, open(sys.argv[1], 'w'))\n")
        self.editor.do_save("made.frame3d", {"made_by": "town.py", "objects": {}, "things": []})
        making = self.editor.making
        if making:
            making.join(20)
        self.assertEqual(self.editor.trouble, "")
        with open(self.editor.path("made.frame3d")) as file:
            self.assertEqual(json.load(file)["world"]["far"], 77)
        with self.assertRaises(ValueError):
            self.editor.do_save("made.frame3d", {"made_by": "../town.py", "objects": {}, "things": []})

    def test_the_library_knows_where_things_are_used(self):
        for name in ("tree.ply", "wood.png", "old/part.ply"):
            os.makedirs(os.path.dirname(self.editor.path(name)), exist_ok=True)
            open(self.editor.path(name), "w").close()
        with open(self.editor.path("wood.frame3d"), "w") as file:
            json.dump({"materials": {"Wood": {"picture": "wood.png"}}, "objects": {"Tree": {"kind": "model", "file": "tree.ply", "material": "Wood"}}, "things": []}, file)
        with open(self.editor.path("library.json"), "w") as file:
            json.dump({"tiles": {"wood.png": {"grid": [2, 1], "names": {"bark": [0, 0]}}}, "parts": {"tree.ply": [["wood.png", "bark"]]}, "hidden": ["old/*"]}, file)
        got = self.editor.get_library()
        self.assertEqual([(m["path"], m["pictures"], m["used"], m["parts"]) for m in got["models"]], [("tree.ply", ["wood.png"], ["Tree in wood.frame3d"], [["wood.png", "bark"]])])
        self.assertEqual([p["tiles"]["names"] for p in got["pictures"] if p["path"] == "wood.png"], [{"bark": [0, 0]}])

    def test_completions(self):
        for typed, after, wanted, unwanted in (
                ("game.", 5, "open_frame", "add_box"), ("game.frame.", 5, "add_fullscreen", "open_frame"), ("world.camera.", 5, "look", "add_box"),
                ("world.", 5, "add_model", "open_frame"), ("fra", 5, "frame", "\0"), ("man.", 9, "x", "add_box"), ("    coin.", 10, "destroy", "add_box"),
                ("lapix.", 9, "every_frame", "Game"), ('lapix.objects["', 9, "Crate", "x"), ('lapix.objects["Crate"].', 9, "position", "add_box"),
                ("lapix.mouse.", 9, "x", "position")):
            found = self.names(typed, after)
            self.assertIn(wanted, found, typed)
            self.assertNotIn(unwanted, found, typed)
        for typed in ("x = 1.", 'print("some te', "nothing."):
            self.assertEqual(self.names(typed, 5), set(), typed)

    def test_mistakes(self):
        check = lambda text: [(m["line"], m["bad"]) for m in self.editor.do_check("game.py", text)]
        self.assertEqual(check(GAME), [])
        self.assertEqual(check(GAME.replace("game.frame\n", "game.frame)\n")), [(3, True)])
        self.assertEqual(check(GAME.replace("coin.x += 1", "coin.x += ")), [(10, True)])
        self.assertEqual(check(GAME.replace('objects["Man"]', 'objects["Nam"]')), [(8, False)])

    def test_files(self):
        got = self.editor.get_text("game.py")
        self.assertEqual(got["text"], GAME)
        os.utime(self.editor.path("game.py"), (1, 1))         # Another program saved it
        self.assertEqual(self.editor.do_save_text("game.py", "new", got["changed"]), {"conflict": True})
        self.assertEqual(self.editor.get_text("game.py")["text"], GAME)
        self.editor.do_save_text("game.py", "a\r\nb\r\n")
        self.assertEqual(self.editor.get_text("game.py")["text"], "a\r\nb\r\n")
        for name in ("../x.py", "x.sh", ".bashrc"):
            with self.assertRaises(ValueError):
                self.editor.do_save_text(name, "")

    def test_finding(self):
        self.assertEqual([one["line"] for one in self.editor.get_uses("Man")], [8, 5])
        self.assertEqual([one["line"] for one in self.editor.get_search("COIN")], [9, 10])
        self.assertEqual(self.editor.get_games()["games"], ["game.py"])

    def test_every_feature_can_be_inserted(self):
        """What a click puts into the code has to be right as it is, apart from the names of the game's own things."""
        import lapix
        from lapix import check, game as making
        world = lapix.World(lapix.Game("T", 640, 480, folder=self.editor.folder).frame)
        world.add_box("Name")
        objects, rules = {"game": lapix.Game, "world": making.World, "camera": making.Camera, "game.frame": making.Frame}, []
        for one in features.features():
            plain = re.sub(r"\$\{\d+:((?:[^}\\]|\\.)*)\}", r"\1", one["insert"])
            ast.parse(plain)
            self.assertTrue(one["doc"], one["name"])
            if one["rules"]:
                rules.append(plain if one["owner"] != "Things" else "thing." + plain)
            elif one["owner"]:
                self.assertTrue(hasattr(objects[one["example"]], one["name"]), one["name"])
        text = "import lapix\nthing = lapix.objects['Name']\n" + "\n".join(rules)
        wrong = [str(one) for one in check.rules(world.frame, text, lambda line: ("rules.py", line)) if "isn't defined" not in one["message"] and "at_start" not in one["message"] and "no material" not in one["message"]]
        self.assertEqual(wrong, [])
        self.assertGreater(len(rules), 100)

    def test_around(self):
        outside, inside = self.editor.do_around(GAME, 5), self.editor.do_around(GAME, 9)
        self.assertEqual((outside["rules"], outside["names"]["Game"], outside["names"]["World"]), (False, ["game"], ["world"]))
        self.assertEqual((inside["rules"], inside["names"]["Things"]), (True, ["man", "coin"]))
        self.assertEqual(set(outside["objects"]), {"Crate", "Man", "Ball", "Rules"})
        self.assertTrue(self.editor.do_around("import lapix\n", 0)["rules"])


if __name__ == "__main__":
    unittest.main()

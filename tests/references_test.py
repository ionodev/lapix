"""Checks what "Copy for Claude" copies: python3 references_test.py"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..")]
from lapix import editor  # noqa: E402

GAME = '''from lapix import *
game = Game("T", 100, 100)
world = game.open_frame("levels/town.frame3d")
world.add_python("Rules", """
import lapix
crate = lapix.objects["Crate"]

@lapix.every_frame
def update():
    crate.x += 1
""")
'''
LEVEL = {"camera": {"at": [0, 5, 0], "turned": [0, 90]}, "materials": {"Wood": {"picture": "wood.png", "colour": [255, 255, 255]}},
         "objects": {"Crate": {"kind": "box", "size": [4, 4, 4], "material": "Wood", "solid": "still"}, "Lamp": {"kind": "light"}},
         "things": [{"object": "Crate", "at": [0, 2, 10]}, {"object": "Crate", "at": [50, 2, 10.12345], "turned": [0, 45, 0], "id": "Crate 2"}, {"object": "Lamp", "at": [1, 9, 12]}]}


class ReferencesTest(unittest.TestCase):
    def setUp(self):
        self.editor = editor.Editor(self.enterContext(tempfile.TemporaryDirectory()))
        self.editor.do_save_text("game.py", GAME, "")

    def ask(self, what, **given):
        return self.editor.do_reference(what, **given)["text"]

    def test_an_object(self):
        told = self.ask("things", file="levels/town.frame3d", data=LEVEL, chosen=[1], saved=False)
        for words in ("Crate#2 in levels/town.frame3d (with changes that aren't saved yet)\nat (50, 2, 10.123), turned (0, 45, 0), id 'Crate 2'\n", "Crate: box, size (4, 4, 4)", "material Wood: picture wood.png",
                      '  game.py:6: crate = lapix.objects["Crate"]\n', '  game.py:3: world = game.open_frame("levels/town.frame3d")\n'):
            self.assertIn(words, told)
        self.assertTrue(self.ask("things", file="a.frame3d", data=LEVEL, chosen=[2]).startswith("Lamp in a.frame3d\n"))
        self.assertIn("at (0, 5, 0), turned (0, 90)", self.ask("things", file="a.frame3d", data=LEVEL, chosen=[-1]))
        self.assertRaises(ValueError, self.ask, "things", file="a.frame3d", data=LEVEL)

    def test_an_area(self):
        told = self.ask("things", file="a.frame3d", data=LEVEL, chosen=[0, 1], area=[[-2, 0, 0], [52, 10, 20]])
        self.assertIn("An area of a.frame3d: x -2 to 52, y 0 to 10, z 0 to 20\nChosen:\n  Crate#1 at (0, 2, 10)\n  Crate#2 at", told)
        self.assertIn("Also there:\n  Lamp at (1, 9, 12)\n", told)
        told = self.ask("things", file="a.frame3d", data=LEVEL, area=[[-9, None, 0], [9, None, 20]])           # As the view from above shows it
        self.assertIn("x -9 to 9, z 0 to 20\nIn it:\n  Crate#1 at (0, 2, 10)\n  Lamp at", told)
        self.assertNotIn("Crate#2", told)
        self.assertIn("Nothing stands there", self.ask("things", file="a.frame3d", data=LEVEL, area=[[900, None, 0], [990, None, 20]]))

    def test_lines(self):
        told = self.ask("lines", file="game.py", text=GAME, first=10, last=10, mistakes=[[10, "no such thing"]])
        self.assertEqual(told, "game.py, line 10, in update()\n 10      crate.x += 1\nMistake on line 10: no such thing\n")
        self.assertIn("game.py, lines 1 to 3 (with changes", self.ask("lines", file="game.py", text=GAME, first=3, last=1, saved=False))

    def test_a_mistake(self):
        self.assertRaises(ValueError, self.ask, "mistake")
        self.editor.lines = ["Traceback (most recent call last):", "old", "ValueError: old", "lapix: T: ready for linux in 1.0 seconds", "Traceback (most recent call last):", '  File "%s/game.py", line 10, in update' % self.editor.folder, "    crate.x += 1",
                             '  File "/elsewhere/rules.py", line 9, in write', "AttributeError: no x", "it goes on"]
        told = self.ask("mistake")
        for words in ('File "game.py", line 10, in update', 'File "rules.py", line 9', "AttributeError: no x\ngame.py, line 10, in update():\n", ">10      crate.x += 1\n"):
            self.assertIn(words, told)
        for words in ("old", "goes on", self.editor.folder, "/elsewhere"):
            self.assertNotIn(words, told)
        self.editor.lines += ["lapix: %s/water.wgsl, line 4: unknown" % self.editor.folder]
        self.assertEqual(self.ask("mistake"), "A mistake of the game:\n  lapix: water.wgsl, line 4: unknown\n")

    def test_something_in_the_running_game(self):
        told = self.ask("running", one={"name": "Crate", "which": 2, "place": [1, 2, 3.00001], "values": [], "visible": True}, tick=7)
        self.assertTrue(told.startswith("Crate#2 in the running game, at tick 7\nat (1, 2, 3)\nvisible True\nCode that has to do with it:\n  game.py:6:"), told)


if __name__ == "__main__":
    unittest.main()

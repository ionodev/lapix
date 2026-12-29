"""Changes that show in the running game: python3 tests/live_test.py. With `play` it also plays a game without a window and changes it meanwhile."""
import os
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lapix import build, live, play  # noqa: E402
from lapix.__main__ import game_in  # noqa: E402

GAME = '''from lapix import *

game = Game("Live", 960, 720, level="Yard")
yard = World(game.frame, background=(130, 180, 240))
grass, wood = yard.add_material("grass", (80, 130, 70)), yard.add_material("wood", (170, 120, 70))
floor = yard.add_ground("Floor", 300, 300, material=grass)
yard.add_box("Crate", 8, at=[(-20, 4, 40), (0, 4, 40), (20, 4, 40)], material=wood)
yard.add_light("Sun", at=(0, 120, -20), reach=500)
yard.add_textbox("Hint", 12, 12, 150, 21)
yard.camera.look((0, 14, 0), (0, 12, 40))
yard.first_person(floor, speed=40)
cellar = World(game.add_level("Cellar"), background=(16, 14, 24))
cellar.add_ground("Floor", 100, 100, material=cellar.add_material("stone", (110, 110, 130)))
cellar.camera.look((0, 14, 0), (0, 12, 40))
yard.add_python("Rules", "rules.py")

if __name__ == "__main__":
    game.run()
'''
RULES = '''import lapix
ticks = 0
SPEED = 1
seen = []

def turned(crate):
    return crate.yaw + SPEED

@lapix.every_frame
def update():
    global ticks
    ticks += 1
    for crate in lapix.objects["Crate"]:
        crate.yaw = turned(crate)

class Score:
    points = 3
    def told(self):
        return "points: %d" % self.points

score = Score()

@lapix.at_start
def begin():
    lapix.text("Hint").write("Hello")
'''


class Folder(unittest.TestCase):
    def setUp(self):
        self.place = tempfile.TemporaryDirectory(prefix="lapix-live")
        self.addCleanup(self.place.cleanup)
        self.texts = {}
        self.put("game.py", GAME)
        self.put("rules.py", RULES)
        old = sys.orig_argv
        self.addCleanup(setattr, sys, "orig_argv", old)
        sys.orig_argv = [sys.executable, os.path.join(ROOT, "bin", "lapix"), "run", self.path("game.py")]

    def path(self, name): return os.path.join(self.place.name, name)

    def put(self, name, text):
        self.texts[name] = text
        with open(self.path(name), "w") as file:
            file.write(text)

    def make(self, game, folder):
        """As run() does, but in this test's own place."""
        os.environ["LAPIX_AGAIN"] = folder
        try:
            return build.make(game, "linux")
        finally:
            del os.environ["LAPIX_AGAIN"]

    def edit(self, name, *pairs):
        text = self.texts[name]
        for old, new in pairs:
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        self.put(name, text)


class Following(Folder):
    def test_it_builds_when_a_file_was_saved(self):
        game = game_in(self.path("game.py"))
        folder = os.path.join(self.place.name, "export", "played")
        self.make(game, folder)
        told = os.path.join(folder, "live.txt")

        class Program:
            over = None
            def poll(self): return self.over
        program, said = Program(), []
        print_ = live.__dict__.setdefault("print", print)
        live.print = lambda *words, **_: said.append(" ".join(words))
        self.addCleanup(setattr, live, "print", print_)
        watching = threading.Thread(target=live.follow, args=(game, folder, program))
        watching.start()
        try:
            time.sleep(0.5)
            self.assertFalse(os.path.exists(told), "nothing was changed yet")
            self.edit("rules.py", ("SPEED = 1", "SPEED = = 1"))
            self.until(lambda: said)
            self.assertIn("rules.py:3", said[0])
            self.assertFalse(os.path.exists(told), "a mistake doesn't get into the game")
            self.edit("rules.py", ("SPEED = = 1", "SPEED = 2"))
            self.until(lambda: os.path.exists(told))
            with open(os.path.join(folder, "rules.py")) as file:
                self.assertIn("SPEED = 2", file.read())
        finally:
            program.over = 0
            watching.join()

    def until(self, what):
        end = time.monotonic() + 15
        while not what():
            self.assertLess(time.monotonic(), end, "nothing happened")
            time.sleep(0.05)


@unittest.skipUnless("play" in sys.argv, "needs the engine")
class Playing(Folder):
    def setUp(self):
        super().setUp()
        os.environ["LAPIX_LIVE"] = "1"
        self.addCleanup(os.environ.pop, "LAPIX_LIVE")
        game = game_in(self.path("game.py"))
        self.folder = self.make(game, os.path.join(self.place.name, "export", "played"))
        self.player = play.Player(game, self.folder, self.place.name)
        self.addCleanup(self.player.close)
        self.ask, self.get = self.player.ask, self.player.get
        self.player.wait(0.5)

    def changed(self):
        """Builds it again and gives whether the game had to start again."""
        self.assertTrue(live.build_again(self.folder))
        again = self.player._order("change")
        self.player.wait(0.2)
        said = self.player.said()
        self.assertNotIn("Traceback", said, said)
        return again

    def test_rules(self):
        ticks, seen = self.ask("ticks"), self.ask("seen.append(5) or id(update)")
        self.edit("rules.py", ("SPEED = 1\n", "import math\n\n\nSPEED = 0\n"), ("ticks += 1", "ticks += 1\n    extra()"), ("class Score", "def extra():\n    seen.append(math.floor(6.5))\n\n@lapix.every_frame\ndef other():\n    lapix.objects['Crate'][-1].y = 9\n\nclass Score"),
                  ('"points: %d"', '"score: %d"'), ("points = 3", "points = 4"))
        self.assertFalse(self.changed())
        self.assertGreater(self.ask("ticks"), ticks, "what the rules counted stays")
        self.assertEqual(self.ask("id(update)"), seen)
        self.assertEqual(self.ask("seen")[:2], [5, 6])
        self.assertEqual(self.ask("score.told()"), "score: 4")
        self.assertEqual(self.get("Crate#3.y"), 9)
        yaw = self.get("Crate.yaw")
        self.player.wait(0.2)
        self.assertEqual(self.get("Crate.yaw"), yaw, "it doesn't turn any more")
        self.assertEqual(self.ask("update.__code__.co_firstlineno"), self.texts["rules.py"].split("\n").index("def update():") + 1, "errors name the right line")

    def test_things(self):
        self.ask("setattr(lapix.objects['Crate'][2], 'worth', 7)")
        self.ask("lapix.objects['Crate'][2].move_to(20, 30, 40)")
        ticks = self.ask("ticks")
        # The first is gone, the second moved, the third stays as the rules left it, and there is a new one
        self.edit("game.py", ("at=[(-20, 4, 40), (0, 4, 40), (20, 4, 40)]", "at=[(20, 4, 40), (5, 4, 60)]"), ("(130, 180, 240)", "(200, 60, 60)"), ("(170, 120, 70)", "(40, 60, 200)"),
                  ('yard.add_light', 'yard.add_sphere("Ball", 6, at=(-15, 8, 40), material=wood)\nyard.add_light'))
        self.player.picture("before")
        self.assertFalse(self.changed())
        self.player.picture("after")
        self.assertGreater(self.ask("ticks"), ticks)
        self.assertEqual(self.player.count("Crate"), 2)
        self.assertEqual(self.ask("[tuple(round(v) for v in c.position) for c in lapix.objects['Crate'] if hasattr(c, 'worth')]"), [(20, 30, 40)])
        self.assertIn((5, 4, 60), self.ask("[tuple(round(v) for v in c.position) for c in lapix.objects['Crate']]"))
        self.assertEqual(self.player.count("Ball"), 1)
        from PIL import Image
        with Image.open(os.path.join(self.place.name, "after.png")) as shown:
            self.assertEqual(shown.convert("RGB").getpixel((900, 60)), (200, 60, 60))
        if os.environ.get("KEEP"):
            for name in "before", "after":
                os.replace(self.path(name + ".png"), os.path.join(os.environ["KEEP"], "live_%s.png" % name))

    def test_other_level(self):
        self.ask("lapix.go_to('Cellar')")
        self.player.wait(0.2)
        self.edit("game.py", ("(16, 14, 24)", "(0, 200, 0)"), ("(0, 4, 40), ", ""))
        self.assertFalse(self.changed())
        self.assertEqual(self.ask("lapix.level"), "Cellar")
        self.player.picture("cellar")
        from PIL import Image
        with Image.open(self.path("cellar.png")) as shown:
            self.assertEqual(shown.convert("RGB").getpixel((900, 60)), (0, 200, 0))
        self.ask("lapix.go_to('Yard')")
        self.player.wait(0.2)
        self.assertEqual(self.player.count("Crate"), 2)

    def test_starting_again(self):
        self.player.hold("w", 0.5)
        self.player.look(200)
        place, heading = self.ask("lapix.player.position"), self.ask("lapix.player.heading")
        self.edit("game.py", ("speed=40", "speed=80"))
        self.assertTrue(self.changed())
        self.assertLess(self.ask("ticks"), 40, "it began again")
        self.assertEqual(self.ask("lapix.player.speed"), 80)
        for a, b in zip([*place, *heading], [*self.ask("lapix.player.position"), *self.ask("lapix.player.heading")]):
            self.assertAlmostEqual(a, b, 1)

    def test_nothing(self):
        self.edit("rules.py", ("import lapix\n", "import lapix\n# A remark\n"))
        self.assertFalse(self.changed())


if __name__ == "__main__":
    unittest.main(argv=[a for a in sys.argv if a != "play"])

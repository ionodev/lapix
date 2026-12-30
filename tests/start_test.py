"""The command lapix, its starter game, its guide and the README: python3 start_test.py [play]. play builds and plays both games on a hidden screen."""
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LAPIX = os.path.join(ROOT, "bin", "lapix")
with open(os.path.join(ROOT, "lapix", "AGENTS.template.md"), encoding="utf-8") as guide:
    BLOCKS = re.findall(r"```python\n(.*?)```", guide.read(), re.S)
WALK = """
hold("w", 0.4); expect(ask("lapix.player.position")[2] > -45, "walks"); picture("walks")
set("Camera.place", (50, 13, 58)); until("count('Light') == 2", 3); expect(ask("found") == 1, "a light was taken"); picture("taken")
"""


PEOPLE = """
left = get("Man.x"); wait(1.2); expect(get("Man.x") > left + 8, "he walks")
set("Camera.place", (10, 14, 26)); wait(0.3); press("e"); wait(0.8); expect(ask("woman.doing") == "talk", "she talks")
press("e"); wait(1.5); press("e"); wait(0.2); expect(ask("woman.doing") == "idle", "and stops")
step(1); set("Camera.place", (-60, 14, 26)); step(1); expect(not ask("lapix.text('Hint').box.__dict__['_visible']"), "the box goes with its words")
"""


def said(*words, folder=None):
    done = subprocess.run([sys.executable, *words], capture_output=True, text=True, cwd=folder)
    return done.stdout + done.stderr


def written(**files):
    folder = tempfile.mkdtemp()
    for name, text in files.items():
        with open(os.path.join(folder, name + ".py"), "w", encoding="utf-8") as file:
            file.write(text)
    return folder


GAME, RULES = BLOCKS[:2]


class StartTest(unittest.TestCase):
    def test_new_game(self):
        made = os.path.join(tempfile.mkdtemp(), "fresh")
        self.assertIn("lapix run", said(LAPIX, "new", made))
        self.assertEqual(sorted(os.listdir(made)), ["AGENTS.md", "game.lapix", "game.py", "levels", "rules.py"])
        self.assertEqual(said(LAPIX, "check", made + "/game.py"), "No mistakes found\n")

    def test_guide(self):
        self.assertEqual(said(LAPIX, "check", written(game=GAME, rules=RULES) + "/game.py"), "No mistakes found\n")

    def test_readme(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as file:
            game, = re.findall(r"```python\n(.*?)```", file.read(), re.S)
        self.assertEqual(said(LAPIX, "check", written(game=game) + "/game.py"), "No mistakes found\n")

    def test_examples(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "examples"))):
            self.assertEqual(said(LAPIX, "check", os.path.join(ROOT, "examples", name, "game.py")), "No mistakes found\n", name)

    def test_mistakes(self):
        def mistake(rules, game=GAME): return said(LAPIX, "check", written(game=game, rules=rules) + "/game.py")
        self.assertIn("lapix.text", BLOCKS[2])
        self.assertIn("rules.py:2: texts and menus are there from at_start on", mistake('import lapix\nhint = lapix.text("Hint")\n'))
        self.assertIn("lapix has no plyer. Did you mean player?", mistake("import lapix\n@lapix.every_frame\ndef update(): lapix.plyer.frozen\n"))
        self.assertIn("the rules need  import lapix", mistake("def update(): lapix.quit()\n"))
        self.assertEqual("No mistakes found\n", mistake("import lapix\ndef near(name):\n    thing = lapix.objects[name]\n    return thing.x + thing.z\n"))
        self.assertIn("only works in the rules", mistake(RULES, "import lapix\nlapix.every_frame\n" + GAME))

    def test_help(self):
        self.assertIn("lapix.ray(", said(LAPIX, "features", "ray", "--rules"))


if __name__ == "__main__":
    if sys.argv[1:] == ["play"]:
        made = os.path.join(tempfile.mkdtemp(), "fresh")
        said(LAPIX, "new", made)
        for folder, test in (made, WALK), (written(game=GAME, rules=RULES), next(b for b in BLOCKS if "expect(" in b)):
            with open(os.path.join(folder, "test.py"), "w", encoding="utf-8") as file:
                file.write(test)
            print(folder, said(LAPIX, "play", "game.py", "test.py", folder=folder)[-1500:])
        print(said(LAPIX, "play", os.path.join(ROOT, "examples", "people", "game.py"), written(test=PEOPLE) + "/test.py")[-1500:])
        print(said(LAPIX, "play", os.path.join(ROOT, "examples", "stars", "game.py"), os.path.join(ROOT, "tests", "stars_play.py"))[-1500:])
        sys.exit()
    unittest.main()

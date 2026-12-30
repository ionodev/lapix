"""Tries what the guides say: python3 tests/guides_test.py. Links lead somewhere, examples of games can be built, every function in an example exists
and takes what it is given, commands are commands, event lists become rules, and the reference is as new as the code. With `play` it also plays."""
import ast
import inspect
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
import reference  # noqa: E402
from lapix import __main__ as main, build, events, game as making, play, spu, starter  # noqa: E402
from lapix.editor import code  # noqa: E402

LAPIX = os.path.join(ROOT, "bin", "lapix")
FILES = ["README.md", "ROADMAP.md", "engine/README.md", "crocotile/README.md", "lapix/AGENTS.template.md"] + ["guides/" + name for name in sorted(os.listdir(os.path.join(ROOT, "guides")))]
TEXTS = {name: open(os.path.join(ROOT, name), encoding="utf-8").read() for name in FILES if name.endswith(".md")}


def blocks(kind):
    """(file, line, text) of all examples of this kind."""
    for name, text in TEXTS.items():
        for found in re.finditer(r"^```%s\n(.*?)^```" % kind, text, re.S | re.M):
            yield name, text[:found.start()].count("\n") + 2, found[1]


def anchors(text):
    return {re.sub(r"[^\w -]", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line).lower()).strip().replace(" ", "-") for line in re.findall(r"^#+ (.+)$", re.sub(r"^```.*?^```", "", text, flags=re.S | re.M), re.M)}


class Guides(unittest.TestCase):
    def test_links(self):
        for name, text in TEXTS.items():
            for link in re.findall(r"\]\(([^)\s]+)\)", re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)):
                if re.match(r"\w+:", link):
                    self.assertTrue(link.startswith("https://"), link)
                    continue
                path, _, spot = link.partition("#")
                whole = os.path.normpath(os.path.join(ROOT, os.path.dirname(name), path)) if path else os.path.join(ROOT, name)
                self.assertTrue(os.path.exists(whole), "%s: %s" % (name, link))
                if spot:
                    with open(whole, encoding="utf-8") as file:
                        self.assertIn(spot, anchors(file.read()), "%s: %s" % (name, link))

    def test_reference(self):
        self.assertEqual(TEXTS["guides/reference.md"], reference.text(), "run  python3 tools/reference.py")

    def test_commands(self):
        known = set(re.findall(r"^lapix ([\w-]+)", main.__doc__, re.M))
        for name, line, text in blocks("bash"):
            for command in re.findall(r"^(?:\{lapix\}|lapix) ([a-z][\w-]*)(.*)$", text, re.M):
                self.assertIn(command[0], known, "%s:%d" % (name, line))
                for mark in re.findall(r"(--[\w-]+)", command[1].split("#")[0]):
                    self.assertIn(mark, main.__doc__, "%s:%d" % (name, line))
        for name, text in TEXTS.items():
            for command in re.findall(r"`(?:\{lapix\}|lapix) ([a-z][\w-]*)[^`]*`", text):
                self.assertIn(command, known, name)

    def test_python(self):
        """Examples are Python, and what they call exists and takes these arguments."""
        rules = {name: members for name, members in code.rules_classes().items()}
        count = 0
        for name, line, text in blocks("python"):
            where = "%s:%d" % (name, line)
            try:
                tree = ast.parse(text)
            except SyntaxError as problem:
                self.fail("%s: %s" % (where, problem))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "lapix" and node.attr != "spu":
                    self.assertIn(node.attr, code.RULES, where)
                if isinstance(node, ast.Attribute) and ast.unparse(node.value) == "lapix.player":
                    self.assertIn(node.attr, rules["Player"], where)
                if not (isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))):
                    continue
                owner, called = (ast.unparse(node.func.value), node.func.attr) if isinstance(node.func, ast.Attribute) else ("", node.func.id)
                known = {"world": making.World, "yard": making.World, "cellar": making.World, "game": making.Game, "chip": spu.Spu}.get(owner)
                if known:
                    self.assertTrue(hasattr(known, called), "%s: %s.%s" % (where, owner, called))
                function = getattr(known, called) if known else getattr(making, called) if not owner and called in ("Game", "World") else None
                if function:
                    count += 1
                    given = [None] * len(node.args)
                    try:
                        inspect.signature(function).bind(*([None] if known else []), *given, **{one.arg: None for one in node.keywords if one.arg})
                    except TypeError as problem:
                        self.fail("%s: %s: %s" % (where, ast.unparse(node), problem))
                elif owner == "lapix" or owner == "lapix.player":
                    count += 1
                    _, sign, _ = rules["lapix" if owner == "lapix" else "Player"][called]
                    if sign.startswith("(") and sign != "()":
                        takes = ast.parse("def f%s: pass" % sign).body[0].args
                        names = {one.arg for one in takes.args + takes.kwonlyargs}
                        if not takes.kwarg:
                            self.assertLessEqual({one.arg for one in node.keywords if one.arg}, names, "%s: %s" % (where, ast.unparse(node)))
                        if not takes.vararg:
                            self.assertLessEqual(len(node.args), len(takes.args), where)
        self.assertGreater(count, 60)

    def test_words_of_playtests(self):
        words = set(play.WORDS) | set(dir(__builtins__)) | {"player_position"}
        for name, line, text in blocks("python"):
            tree = ast.parse(text)
            called = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
            if called & {"expect", "hold", "press", "until"} and "import" not in text:
                self.assertLessEqual(called, words | set(__builtins__ if isinstance(__builtins__, dict) else dir(__builtins__)), "%s:%d" % (name, line))

    def games(self):
        """Whole games in the guides, with their rules if these come right after them."""
        for name in TEXTS:
            mine = [(line, text) for file, line, text in blocks("python") if file == name]
            for n, (line, text) in enumerate(mine):
                if "from lapix import *" in text and "Game(" in text and "art/" not in text and "open_frame(" not in text:
                    yield name, line, text, next((other for _, other in mine[n + 1:] if other.startswith("import lapix")), "import lapix\n")

    def test_whole_games(self):
        found = list(self.games())
        self.assertGreaterEqual(len(found), 2)
        for name, line, text, rules in found:
            self.assertEqual(self.said("check", self.written(text, rules)), "No mistakes found\n", "%s:%d" % (name, line))

    def test_rules_of_the_starter(self):
        """What the guides add to a new game's rules."""
        for name, line, text in blocks("python"):
            if name in ("guides/first-game.md", "guides/rules.md") and text.startswith("import lapix"):
                self.assertEqual(self.said("check", self.starter(text)), "No mistakes found\n", "%s:%d" % (name, line))

    def test_events(self):
        for name, line, text in blocks("json"):
            rules = events.Rules(events.complete({"values": {"found": 0}, "events": [json.loads(text)]}))
            self.assertEqual(rules.write()[2], [], "%s:%d" % (name, line))
        text = TEXTS["guides/events.md"]
        table = text[text.index("## Calculations"):text.index("Texts show")]
        for row in re.findall(r"^\| (`.*?) \|", table, re.M):
            for words in re.findall(r"`([^`]+)`", row):
                if words not in events.FUNCTIONS:
                    made = events.Rules(events.complete({"values": {"found": 0}, "controls": {"Name": {"kind": "field"}, "Choices": {"kind": "list"}}, "events": [{"do": [{"do": "set", "value": "found", "number": words}]}]}), ["Crate", "Big Crate"])
                    self.assertEqual(made.write()[2], [], words)
        named = set(re.findall(r"\*([A-Z][^*]+)\*", text)) | set(re.findall(r"\*([A-Z][^*]+)\*", TEXTS["guides/first-game.md"]))
        said = [re.sub(r"\{\w+\}", "", words).lower() for known in (events.CONDITIONS, events.ACTIONS) for _, words, _ in known.values()]
        for one in "Start loop", "Only one action when event loops", "Run this event once", "Restrict actions", "Collision between", "Is overlapping", "Destroy", "Create":
            self.assertTrue(any(one.lower() in words for words in said), one)
        self.assertIn("Start loop", named)

    def test_shader(self):
        if not build._fresh(os.path.join(build.ENGINE, "target", "release", "lapix")):
            self.skipTest("the engine isn't compiled")
        text, = [text for _, _, text in blocks("wgsl")]
        path = self.written('from lapix import *\ngame = Game("S", 320, 240)\nworld = World(game.frame)\nworld.add_material("screen", shader="shaders/television.wgsl", values=dict(broken=0))\nworld.add_box("Set", material="screen")\n', None)
        os.mkdir(os.path.join(os.path.dirname(path), "shaders"))
        with open(os.path.join(os.path.dirname(path), "shaders", "television.wgsl"), "w") as file:
            file.write(text)
        self.assertEqual(self.said("check", path), "No mistakes found\n")

    def test_pictures_and_sounds(self):
        """The two scripts of the art guide run as they are."""
        import wave
        import numpy as np
        from PIL import Image
        scripts = [text for file, _, text in blocks("python") if file == "guides/art.md"]
        folder = tempfile.mkdtemp()
        Image.effect_noise((1000, 800), 60).save(os.path.join(folder, "wall.jpg"))
        with wave.open(os.path.join(folder, "note.wav"), "wb") as file:
            file.setparams((1, 2, 22050, 0, "NONE", ""))
            file.writeframes((np.sin(np.arange(11025) / 22050 * 2 * np.pi * 293.7) * 9000).astype("<i2").tobytes())
        for script in scripts:
            done = subprocess.run([sys.executable, "-c", script], cwd=folder, env={**os.environ, "PYTHONPATH": ROOT}, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
        with Image.open(os.path.join(folder, "wall.png")) as made:
            self.assertEqual((made.size, len(made.getcolors()) <= 16), ((128, 128), True))
        self.assertGreater(os.path.getsize(os.path.join(folder, "music.wav")), 100000)

    def test_nothing_internal(self):
        for name, text in TEXTS.items():
            for word in "TODO", "TBD", "scratch", "the user wants", "Fusion 2.5", "3D frame":
                self.assertNotIn(word, text, name)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_played(self):
        """The first game's rules, and the small game of the guide for language models as its own test plays it."""
        rules = next(text for file, _, text in blocks("python") if file == "guides/first-game.md" and text.startswith("import lapix"))
        said = self.play(self.starter(rules), 'low = get("Light.y"); wait(0.5); expect(abs(get("Light.y") - low) > 0.2, "they float"); wait(2); expect(8.9 <= get("Light.y") <= 11.1, "around 9")')
        self.assertIn("Everything went well", said, said)
        mine = [text for file, _, text in blocks("python") if file == "lapix/AGENTS.template.md"]
        said = self.play(self.written(mine[0], mine[1]), next(text for text in mine if "expect(" in text))
        self.assertIn("Everything went well", said, said)

    # -- What they need
    def written(self, game, rules):
        folder = tempfile.mkdtemp(prefix="lapix-guides")
        for name, text in ("game.py", game), ("rules.py", rules):
            if text is not None:
                with open(os.path.join(folder, name), "w", encoding="utf-8") as file:
                    file.write(text)
        return os.path.join(folder, "game.py")

    def starter(self, rules):
        folder = os.path.join(tempfile.mkdtemp(prefix="lapix-guides"), "game")
        path = starter.make(folder)
        with open(os.path.join(folder, "rules.py"), "w", encoding="utf-8") as file:
            file.write(rules)
        return path

    def said(self, *words):
        done = subprocess.run([sys.executable, LAPIX, *words], capture_output=True, text=True)
        return done.stdout + done.stderr

    def play(self, path, test):
        with open(os.path.join(os.path.dirname(path), "test.py"), "w", encoding="utf-8") as file:
            file.write(test)
        return self.said("play", path, os.path.join(os.path.dirname(path), "test.py"))


if __name__ == "__main__":
    unittest.main(argv=[a for a in sys.argv if a != "play"])

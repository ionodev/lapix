"""Checks saved games in a browser's storage and on a disk, without the engine: python3 saves_test.py. engine/tests/saves plays them in a game."""
import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SOURCES = "engine/python/rules.py", "engine/python/host.py", "engine/python/saves.py", "engine/python/pads.py", "engine/python/fast.py", "engine/python/levels.py", "engine/python/moments.py", "engine/python/controls.py", "engine/python/behind.py"


class Storage:
    """localStorage as browsers have it, with so much room for all pages of an address."""

    def __init__(self, room=10 ** 9):
        self.kept, self.room = {}, room

    length = property(lambda self: len(self.kept))
    def key(self, n): return list(self.kept)[n]
    def getItem(self, key): return self.kept.get(key)
    def removeItem(self, key): self.kept.pop(key, None)

    def setItem(self, key, text):
        if sum(len(k) + len(v) for k, v in {**self.kept, key: text}.items()) > self.room:
            raise RuntimeError("QuotaExceededError")
        self.kept[key] = text


class Blocked(types.ModuleType):
    @property
    def localStorage(self): raise RuntimeError("SecurityError: The operation is insecure.")


def start(game, web=False):
    """The lapix module of a game that has just started."""
    names = {"__name__": "_lapix_rules", "_access": lambda iid, what, *_: game if what == "game" else "", "_host": lambda *_: None}
    if web:
        names["_web_write"] = names["_web_read"] = None
    out, err = sys.stdout, sys.stderr
    try:
        for source in SOURCES:
            with open(os.path.join(ROOT, source), encoding="ascii") as file:
                exec(compile(file.read(), source, "exec"), names)
        names["API"]["new"]()
    finally:
        sys.stdout, sys.stderr = out, err
    return names["lapix"]


class SavesTest(unittest.TestCase):
    def setUp(self):
        self.said = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.said))
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(mock.patch.dict(os.environ, {"XDG_DATA_HOME": self.folder}))
        for name in ("LAPIX_SAVES", "LAPIX_PLAYTEST"):
            os.environ.pop(name, None)

    def browser(self, storage):
        js = Blocked("js") if storage == "blocked" else types.ModuleType("js")
        if storage != "blocked":
            js.localStorage = storage
        self.enterContext(mock.patch.dict(sys.modules, {"js": js}))

    def test_another_name(self):
        """What was saved under an old name comes along once, and stays there too."""
        storage = Storage()
        self.browser(storage)
        old = start("Old name", True)
        old.save("a", [1]); old.save("a", [2]); old.settings("Old name", music=5)["music"] = 9
        new = start("New name", True)
        new.was_called("Older", "Old name")
        self.assertEqual((new.load("a"), new.settings("New name", music=5)["music"]), ([2], 9))
        new.save("a", [3]); start("New name", True).was_called("Old name")
        self.assertEqual((start("New name", True).load("a"), start("Old name", True).load("a")), ([3], [2]))
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.folder}):                    # On a disk
            old = start("Old name"); old.save("b", {"c": 1}); old.settings("Old name", music=5)["music"] = 8
            new = start("New name"); new.was_called("Old name")
            self.assertEqual((new.load("b"), new.settings("New name", music=5)["music"], start("Old name").load("b")), ({"c": 1}, 8, {"c": 1}))
        self.browser("blocked")
        start("New name", True).was_called("Old name")                                         # Nothing happens

    def test_browser(self):
        storage = Storage()
        self.browser(storage)
        one, two = start("My game", True), start("My game 2", True)
        self.assertTrue(one.save("a", [1]) and one.save("a", [2]) and two.save("a", {"b": 3}))
        self.assertEqual(sorted(storage.kept), ["my-game-2/saves/a.json", "my-game/saves/a.before.json", "my-game/saves/a.json"])
        one = start("My game", True)
        self.assertEqual((one.load("a"), list(one.saves()), one.load("b", 7)), ([2], ["a"], 7))
        storage.kept["my-game/saves/a.json"] = "{"
        self.assertEqual((one.load("a"), list(one.saves())), ([1], ["a"]))
        self.assertTrue(one.save("a", [3]) and one.forget("a"))
        self.assertEqual((one.saves(), two.load("a"), list(storage.kept)), ({}, {"b": 3}, ["my-game-2/saves/a.json"]))

    def test_full_browser(self):
        storage = Storage(1000)
        self.browser(storage)
        game = start("Full", True)
        self.assertTrue(game.save("a", "x" * 300) and game.save("a", "y" * 300) and game.save("a", "z" * 600))        # The one before had to go
        self.assertEqual((start("Full", True).load("a"), len(storage.kept)), ("z" * 600, 1))
        self.assertFalse(game.save("a", "w" * 2000))
        self.assertEqual((game.load("a"), start("Full", True).load("a")), ("w" * 2000, "z" * 600))                    # What was kept is still there
        self.assertIn("isn't kept: QuotaExceededError", self.said.getvalue())
        self.assertTrue(game.save("a", 1))
        self.assertEqual(start("Full", True).load("a"), 1)

    def test_blocked_browser(self):
        for storage in ("blocked", None):
            self.browser(storage)
            game = start("Blocked", True)
            self.assertEqual((game.load("a", 5), game.saves(), game.save("a", 6), game.load("a", 5), list(game.saves())), (5, {}, False, 6, ["a"]))
            self.assertFalse(game.forget("a"))
            self.assertEqual(game.load("a", 5), 5)

    def test_disk(self):
        game = start("\u00c5pen / D\u00f8r")
        self.assertTrue(game.save("a", (1, 2)))
        folder = os.path.join(self.folder, "\u00e5pen---d\u00f8r", "saves")
        self.assertEqual(os.listdir(folder), ["a.json"])
        with open(os.path.join(folder, "a.json"), encoding="utf-8") as file:
            self.assertEqual(json.load(file)["data"], [1, 2])
        for step in ("replace", "fsync"):                         # The disk fails in the middle
            with mock.patch.object(os, step, side_effect=OSError(28, "No space left on device")):
                self.assertFalse(game.save("a", 3))
            self.assertEqual((os.listdir(folder), start("\u00c5pen / D\u00f8r").load("a")), (["a.json"], [1, 2]))
        self.assertIn("No space left", self.said.getvalue())

    def test_a_crash_between_any_two_steps(self):
        """Whatever was the last thing that reached the disk, the game starts with the old save or the new one."""
        class Dead(BaseException):
            pass
        game = start("Crash")
        for data in (1, 2):
            game.save("a", data)
        seen, real = [], {name: getattr(os, name) for name in ("replace", "remove", "fsync")}
        for last in range(6):
            count = 0

            def dying(name):
                def does(*args):
                    nonlocal count
                    count += 1
                    if count > last:
                        raise Dead()
                    return real[name](*args)
                return does
            with contextlib.ExitStack() as stack:
                for name in real:
                    stack.enter_context(mock.patch.object(os, name, dying(name)))
                stack.enter_context(contextlib.suppress(Dead))
                game.save("a", 10 + last)
            seen.append(start("Crash").load("a"))
        self.assertEqual(seen, [2, 2, 2, 13, 14, 15])

    def test_nobody_plays(self):
        os.environ["LAPIX_SAVES"] = ""
        game = start("Speed")
        self.assertTrue(game.save("a", 1) and game.save("a", 2))
        self.assertEqual((game.load("a"), list(game.saves()), os.listdir(self.folder)), (2, ["a"], []))
        self.assertTrue(game.forget("a"))
        self.assertEqual(game.saves(), {})


if __name__ == "__main__":
    unittest.main()

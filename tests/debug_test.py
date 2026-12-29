"""Checks the debugger without a game: python3 debug_test.py"""
import json
import os
import socket
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..")]
from lapix import debug  # noqa: E402

STATE = {"tick": 40, "paused": False, "fps": 60, "target": 60, "fired": [], "frame": {"index": 0, "name": "Main", "width": 9, "height": 9}, "timer": 700,
         "objects": [{"id": 5, "name": "Ball", "type": 2, "x": 1, "y": 2, "z": 5, "values": [7], "visible": True}, {"id": 6, "name": "Ball", "type": 2, "x": 3, "y": 4, "z": 5, "values": [], "visible": True}],
         "python": {"places": {"6": [1, 2, 3]}, "fired": [["jump", "rules.py", 4, 2]]}}


class FakeGame(threading.Thread):
    def __init__(self, debugger, key=None):
        super().__init__(daemon=True)
        port, right = debugger.environment["LAPIX_DEBUG"].split(":")
        self.port, self.key, self.asked = int(port), key or right, []

    def run(self):
        with socket.create_connection(("127.0.0.1", self.port)) as line:
            line.sendall(self.key.encode() + b"\n")
            for request in line.makefile("r", encoding="utf-8"):
                number, *words = request.rstrip("\n").split("\t")
                self.asked.append(words)
                answer = STATE if words[0] == "state" else {"problem": "no"} if words[0] == "python" else True
                line.sendall(json.dumps({"id": int(number), "answer": answer}).encode() + b"\n")


class DebugTest(unittest.TestCase):
    def connect(self):
        debugger = debug.Debugger()
        self.addCleanup(debugger.close)
        FakeGame(debugger, "wrong").start()                   # Another program gets no further
        game = FakeGame(debugger)
        threading.Timer(0.3, game.start).start()
        return debugger.connect(seconds=5), game

    def test_state(self):
        debugger, _ = self.connect()
        state = debugger.state()
        self.assertEqual(state["objects"][1]["place"], [1, 2, 3])
        self.assertEqual([(f.get("function"), f["file"], f["line"]) for f in state["fired"]], [("jump", "rules.py", 4)])
        for spot, value in (("Ball.x", 1), ("ball#2.x", 3), ("ball.z", 5), ("Ball.visible", True), ("timer", 700)):
            self.assertEqual(debugger.get(spot), value, spot)

    def test_changing(self):
        debugger, game = self.connect()
        debugger.set("Ball#2.x", "8")
        debugger.set("Ball.text", "two\nlines")
        debugger.set("Ball.visible", "false")
        self.assertEqual([w for w in game.asked if w[0] == "set"], [["set", "object", "6", "x", "0", "8"], ["set", "object", "5", "text", "0", "two\\nlines"],
                                                                     ["set", "object", "5", "visible", "0", "0"]])
        for spot, value in (("Nobody.x", 1), ("Ball#3.x", 1), ("Ball.x", "a"), ("what", 1), ("...", 1)):
            with self.assertRaises(debug.DebugError):
                debugger.set(spot, value)
        with self.assertRaises(debug.DebugError):
            debugger.python("1")


if __name__ == "__main__":
    unittest.main()

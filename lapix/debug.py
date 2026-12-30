"""Watching a running game: lapix run --debug GAME.py. The terminal and the editor use the same Debugger."""
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time

from . import build, live, system

HELP = """  objects [NAME]        what is in the frame          show NAME[#2]     everything about one
  info                  FPS and ticks                 set NAME.x 100    changes something, see below
  pause, step [N], go   stands still, does N ticks    watch NAME.x      tells when it changes
  events [on|off]       which functions of the rules ran, with their line
  py CODE               runs Python in the game, such as  py points        quit   closes the game
Things to set and watch: x y z, turned[0] and scale[0] (0 to 2 for x, y and z), visible. The second object of a name is NAME#2."""
SPOT = re.compile(r"^(?:(?P<name>.+?)(?:#(?P<which>\d+))?\.)?(?P<field>[a-z]+)(?:\[(?P<index>\d+)\])?$")


class DebugError(ValueError):
    pass


class Debugger:
    """The connection to a game. The game connects to us, on this computer only, and shows a key that only it was given."""

    def __init__(self, known=None):
        self.known, self.key = known or {}, secrets.token_hex(16)
        self.server = socket.create_server(("127.0.0.1", 0))
        self.line, self.waiting, self.number, self.lock = None, b"", 0, threading.RLock()
        self.log, self.logging, self.ticks = [], False, 0

    @property
    def environment(self):
        return {"LAPIX_DEBUG": "%d:%s" % (self.server.getsockname()[1], self.key)}

    def connect(self, program=None, seconds=30):
        """Waits for the game. program: gives up when it has ended."""
        end = time.monotonic() + seconds
        self.server.settimeout(0.2)
        while time.monotonic() < end and not (program and program.poll() is not None):
            try:
                line, _ = self.server.accept()
            except TimeoutError:
                continue
            line.settimeout(3)
            given = b""
            try:
                while b"\n" not in given and len(given) < 100:
                    part = line.recv(100)
                    if not part:
                        break
                    given += part
            except OSError:
                pass
            if secrets.compare_digest(given.strip(), self.key.encode()):
                line.settimeout(5)
                self.line = line
                self.server.close()
                return self
            line.close()
        self.close()
        raise DebugError("the game didn't connect")

    def close(self):
        for one in (self.line, self.server):
            if one:
                one.close()
        self.line = None

    def ask(self, *words):
        with self.lock:
            if not self.line:
                raise DebugError("the game isn't running")
            self.number += 1
            sent = [str(word).replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t") for word in (self.number, *words)]
            try:
                self.line.sendall("\t".join(sent).encode() + b"\n")
                while True:
                    while b"\n" not in self.waiting:
                        part = self.line.recv(1 << 20)
                        if not part:
                            raise ConnectionError
                        self.waiting += part
                    answer, self.waiting = self.waiting.split(b"\n", 1)
                    answer = json.loads(answer.decode("utf-8", "replace"))
                    if answer["id"] == self.number:
                        break
            except TimeoutError:
                raise DebugError("the game doesn't answer") from None
            except OSError:
                self.close()
                raise DebugError("the game was closed") from None
        answer = answer["answer"]
        if isinstance(answer, dict) and "problem" in answer:
            raise DebugError(answer["problem"])
        return answer

    # -- What the game is like
    def state(self):
        """Everything as one dict. Objects get their number under one name in "which"."""
        state = self.ask("state")
        python, counts = state.pop("python", None) or {}, {}
        for one in state.get("objects", ()):
            counts[one["name"]] = one["which"] = counts.get(one["name"], 0) + 1
            if str(one["id"]) in python.get("places", {}):
                one["place"] = python["places"][str(one["id"])]
        state["count"] = len(state.get("objects", ()))
        fired = []
        state.pop("fired", None)
        for name, file, line, times, took in python.get("fired", ()):
            fired.append({"function": name, "file": file, "line": line, "times": times, "took": took, "tick": state["tick"], "first": state["tick"]})
        passed, self.ticks = state["tick"] - self.ticks, state["tick"]
        for one in fired:
            one["always"] = one["times"] >= passed > 1        # It ran on every tick since the last look
        fired.sort(key=lambda one: one["first"])
        self.log = (self.log + fired)[-2000:]
        state["fired"] = fired
        return state

    def pause(self): self.ask("pause")
    def go(self): self.ask("go")
    def step(self, ticks=1): self.ask("step", int(ticks))
    def python(self, code): return self.ask("python", code)["value"]

    def look(self, spots=()):
        """The state, with what is at each spot: something like Player.x, or Python that the game works out."""
        state, watched = self.state(), []
        for spot in spots:
            try:
                try:
                    watched.append({"spot": spot, "value": self.get(spot, state)})
                except DebugError:
                    watched.append({"spot": spot, "value": self.python(spot), "python": True})
            except DebugError as problem:
                watched.append({"spot": spot, "problem": str(problem)})
        return {**state, "watched": watched}

    def watch_events(self, on=True):
        self.logging = bool(on)
        self.ask("log", int(self.logging))

    def set(self, spot, value):
        """set("Player.x", 100), set("Coin#2.visible", 0)"""
        name, which, field, index = self._spot(spot)
        value = {"true": 1, "false": 0}.get(str(value).lower(), value) if field == "visible" else value
        if field not in ("text", "strings"):
            try:
                float(value)
            except ValueError:
                raise DebugError("%s needs a number, not %r" % (spot, value)) from None
        if name is None:
            raise DebugError("the game has no %s" % field)
        return self.ask("set", "object", self._find(self.state(), name, which)["id"], field, index, value)

    def get(self, spot, state=None):
        name, which, field, index = self._spot(spot)
        state = state or self.state()
        of = state if name is None else self._find(state, name, which)
        if field not in of:
            raise DebugError("%s has no %s" % (name or "the game", field))
        found = of[field]
        if isinstance(found, list) and field != "place":
            return found[index] if index < len(found) else 0
        return found

    @staticmethod
    def _spot(spot):
        found = SPOT.match(spot.strip())
        if not found:
            raise DebugError("%r isn't something like Player.x" % spot)
        return found["name"], int(found["which"] or 1), found["field"], int(found["index"] or 0)

    @staticmethod
    def _find(state, name, which=1):
        same = [one for one in state.get("objects", ()) if one["name"].lower() == name.lower()]
        if not 1 <= which <= len(same):
            raise DebugError("there is no %s%s now" % (name, "#%d" % which if same else ""))
        return same[which - 1]


# --- What only this computer knows about a game -----------------------------

def about(game):
    """What its level is called. Kept outside the game."""
    return {"frames": [{"index": 0, "name": game.frame.name}]}


def start(game, **how):
    """Builds a game with the debugger in it, starts it and gives both."""
    if live.is_again():
        live.again(game, True)
    folder = build.make(game, system.NAME, debug=True)
    debugger = Debugger(about(game))
    program = live.start(game, folder, env={**os.environ, **debugger.environment}, **how)
    return program, debugger.connect(program)


# --- The terminal ------------------------------------------------------------

def _show(value):
    return "%g" % value if isinstance(value, float) else repr(value) if isinstance(value, str) else ", ".join(map(_show, value)) if isinstance(value, list) else str(value)


def name_of(one, state):
    many = sum(o["name"] == one["name"] for o in state["objects"]) > 1
    return one["name"] + ("#%d" % one["which"] if many else "")


def line_of(one, state):
    place = one.get("place") or [one["x"], one["y"]]
    words = ["%-24s" % name_of(one, state), "at " + _show(place)]
    for field in ("speed", "text", "values"):
        if field in one and one[field] not in ([], ""):
            words.append("%s %s" % (field, _show(one[field])))
    return "  ".join(words) + ("  hidden" if one.get("visible") is False else "")


def event_line(one):
    where = "%s:%s" % (one["file"], one["line"]) if one.get("file") else "?"
    what = "%s()" % one["function"]
    return "  tick %-7d %-28s %s%s" % (one["tick"], where, what, "  on every tick" if one.get("always") else "  %d times" % one["times"] if one["times"] > 1 else "")


def terminal(program, debugger):
    """Takes commands until the game or the input ends."""
    watched, over, steady = {}, threading.Event(), set()
    say = lambda *words: print(*words, flush=True)

    def follow():                                             # Tells about watched values and events as they change
        while not over.wait(0.2):
            if not watched and not debugger.logging:
                continue
            try:
                state = debugger.state()
            except DebugError:
                return
            for spot, old in list(watched.items()):
                try:
                    new = debugger.get(spot, state)
                except DebugError:
                    new = None
                if new != old and spot in watched:
                    watched[spot] = new
                    say("  tick %-7d %s = %s" % (state["tick"], spot, _show(new)))
            for one in state["fired"]:
                who = one["function"], one["line"]
                if debugger.logging and not (one["always"] and who in steady):
                    say(event_line(one))                      # What runs all the time is only told once
                steady.add(who) if one["always"] else steady.discard(who)

    def do(command, rest):
        if command == "objects":
            state = debugger.state()
            for one in state["objects"]:
                if rest.lower() in one["name"].lower():
                    say("  " + line_of(one, state))
        elif command == "info":
            state = debugger.state()
            say("  frame %d %s, %d objects, %d of %d FPS, tick %d, timer %.2f s%s" % (state["frame"]["index"] + 1, state["frame"]["name"], state["count"],
                state["fps"], state["target"], state["tick"], state["timer"] / 1000, ", paused" if state["paused"] else ""))
        elif command == "show":
            name, _, which = rest.partition("#")
            one = debugger._find(debugger.state(), name, int(which or 1))
            for field, value in one.items():
                if field not in ("id", "type", "which"):
                    say("  %-15s %s" % (field, _show(value)))
        elif command == "set":
            spot, _, value = rest.partition(" " if "=" not in rest else "=")
            value = value.strip()
            debugger.set(spot, value[1:-1] if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"" else value)
        elif command == "watch":
            if rest:
                watched[rest] = debugger.get(rest)
            for spot, value in watched.items():
                say("  %s = %s" % (spot, _show(value)))
        elif command == "unwatch":
            watched.pop(rest, None) if rest else watched.clear()
        elif command == "pause":
            debugger.pause()
        elif command == "step":
            debugger.step(rest or 1)
        elif command == "go":
            debugger.go()
        elif command == "events":
            debugger.watch_events(rest != "off")
        elif command == "py":
            say("  " + debugger.python(rest))
        elif command:
            say(HELP)

    threading.Thread(target=follow, daemon=True).start()
    if sys.stdin.isatty():
        say("The game runs with its debugger. Commands:\n" + HELP)
        import readline  # noqa: F401  (gives input() a history)
    try:
        while program.poll() is None:
            command, _, rest = input("> " if sys.stdin.isatty() else "").strip().partition(" ")
            if command in ("quit", "exit"):
                program.terminate()
                break
            try:
                do(command, rest.strip())
            except DebugError as problem:
                say("  " + str(problem))
            except ValueError as problem:
                say("  that didn't work: %s" % problem)
    except (EOFError, KeyboardInterrupt):
        program.terminate()
    finally:
        over.set()
        debugger.close()
    return program.wait()


def serve(program, debugger):
    """For the editor: takes requests as JSON lines and answers them the same way, among the game's own output."""
    threading.Thread(target=_requests, args=(program, debugger), daemon=True).start()
    try:
        return program.wait()
    finally:
        debugger.close()


def _requests(program, debugger):
    for request in sys.stdin:
        asked = json.loads(request)
        try:
            if asked["do"] not in ("look", "pause", "go", "step", "set", "watch_events"):
                raise DebugError("unknown")
            answer = {"answer": getattr(debugger, asked["do"])(*asked.get("with", ()))}
        except (DebugError, ValueError, TypeError) as problem:
            answer = {"problem": str(problem)}
        print("\n" + ANSWER + json.dumps({"id": asked["id"], **answer}), flush=True)
    if program.poll() is None:                                # The editor was closed
        program.terminate()


ANSWER = "\0debug "

"""lapix play GAME.py TEST.py: plays a game without a window, with keys, mouse and gamepad, and tells what happened.

TEST.py is ordinary Python that has these besides:

    wait(1)                            lets the game run for a second
    hold("right", 0.5)                 holds a key, or several: hold("w", "shift", 2). Without a time: until release()
    hold("right", until="get('Crate.x') > 23")   holds it until something is true, at most seconds=10
    type("Hello")                     types text
    press("space")   release()         one short press; lets go of everything
    click(320, 240)  mouse(10, 20)     in the game's own pixels. click(x, y, "right") for the other button
    hold("pad a")  press("pad start")  a button of a gamepad, see lapix.pad.down() for the names. "pad 2 a" is one of the second pad
    stick("left", 0, 1, 2)             pushes a stick to the right (0) and up (1), for 2 seconds. Without a time: until release()
    unplug()                           pulls the gamepad out. Using it plugs it in
    restart()                          ends the game and starts it again. What it saved is still there; the player's own saves are never touched
    drag(20, 20, 90, 60)               moves the mouse from one place to another with its left button down
    look(100, 0)                       moves the mouse by so much, to turn around in a 3D game
    get("Crate.x")                     anything of an object, such as x, y, z, place, yaw, visible or text ("Crate#2.x" is the second one), and of
                                       the game: count, tick and timer
    count("Coin")    objects()         how many there are; the names of everything
    ask("points")                      any Python inside the game's rules, such as ask("lapix.player.position")
    until("count('Coin') == 0", 10)    waits until it is true, or fails after so many seconds
    expect(get("Crate.x") > 10, "was pushed")    fails if it isn't true, and goes on
    set("Crate.x", 100)                changes something, to get to a place quickly
    set("Camera.place", (0, 14, 20))   the whole place at once. "Camera" is the player
    pause()  step(10)  go()            stands still, does exactly 10 ticks, runs by itself again. After pause() the game only goes on in
                                       wait(), hold(), press(), until() and step(), so that looking at it takes no time
    picture("start")                   saves a picture next to the test, in the folder pictures/

The first mistake of the game's Python stops the test. print() shows values. The exit code is 1 when something failed, the test stopped, or the game's Python made a mistake."""
import ast
import contextlib
import os
import secrets
import socket
import subprocess
import sys
import time
import traceback

from . import build, check, debug, system

TROUBLE = "Traceback (most recent call last):"
MOVE = """if %(name)r == "Camera" and lapix.player:
    lapix.player.position = %(place)r
else:
    lapix.objects[%(name)r][%(which)d].move_to(*%(place)r)"""
LIMIT = 300                                                   # Seconds a test may play


class Failed(Exception):
    pass


NUMBERS = {"left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "space": 0x20, "enter": 0x0D, "return": 0x0D, "escape": 0x1B, "tab": 0x09, "backspace": 0x08, "shift": 0x10, "ctrl": 0x11, "control": 0x11,
           "alt": 0x12, "delete": 0x2E, "insert": 0x2D, "left of 1": 0xC0, "home": 0x24, "end": 0x23, "page up": 0x21, "page down": 0x22, **{"f%d" % n: 0x6F + n for n in range(1, 13)}}
STICKS = {"left": 0, "right": 2, "left trigger": 4, "right trigger": 5}
TYPED = {"enter", "backspace", "delete", "tab", "escape", "left", "right", "up", "down", "home", "end", "page up", "page down"}


def _key(name):
    """Its number for the engine."""
    if name in NUMBERS or len(name) == 1:
        return NUMBERS.get(name) or ord(name.upper())
    raise ValueError("there is no key %r: use a letter, a digit or one of %s" % (name, ", ".join(NUMBERS)))


def _pad_button(key):
    """(1, 0) for "pad a", (2, 9) for "pad 2 start", or None for a key."""
    words = key.lower().split()
    if len(words) < 2 or words[0] != "pad":
        return None
    pad, button = (int(words[1]), " ".join(words[2:])) if words[1].isdigit() else (1, " ".join(words[1:]))
    if button not in check.pad_buttons():
        raise ValueError("a gamepad has no button %r: use one of %s" % (button, ", ".join(check.pad_buttons())))
    return pad, check.pad_buttons().index(button)


class Player:
    """The words that a test can use. The game has no window and doesn't wait for the clock: a second in the game takes as long as the computer needs for 60 ticks."""
    rate, end = 60, float("inf")

    def __init__(self, game, folder, pictures):
        import json
        import tempfile
        self.pictures, self.failed, self.taken, self.held = pictures, [], [], []
        self.standing, self.said_so_far, self.ticks, self.size, self.json, self.folder = True, "", 0, game.size, json, folder
        self.pushed = set()                                   # Sticks that aren't in the middle
        self.settings = tempfile.TemporaryDirectory(prefix="lapix-play", ignore_cleanup_errors=True)          # What a test chooses in a menu isn't the player's choice, and its saves aren't the player's
        self.debugger = self.screen = self                    # What _play() closes in the end
        self._start()

    def _start(self):
        import tempfile
        log = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, dir=self.settings.name)
        self.log = open(log.name, encoding="utf-8", errors="replace")
        if not system.WINDOWS:                                # There it goes with the folder of the settings
            os.unlink(log.name)
        key = secrets.token_hex(16)
        with socket.create_server(("127.0.0.1", 0)) as server:                            # The answers come on a line of their own, which works on every system
            self.program = subprocess.Popen([os.path.join(self.folder, system.engine_name(system.HERE)), ".", "--drive", "%d:%s" % (server.getsockname()[1], key)], cwd=self.folder, stdin=subprocess.PIPE, stdout=log, stderr=log, text=True,
                                            encoding="utf-8", env={**os.environ, "XDG_CONFIG_HOME": self.settings.name, "APPDATA": self.settings.name, "LAPIX_SAVES": os.path.join(self.settings.name, "saves")})
            self.answers = self._answers(server, key)
        log.close()
        try:
            self._answer()
            self.wait(0.3)
        except Failed as problem:
            self.close()
            raise Failed("the game didn't start: %s" % (self.said_so_far.strip() or problem)) from None
        except BaseException:
            self.close()
            raise

    def _answers(self, server, key):
        """What the game says to the orders. If it ends before it says anything, that is an empty answer."""
        import io
        server.settimeout(0.1)
        while self.program.poll() is None:
            try:
                line, _ = server.accept()
            except TimeoutError:
                continue
            line.settimeout(None)
            answers = line.makefile("r", encoding="utf-8")
            line.close()                                      # makefile() keeps it
            if secrets.compare_digest(answers.readline().strip(), key):
                return answers
        return io.StringIO()

    def restart(self):
        """Ends the game and starts it again, to see what it saved."""
        self._end()
        self._alive()                                         # What it said at last
        self.held, self.pushed, self.ticks = [], set(), 0
        self._start()

    def running(self): return self.program.poll() is None

    def close(self):
        self._end()
        self.settings.cleanup()

    def _end(self):
        if self.program.stdin and not self.program.stdin.closed:
            with contextlib.suppress(OSError):
                self.program.stdin.close()
        try:
            self.program.wait(5)
        except subprocess.TimeoutExpired:
            self.program.kill()

    def _answer(self):
        line = self.answers.readline()
        if not line:
            self.program.wait(5)
            self.said_so_far += self.log.read()
            raise Failed("the game has ended")
        told = self.json.loads(line)
        if "problem" in told:
            raise Failed(told["problem"])
        return told["answer"]

    def _order(self, what, **more):
        with contextlib.suppress(OSError):
            self.program.stdin.write(self.json.dumps({"do": what, **more}) + "\n")
            self.program.stdin.flush()
        return self._answer()

    def _alive(self):
        self.said_so_far += self.log.read()
        if TROUBLE in self.said_so_far:
            raise Failed("the game's Python made a mistake")
        if time.monotonic() > self.end:
            raise Failed("the test took longer than %d seconds" % LIMIT)

    def step(self, ticks=1):
        """Exactly so many ticks. The game stands still afterwards, as after pause()."""
        self.ticks += ticks
        while ticks > 0:                                      # In parts, so that a mistake or the time limit ends it
            if self._order("tick", times=min(ticks, 120)) == "over":
                self.ended = True
                raise Failed("the game has ended")
            ticks -= 120
            self._alive()

    def wait(self, seconds=1.0):
        """Lets the game run for so many seconds."""
        self.step(max(1, round(seconds * self.rate)))
    def pause(self):
        """The game stands still from now on, and only goes on while the test waits or holds keys: get(), ask() and picture() then take no time. go() ends it."""
        pass
    def go(self):
        """The game runs by itself again, after pause()."""
        pass

    def hold(self, *keys, until=None, seconds=10):
        """Holds keys for a time, as in hold("w", "shift", 2), or until something is true: hold("right", until="get('Crate.x') > 23"). With neither, until release()."""
        frame = sys._getframe(1)
        time_ = keys[-1] if keys and isinstance(keys[-1], (int, float)) else None
        keys = [key.lower() for key in (keys if time_ is None else keys[:-1])]
        for key in keys:
            _pad_button(key) or _key(key)                     # Tells which there are
        self._keys("keydown", keys)
        self.held += keys
        if time_ is None and until is None:
            return
        try:
            self.wait(time_) if until is None else self._until(until, frame, seconds if time_ is None else time_)
        finally:
            self._keys("keyup", keys)
            self.held = [key for key in self.held if key not in keys]

    def _keys(self, what, keys):
        for key in keys:
            if _pad_button(key):
                pad, button = _pad_button(key)
                self._order("pad", pad=pad, button=button, down=what == "keydown")
            elif what == "keydown":
                self._order("down", key=_key(key), typed="ctrl " + key if "ctrl" in keys and key in "acvx" else key if key in TYPED else "" if key in NUMBERS and key != "space" else "= " if key == "space" else "=" + key)
            else:
                self._order("up", key=_key(key))
        if what == "keyup" and keys:
            self.step(1)                                      # Nobody lets go of a key and presses the next at the same moment

    def press(self, key, seconds=0.12):
        """One short press."""
        self.hold(key, seconds)

    def stick(self, which, right, up=0, seconds=None, pad=1):
        """Pushes a stick of a gamepad, "left" or "right", from -1 to 1 to the right and up. "left trigger" and "right trigger" only take one number. Without seconds: until release(). Buttons are hold("pad a")."""
        if which not in STICKS:
            raise ValueError("a gamepad has no stick %r: use one of %s" % (which, ", ".join(STICKS)))
        self._order("stick", pad=pad, stick=STICKS[which], x=right, y=up)
        self.pushed.add((which, pad))
        if seconds is not None:
            try:
                self.wait(seconds)
            finally:
                self._order("stick", pad=pad, stick=STICKS[which], x=0, y=0)
                self.pushed.discard((which, pad))
                self.step(1)

    def release(self):
        """Lets go of every key."""
        for which, pad in list(self.pushed):
            self._order("stick", pad=pad, stick=STICKS[which], x=0, y=0)
        self.pushed.clear()
        self._keys("keyup", self.held)
        self.held = []

    def unplug(self, pad=1):
        """Pulls a gamepad out. Using it plugs it in."""
        self._order("unplug", pad=pad)
        self.pushed = {(which, one) for which, one in self.pushed if one != pad}
        self.held = [key for key in self.held if not (_pad_button(key) and _pad_button(key)[0] == pad)]
        self.step(1)

    def type(self, text):
        """Types text with real key presses, for a console or a name."""
        for letter in text:
            code = ord(letter.upper()) if letter.isascii() and letter.isalnum() else 0x20 if letter == " " else 0
            self._order("down", key=code, typed="=" + letter)
            self.step(2)
            self._order("up", key=code)
        self.wait(0.15)

    def mouse(self, x, y):
        """Moves the mouse, in the game's own pixels."""
        self._order("pointer", x=x, y=y)
        self.wait(0.05)

    def click(self, x, y, button="left"):
        """Clicks somewhere, in the game's own pixels. button: "left", "middle" or "right"."""
        self.mouse(x, y)
        key = {"left": 1, "right": 2, "middle": 4}[button]
        self._order("down", key=key, typed="")
        self.wait(0.1)
        self._order("up", key=key)
        self.wait(0.05)

    def drag(self, x, y, to_x, to_y):
        """Moves the mouse from one place to another with its left button down, in the game's own pixels."""
        self.mouse(x, y)
        self._order("down", key=1, typed="")
        self.step(1)                                          # Pressed where it begins
        self.mouse((x + to_x) / 2, (y + to_y) / 2)
        self.mouse(to_x, to_y)
        self._order("up", key=1)
        self.wait(0.05)

    def look(self, right, down=0):
        """Moves the mouse by so much, to turn around in a 3D game: look(100) turns it by 12 degrees if turning is 0.12."""
        steps = max(1, int(max(abs(right), abs(down)) // 40))
        for _ in range(steps):
            self._order("look", x=right / steps, y=down / steps)
            self.wait(0.04)

    def ask(self, code):
        """The value of any Python inside the rules, such as ask("points")."""
        told = self.json.loads(self._order("ask", code=code) or "{}")
        if "problem" in told:
            raise debug.DebugError(told["problem"])
        try:
            return ast.literal_eval(told.get("value", ""))
        except (ValueError, SyntaxError):
            return told.get("value") or None

    def objects(self):
        """The names of everything that is there."""
        return self.ask("[name for name in lapix.objects for _ in lapix.objects[name]]")

    def get(self, spot):
        """A value of an object, such as get("Crate.x") or get("Coin#2.place"), or of the game, such as get("tick")."""
        name, which, field, _ = debug.Debugger._spot(spot)
        if name is None:
            known = {"count": lambda: len(self.objects()), "tick": lambda: self.ticks, "timer": lambda: self.ticks / self.rate, "frame": lambda: 1}
            if field not in known:
                raise Failed("the game has no %s" % spot)
            return known[field]()
        what = "position" if field == "place" else field
        return self.ask("lapix.objects[%r][%d].%s" % (name, which - 1, what))

    def set(self, spot, value):
        """Changes a value, to get to a place quickly: set("Guard.place", (0, 5, 40)). "Camera.place" moves the player."""
        name, which, field, _ = debug.Debugger._spot(spot)
        if name is None:
            raise Failed("the game has no %s" % spot)
        if field == "place":
            if not (isinstance(value, (list, tuple)) and len(value) == 3):
                raise Failed("%s needs 3 numbers, as in set(%r, (0, 5, 40))" % (spot, spot))
            return self.ask(MOVE % {"name": name, "which": which - 1, "place": tuple(map(float, value))})
        self.ask("setattr(lapix.objects[%r][%d], %r, %r)" % (name, which - 1, field, value))

    def picture(self, name="picture"):
        """Saves a picture in the folder pictures/ next to the test."""
        os.makedirs(self.pictures, exist_ok=True)
        path = os.path.join(self.pictures, name if name.endswith(".png") else name + ".png")
        self._order("picture", path=path)
        self.taken.append(path)
        print("picture %s" % path, flush=True)
        return path


    def count(self, name):
        """How many objects of a name there are."""
        return sum(one.lower() == name.lower() for one in self.objects())

    def expect(self, true, what="what the test expects"):
        """Says whether something is as it should be. If not, the test fails, but goes on."""
        frame = sys._getframe(1)
        self._alive()
        if not true:
            self.failed.append("line %d: %s" % (frame.f_lineno, what))
        print("%s  %s" % ("ok    " if true else "FAILED", what), flush=True)
        return bool(true)

    def until(self, code, seconds=10, what=""):
        """Waits until something is true, as in until("count('Coin') == 0", 5). It can use the test's own functions. Stops the test if it takes longer."""
        self._until(code, sys._getframe(1), seconds, what)

    def _until(self, code, frame, seconds, what=""):
        here, waited, began = {**frame.f_globals, **frame.f_locals}, 0, time.monotonic()
        while not (code() if callable(code) else eval(code, here)):
            waited += 1
            if (waited / self.rate if self.standing else time.monotonic() - began) > seconds:
                raise Failed("%s never came true in %g seconds" % (what or getattr(code, "__name__", code), seconds))
            self.step(1) if self.standing else self.wait(0.01)

    def said(self):
        """What the game printed."""
        self.said_so_far += self.log.read()
        return self.said_so_far


def _shorter(lines):
    """The lines, where what repeats is only told once."""
    parts = []
    for line in lines:                                        # A mistake with its lines is one part
        parts.append([line]) if line[:1] != " " and not (parts and parts[-1][0].startswith(TROUBLE) and len(parts[-1]) > 1 and parts[-1][-1][:1] == " ") else parts[-1].append(line)
    told, times = [], []
    for part in parts:
        if part in told[-3:]:
            times[len(told) - 1 - told[::-1].index(part)] += 1
        else:
            told.append(part)
            times.append(1)
    return [line + ("   (%d times)" % many if many > 1 and n == len(part) - 1 else "") for part, many in zip(told, times) for n, line in enumerate(part)]


WORDS = ("wait", "hold", "release", "press", "stick", "unplug", "restart", "type", "mouse", "click", "drag", "look", "get", "set", "objects", "count", "ask", "pause", "go", "step", "expect", "until", "picture")


def play(path, test, load):
    """Plays the game as the test says and gives the exit code."""
    if test == "-":
        code, name, place = sys.stdin.read(), "<test>", os.getcwd()
    else:
        with open(test, encoding="utf-8") as file:
            code, name = file.read(), os.path.abspath(test)
        place = os.path.dirname(name)
    try:
        compiled = compile(code, name, "exec")
    except SyntaxError as problem:
        raise ValueError("%s:%d: %s" % (test, problem.lineno or 1, problem.msg)) from None
    mistakes = check.check(path, load)
    print("\n".join(map(str, mistakes)), end="\n" * bool(mistakes))
    if any(one["bad"] for one in mistakes):
        return 1
    game = load(path)
    return _play(game, compiled, name, place)


def _play(game, compiled, name, place):
    folder = build.make(game, system.NAME)
    try:
        player = Player(game, folder, os.path.join(place, "pictures"))
    except Failed as problem:
        raise build.BuildError(problem) from None
    stopped = ""
    here = os.getcwd()
    sys.stdout.reconfigure(line_buffering=True)               # What the test prints is seen even if somebody stops it
    try:
        os.chdir(place)                                       # The files of a test are next to it
        player.end = time.monotonic() + LIMIT
        exec(compiled, {"__name__": "__main__", "__file__": name, **{word: getattr(player, word) for word in WORDS}})
    except (Exception, SystemExit) as problem:
        if not (isinstance(problem, SystemExit) and not problem.code):
            lines = [one.lineno for one in traceback.extract_tb(problem.__traceback__) if one.filename == name]
            stopped = "%s%s" % ("line %d: " % lines[-1] if lines else "", problem if isinstance(problem, (Failed, debug.DebugError)) else "%s: %s" % (type(problem).__name__, problem))
    finally:
        time.sleep(0.2)
        os.chdir(here)
        ended = not player.screen.running() and player.screen.program.returncode
        player.debugger.close()
        player.screen.close()
    said = [line for line in player.said().splitlines() if line.strip()]
    wrong = TROUBLE in "\n".join(said)
    said = _shorter(said)
    if said:
        print("The game said:\n  " + "\n  ".join(said[:60]) + ("\n  ... and %d lines more" % (len(said) - 60) if len(said) > 60 else ""))
    if stopped:
        print("STOPPED at " + stopped)
    if ended:
        print("The game crashed (%d)" % ended)
    bad = bool(player.failed or stopped or wrong or ended)
    print("FAILED" if bad else "Everything went well")
    return int(bad)

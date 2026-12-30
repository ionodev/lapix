"""Event lists: python3 tests/events_test.py. With `play` it also plays games that are made of them alone, without a window."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lapix import events, frame3d, play, project, starter  # noqa: E402
from lapix.__main__ import game_in  # noqa: E402

LAPIX = os.path.join(ROOT, "bin", "lapix")


def rules(*rows, values=None, texts=None, things=("Crate", "Big Light", "Star"), **more):
    return events.Rules(events.complete({"values": values or {}, "texts": texts or {}, "events": list(rows), **more}), list(things), {"wood"}, ["start", "cellar"], {"bell"}, {"space", "enter"}, ["a", "b"])


def python(*rows, **more):
    script, _, mistakes = rules(*rows, **more).write()
    if mistakes:
        raise events.EventError(mistakes[0][1], mistakes[0][0])
    compile(script, "events", "exec")
    return script


class Writing(unittest.TestCase):
    def test_every_kind(self):
        """Each condition and action by itself, with what it starts with, becomes Python."""
        usual = {"thing": "Crate", "someone": "Star", "value": "points", "textbox": "Hint", "level": "cellar", "sound": "sounds/bell.ogg", "material": "wood", "group": "Later", "loop": "Later", "animation": "walk", "counter": "Count", "best": "Best", "check": "Tick", "radio": "Pick", "combo": "Box", "array": "Map", "thing name": "Crate", "words": "Hello", "button": "Go", "field": "Name", "list": "Rows", "control": "Go", "menu": "Pause", "row": "Quit"}
        more = dict(values={"points": 0}, texts={"Hint": [0, 0, 100, 20]}, controls={"Go": {"kind": "button"}, "Name": {"kind": "field"}, "Rows": {"kind": "list"}, "Count": {"kind": "counter"}, "Best": {"kind": "best"}, "Tick": {"kind": "check"}, "Pick": {"kind": "radio"}, "Box": {"kind": "combo"}}, arrays={"Map": {"size": [10, 1, 1]}}, menus={"Pause": {"rows": ["Quit"]}})
        group = {"group": "Later", "called": True, "events": [{"if": [], "do": []}]}
        for kind, (_, words, fields) in events.CONDITIONS.items():
            given = {name: usual.get(field, value) if field in usual and field != "someone" else value for name, (field, value) in fields.items()}
            for turned in {}, {"not": True}, {"to": "Star"} if "to" in fields else {}:
                python({"if": [{"is": kind, **given, **turned}], "do": [{"do": "destroy", "thing": "Crate"}]}, group, **more)
            for name in fields:
                self.assertIn("{%s}" % name, words)
        for kind, (_, words, fields) in events.ACTIONS.items():
            given = {name: usual.get(field, value) if field in usual and not value else value for name, (field, value) in fields.items()}
            python({"if": [], "do": [{"do": kind, **given}]}, group, **more)
            for name in fields:
                self.assertIn("{%s}" % name, words)

    def test_picking(self):
        made = python({"if": [{"is": "near", "thing": "Star", "far": "5", "to": "Crate"}], "do": [{"do": "destroy", "thing": "Star"}, {"do": "hide", "thing": "Crate"}, {"do": "show", "thing": "Big Light"}]})
        self.assertIn("for crate in crates:\n        crate.visible = False", made)
        self.assertIn("for big_light in lapix.objects['Big Light']:", made, "of these none were picked, so all are meant")
        self.assertLess(made.index("crate.visible"), made.index("star.destroy()"), "what goes away goes last")

    def test_children(self):
        made = python({"if": [{"is": "pressed", "key": "e"}, {"is": "near", "thing": "Crate", "far": "9", "to": "Player"}], "do": [], "children": [
            {"if": [{"is": "own", "thing": "Crate", "value": "health", "how": "≤", "number": "0"}], "do": [{"do": "destroy", "thing": "Crate"}, {"do": "add", "value": "n", "number": "1"}]}]}, values={"n": 0})
        self.assertIn("def child_1_1(crates=crates):\n        global n\n        crates = [crate for crate in crates if", made)

    def test_expressions(self):
        """Every function by itself."""
        names = {"one": "Crate", "counter": "Count", "best": "Best", "array": "Map", "textbox": "Hint", "list": "Rows", "check": "Tick", "radio": "Pick", "combo": "Box", "sound": "bell"}
        from lapix import events_more
        for name, (many, _) in events_more.FUNCTIONS.items():
            kind = events_more.NAMED.get(name)
            given = ([names[kind]] if kind else []) + ["1"] * ((many or 2) - bool(kind) if many != 0 else 0)
            python({"do": [{"do": "set", "value": "n", "number": "%s(%s)" % (name, ", ".join(given))}]}, values={"n": 0}, texts={"Hint": [0, 0, 100, 20]}, arrays={"Map": {"size": [10]}},
                   controls={"Rows": {"kind": "list"}, "Count": {"kind": "counter"}, "Best": {"kind": "best"}, "Tick": {"kind": "check"}, "Pick": {"kind": "radio"}, "Box": {"kind": "combo"}})

    def test_or(self):
        near = lambda thing, far: {"is": "near", "thing": thing, "far": far, "to": "Player"}
        both = lambda kind: python({"if": [near("Star", "5"), {"is": kind}, near("Crate", "9"), {"is": "once"}], "do": [{"do": "destroy", "thing": "Star"}, {"do": "destroy", "thing": "Crate"}]})
        self.assertIn("stars = merged(true_parts, 'Star')\n", both("or"))
        self.assertIn("stars = merged(true_parts, 'Star') if any('Star' in part for part in true_parts) else lapix.objects['Star']", both("or logical"))
        with self.assertRaises(events.EventError):
            python({"if": [near("Star", "5"), {"is": "or"}], "do": []})

    def test_loops(self):
        made = python({"if": [{"is": "on loop", "loop": "rain"}], "do": [{"do": "create", "thing": "Star", "x": "loop"}]}, {"if": [{"is": "always"}], "do": [{"do": "run", "group": "rain", "number": "3"}]})
        self.assertIn("def do_rain(loop):\n    event_1(loop)", made)
        self.assertNotIn("@lapix.every_frame\ndef event_1", made)

    def test_kinds(self):
        made = python({"if": [{"is": "near", "thing": "Enemy", "far": "5", "to": "Player"}], "do": [{"do": "hide", "thing": "Enemy"}]}, kinds={"Enemy": ["Crate", "Star"]})
        self.assertIn("enemys = [enemy for enemy in lapix.all_of('Crate', 'Star') if enemy.distance_to(lapix.player) < 5]", made)
        with self.assertRaises(events.EventError):
            python({"do": [{"do": "create", "thing": "Enemy"}]}, kinds={"Enemy": ["Crate", "Star"]})
        with self.assertRaises(events.EventError):
            python(kinds={"Enemy": ["Bat"]})

    def test_groups(self):
        made = python({"group": "Rain", "called": True, "takes": ["many"], "events": [{"do": [{"do": "set", "value": "n", "number": "many * loop"}]}]}, {"do": [{"do": "run", "group": "Rain", "with": {"many": "n + 1"}}]}, values={"n": 0})
        self.assertIn("do_rain(loop, n + 1)", made)
        self.assertIn("def event_2(loop, many):\n    global n\n    n = many * loop", made)
        made = python({"group": "Its brain", "of": "Star", "events": [{"if": [{"is": "every", "seconds": "1"}, {"is": "own", "thing": "Star"}], "do": [{"do": "destroy", "thing": "Star"}]}]})
        self.assertIn("    for star in lapix.objects['Star']:\n        if star.exists:\n            event_2(star)", made)
        self.assertIn("lapix.every(1, 'event 2.1 %d' % star.id)", made)
        for wrong in ({"do": [{"do": "run", "group": "Rain"}]}, {"group": "Rain", "called": True, "takes": ["many"], "events": []}), ({"group": "A", "called": True, "of": "Star", "events": []},):
            with self.assertRaises(events.EventError):
                python(*wrong)

    def test_calculations(self):
        one = lambda words, **more: python({"if": [], "do": [{"do": "set", "value": "n", "number": words}]}, values={"n": 0}, **more)
        self.assertIn("n = lapix.objects['Crate'].x * 2 + 1", one("Crate.x * 2 + 1"))
        self.assertIn("lapix.objects['Big Light'].y", one("Big_Light.y"))
        self.assertIn("lapix.player.position[1]", one("Player.y"))
        self.assertIn("random.randint(1, 6)", one("random(1, 6)"))
        self.assertIn("len(lapix.objects['Star'])", one("count(Star)"))
        self.assertIn("math.dist(", one("distance(Star, Player)"))
        self.assertIn("getattr(lapix.objects['Star'], 'health', 0)", one("Star.health"))
        for words, said in (("Crate", "Crate.x"), ("wrong + 1", "no value 'wrong'"), ("2 +", "isn't a calculation"), ("open('x')", "no open()"), ("n.__class__", "no thing 'n'"), ("[1]", "can't be"), ("lambda: 1", "can't be"), ("", "empty")):
            with self.assertRaises(events.EventError, msg=words) as problem:
                one(words)
            self.assertIn(said, str(problem.exception))

    def test_texts(self):
        one = lambda words: python({"if": [], "do": [{"do": "write", "text": "Hint", "words": words}]}, values={"n": 0}, texts={"Hint": [0, 0, 100, 20]})
        self.assertIn(".write('{gold}Gold{}')", one("{gold}Gold{}"))
        self.assertIn(".write('100%% of %s' % lapix.as_text(n + 1))", one("100% of {n + 1}"))
        self.assertIn(".write('%s and %s' % (lapix.as_text(n), lapix.as_text(n)))", one("{n} and {n}"))

    def test_mistakes(self):
        for row, said in (({"if": [{"is": "near", "thing": "Ligth"}]}, "event 2: there is no thing 'Ligth'"), ({"if": [{"is": "flies"}]}, "no condition 'flies'"), ({"do": [{"do": "add", "value": "gold"}]}, "no value 'gold'"),
                          ({"do": [{"do": "destroy"}]}, "choose a thing"), ({"if": [{"is": "pressed", "key": "spcae"}]}, "no key"), ({"do": [{"do": "python", "code": "x ="}]}, "doesn't understand"),
                          ({"do": [{"do": "run", "group": "G"}]}, "runs by itself")):
            with self.assertRaises(events.EventError) as problem:
                python({"note": "first"}, row, {"group": "G", "events": []})
            self.assertIn(said, str(problem.exception))
        for values in {"for": 1}, {"two words": 1}, {"lapix": 1}:
            self.assertRaises(events.EventError, rules, values=values)

    def test_file(self):
        data = {"values": {"n": 1}, "texts": {}, "events": [{"group": "A", "events": [{"if": [{"is": "always"}], "do": []}, {"group": "B", "events": []}]}, {"note": "ü"}]}
        self.assertEqual(events.complete(json.loads(events.text(data))), events.complete(data))
        self.assertNotIn("menus", events.text(data))
        self.assertEqual([number for number, _, _ in events.numbered(data["events"])], [1, 2, 3, 4])


class Game(unittest.TestCase):
    def make(self, data, level=starter.LEVEL, script=None, **files):
        place = tempfile.mkdtemp(prefix="lapix-events")
        starter.make(place, events=True)
        for name, text in {"rules.events": events.text(data), "levels/start.frame3d": frame3d.text(level), **files, **({"game.py": script} if script else {})}.items():
            with open(os.path.join(place, name), "w") as file:
                file.write(text)
        return os.path.join(place, "game.py")

    def test_starter(self):
        place = os.path.join(tempfile.mkdtemp(), "g")
        subprocess.run([LAPIX, "new", "--events", place], check=True, capture_output=True)
        self.assertEqual(sorted(os.listdir(place)), ["AGENTS.md", "game.lapix", "game.py", "levels", "rules.events"])
        done = subprocess.run([LAPIX, "check", place + "/game.py"], capture_output=True, text=True)
        self.assertEqual(done.stdout, "No mistakes found\n")

    def test_mistakes_name_the_event(self):
        path = self.make({"events": [{"if": [], "do": []}, {"if": [], "do": [{"do": "destroy", "thing": "Lihgt"}]}]})
        done = subprocess.run([LAPIX, "check", path], capture_output=True, text=True)
        self.assertIn("rules.events, event 2: there is no thing 'Lihgt'", done.stdout)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_starter(self):
        path = self.make(starter.EVENTS)
        self.assertEqual(self.play(path, """
hold("w", 0.4); expect(ask("lapix.player.position")[2] > -45, "walks"); yaw = get("Light.yaw"); wait(0.5); expect(abs(get("Light.yaw") - yaw - 60) < 5, "it turns by 120 degrees a second")
set("Camera.place", (50, 13, 58)); until("count('Light') == 2", 3); expect(ask("found") == 1, "counted"); expect("1 of 3" in ask("lapix.text('Hint').said"), "written")
set("Camera.place", (-70, 13, 20)); wait(0.2); set("Camera.place", (10, 13, 120)); wait(0.2); expect(count("Light") == 0 and "All found" in ask("lapix.text('Hint').said"), "all")
"""), 0)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_much(self):
        level = json.loads(json.dumps(starter.LEVEL))
        level["objects"]["Star"] = {"kind": "sphere", "radius": 2, "material": "shine"}                     # Stands nowhere: only created
        data = {"values": {"score": 0, "loops": 0, "started": 0, "Crate.health": 3}, "texts": {"Hint": [12, 12, 190, 24]}, "events": [
            {"if": [{"is": "start"}], "do": [{"do": "add", "value": "started", "number": "1"}]},
            {"if": [{"is": "pressed", "key": "e"}], "do": [{"do": "run", "group": "Rain", "number": "3"}]},
            {"group": "Rain", "called": True, "events": [
                {"if": [], "do": [{"do": "create", "thing": "Star", "x": "loop * 10", "y": "50", "z": "loop"}, {"do": "set own", "thing": "Star", "value": "number", "number": "loop"}, {"do": "add", "value": "loops", "number": "loop"}]},
                {"if": [{"is": "own", "thing": "Star", "value": "number", "how": "=", "number": "2"}], "do": [{"do": "set part", "thing": "Star", "part": "yaw", "number": "Star.x"}]}]},
            {"if": [{"is": "always"}], "do": [{"do": "move", "thing": "Star", "way": "down", "speed": "30"}]},
            {"if": [{"is": "place", "thing": "Star", "part": "y", "how": "<", "number": "10"}], "do": [{"do": "destroy", "thing": "Star"}, {"do": "add", "value": "score", "number": "picked(Star)"}]},
            {"group": "Fight", "starts off": True, "events": [
                {"if": [{"is": "every", "seconds": "0.5"}, {"is": "random one", "thing": "Crate"}], "do": [{"do": "add own", "thing": "Crate", "value": "health", "number": "-1"}, {"do": "add", "value": "score", "number": "10"}]}]},
            {"if": [{"is": "pressed", "key": "f"}], "do": [{"do": "group on", "group": "Fight"}, {"do": "wait", "seconds": "1.1"}, {"do": "group off", "group": "Fight"}, {"do": "wait", "seconds": "0.5"}, {"do": "write", "text": "Hint", "words": "Over: {score}"}]},
            {"if": [{"is": "pressed", "key": "g"}], "do": [{"do": "level", "level": "levels/cellar.frame3d"}]},
            {"if": [{"is": "enters", "level": "levels/cellar.frame3d"}], "do": [{"do": "add", "value": "score", "number": "100"}]},
            {"if": [{"is": "near", "thing": "Crate", "far": "12", "to": "Player"}, {"is": "once"}], "do": [{"do": "add", "value": "score", "number": "1000"}, {"do": "size", "thing": "Crate", "number": "2"}]}]}
        cellar = frame3d.new()
        script = starter.script("T", events=True).replace("world.add_events", 'world.add_python("More", "import lapix\\n\\ndef double(n):\\n    return n * 2\\n")\nworld.add_events')
        path = self.make(data, level, script, **{"levels/cellar.frame3d": frame3d.text(cellar)})
        self.assertEqual(self.play(path, """
wait(0.2); expect(ask("started") == 1 and ask("double(4)") == 8, "started once, and Python stands beside the events")
expect(count("Star") == 0, "none is there before it is created")
press("e"); wait(0.1); expect(count("Star") == 3 and ask("loops") == 6, "a group is done three times: %s, %s" % (count("Star"), ask("loops")))
expect(ask("[round(s.yaw) for s in lapix.objects['Star']]") == [0, 20, 0], "only the second was picked"); y = get("Star.y"); wait(0.5); expect(abs(y - get("Star.y") - 15) < 1.5, "they fall")
wait(1.2); expect(count("Star") == 0 and ask("score") == 3, "gone below, each counted: %s" % ask("score"))
press("f"); wait(1.9); expect(ask("score") == 23, "twice a hit: %s" % ask("score")); expect(sum(ask("[getattr(c, 'health', 3) for c in lapix.objects['Crate']]")) == 7, "each on one crate")
expect(ask("lapix.text('Hint').said") == "Over: 23", "and later the end"); wait(1); expect(ask("score") == 23, "the group is off again")
set("Camera.place", (24, 14, 22)); wait(0.5); expect(ask("score") == 1023, "only once while it is true: %s" % ask("score")); sizes = sorted(ask("[round(c.scale[0], 2) for c in lapix.objects['Crate']]")); expect(sizes[0] == 0.9 and sizes[-1] == 1.8, "only the near one is large")
press("g"); wait(0.2); expect(ask("lapix.level") == "cellar" and ask("score") == 1123, "another level, which no line of code opened: %s" % ask("score"))
"""), 0)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_or_flags_restart(self):
        level = json.loads(json.dumps(starter.LEVEL))
        near = lambda thing, far: {"is": "near", "thing": thing, "far": far, "to": "Player"}
        data = {"values": {"score": 0, "begun": 0, "name": "", "right": 0}, "events": [
            {"if": [{"is": "frame starts"}], "do": [{"do": "add", "value": "begun", "number": "1"}]},
            {"if": [{"is": "pressed", "key": "o"}, near("Crate", "12"), {"is": "or"}, {"is": "pressed", "key": "o"}, near("Light", "12")], "do": [{"do": "destroy", "thing": "Crate"}, {"do": "destroy", "thing": "Light"}]},
            {"if": [{"is": "pressed", "key": "p"}, near("Crate", "12"), {"is": "or logical"}, {"is": "pressed", "key": "p"}, near("Light", "1")], "do": [{"do": "destroy", "thing": "Light"}]},
            {"if": [{"is": "pressed", "key": "f"}, near("Crate", "30")], "do": [{"do": "toggle", "thing": "Crate", "value": "awake"}, {"do": "set own string", "thing": "Crate", "value": "title", "words": "box {1 + 1}"}]},
            {"if": [{"is": "pressed", "key": "g"}, {"is": "flag", "thing": "Crate", "value": "awake"}, {"is": "own string", "thing": "Crate", "value": "title", "words": "box 2"}], "do": [{"do": "add", "value": "score", "number": "picked(Crate)"}]},
            {"if": [{"is": "pressed", "key": "h"}], "do": [{"do": "set string", "value": "name", "words": "{upper(left('abc', 2))}!"}]},
            {"if": [{"is": "string", "value": "name", "words": "AB!"}, {"is": "one time"}], "do": [{"do": "add", "value": "right", "number": "1"}]},
            {"if": [{"is": "pressed", "key": "j"}], "do": [{"do": "run", "group": "count", "number": "4"}]},
            {"if": [{"is": "on loop", "loop": "count"}], "do": [{"do": "add", "value": "score", "number": "loop * 100"}]},
            {"if": [{"is": "pressed", "key": "c"}], "do": [{"do": "create", "thing": "Crate"}, {"do": "hide", "thing": "Lamp"}]},
            {"if": [{"is": "pressed", "key": "r"}], "do": [{"do": "restart"}]}]}
        self.assertEqual(self.play(self.make(data, level, starter.script("T", events=True)), """
wait(0.2); expect(ask("begun") == 1 and count("Crate") == 3 and count("Light") == 3, "at the start")
set("Camera.place", (24, 14, 22)); wait(0.2); press("f"); wait(0.1); press("g"); wait(0.1); expect(ask("score") == 3, "flags and strings of each: %s" % ask("score"))
press("h"); wait(0.1); expect(ask("name") == "AB!" and ask("right") == 1, "strings"); press("j"); wait(0.1); expect(ask("score") == 1003, "on loop: %s" % ask("score"))
press("o"); wait(0.1); left = count("Crate"); expect(left < 3 and count("Light") == 3, "filtered: only what the true part picked: %s crates, %s lights" % (left, count("Light")))
press("c"); wait(0.1); expect(count("Crate") == left + 1, "one more"); hold("s", 0.4); away = ask("lapix.player.position")
press("r"); wait(0.2); expect(count("Crate") == 3 and count("Light") == 3 and ask("begun") == 2 and ask("score") == 1003, "the frame from its beginning, and the values stay: %s" % ask("[begun, score]"))
expect(ask("[round(v) for v in lapix.player.position]") == [0, 14, -50] and ask("lapix.objects['Lamp'][0].visible"), "the player and the lamp too: %s" % ask("[round(v) for v in lapix.player.position]"))
hold("w", 0.3); expect(ask("lapix.player.position[2]") > -49, "and it walks"); set("Camera.place", (24, 14, 22)); wait(0.2); press("p"); wait(0.1); expect(count("Light") == 0 and count("Crate") == 3, "logical: all lights: %s" % count("Light"))
press("r"); wait(0.2); expect(count("Light") == 3 and ask("begun") == 3, "again")
"""), 0)

    def full(self):
        """A game that has one of everything, for trying all entries."""
        level = json.loads(json.dumps(starter.LEVEL))
        level["objects"]["Crate"].update(movements=[{"kind": "ball", "speed": 20}, {"kind": "path", "nodes": [{"at": [0, 0, 20], "name": "Hello"}]}], animations={"walk": [0, 20, 25, True]}, values={"health": 5, "speed": 1, "number": 2})
        level["objects"]["Star"] = {"kind": "sphere", "radius": 2, "material": "shine"}
        level["objects"]["Dust"] = {"kind": "particles", "material": "shine"}
        level["things"].append({"object": "Star", "at": [0, 60, 0]})
        controls = {"Go": {"kind": "button"}, "Name": {"kind": "field"}, "Rows": {"kind": "list", "rows": ["One", "Two"]}, "Count": {"kind": "counter", "at": [10, 40, 60, 24]}, "Best": {"kind": "best", "at": [10, 70, 200, 100]}, "Tick": {"kind": "check"},
                    "Pick": {"kind": "radio", "rows": ["One", "Two"], "at": [110, 60, 100, 40]}, "Box": {"kind": "combo", "rows": ["One", "Two"]}}
        for how in controls.values():
            how.setdefault("at", [110, 60, 100, 40])
            how["shown"] = False
        return level, {"values": {"points": 0, "n": 0}, "texts": {"Hint": [12, 12, 190, 24]}, "controls": controls, "menus": {"Pause": {"at": [80, 60, 160, 66], "title": "Pause", "rows": ["Quit"]}}, "arrays": {"Map": {"size": [10, 10, 10]}},
                       "paragraphs": {"Hint": ["First", "Second"]}, "events": []}

    USUAL = {"thing": "Crate", "someone": "Star", "value": "points", "textbox": "Hint", "level": "start", "sound": "sounds/bell.wav", "material": "wood", "group": "Later", "loop": "Later", "animation": "walk", "counter": "Count", "best": "Best", "check": "Tick",
             "radio": "Pick", "combo": "Box", "array": "Map", "thing name": "Star", "button": "Go", "field": "Name", "list": "Rows", "control": "Go", "menu": "Pause", "row": "Quit"}
    # What ends or stops the game, or needs something that a test hasn't
    LEFT = {"quit", "restart game", "pause", "pause any", "program", "level", "frame number", "next frame", "previous frame", "password", "restart", "join", "shader", "light", "reach", "burst", "emit", "words of", "record demo", "play demo", "screenshot", "push", "throw", "body speed", "body spin", "gravity"}

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_every_entry(self):
        """Each condition and each action once in a running game: none may stop with a mistake."""
        level, data = self.full()
        given = lambda known, kind: {name: self.USUAL.get(field, usual) if field in self.USUAL and (not usual or field == "someone") else usual or "Hello" for name, (field, usual) in known[kind][2].items()}
        conditions = [kind for kind in events.CONDITIONS if kind not in ("python",)]
        actions = [kind for kind in events.ACTIONS if kind not in self.LEFT]
        data["events"] = [{"group": "Later", "called": True, "events": [{"if": [], "do": []}]},
                          *({"if": [{"is": "value", "value": "n", "how": "=", "number": str(number)}, {"is": kind, **given(events.CONDITIONS, kind)}], "do": [{"do": "add", "value": "points", "number": "1"}]} for number, kind in enumerate(conditions, 1)),
                          *({"if": [{"is": "value", "value": "n", "how": "=", "number": str(number)}], "do": [{"do": kind, **given(events.ACTIONS, kind)}]} for number, kind in enumerate(actions, 1001))]
        next(one for one in data["events"] if one.get("do", [{}])[0].get("do") == "create named")["do"][0]["words"] = "Star"
        path = self.make(data, level)
        os.makedirs(os.path.join(os.path.dirname(path), "sounds"))
        import wave
        with wave.open(os.path.join(os.path.dirname(path), "sounds", "bell.wav"), "wb") as file:
            file.setparams((1, 2, 8000, 0, "NONE", ""))
            file.writeframes(bytes(16000))
        self.assertEqual(self.play(path, """
import json
conditions, actions = json.loads(%r)
wait(0.3); wrong = []
for start, all_ in (1, conditions), (1001, actions):
    for number, kind in enumerate(all_, start):
        try:
            ask("globals().update(n=%%d)" %% number); wait(0.05)
        except Exception as problem:
            wrong.append((kind, str(problem)[-300:]))
    ask("globals().update(n=0)")
for one in wrong: print("WRONG", one)
expect(not wrong, "%%d entries ran" %% (len(conditions) + len(actions)))
""" % json.dumps([conditions, actions])), 0)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_frames(self):
        """An application of three frames: each has its own events, all share the values, and transitions lie between them."""
        count = lambda name: {"if": [{"is": "always"}], "do": [{"do": "add", "value": name, "number": "1"}]}
        first = {"values": {"here": 0, "both": 0}, "texts": {}, "events": [count("here"), {"group": "Same", "events": [count("both")]}, {"if": [{"is": "pressed", "key": "n"}], "do": [{"do": "next frame"}]}]}
        second = {"values": {"there": 0}, "texts": {}, "events": [count("there"), {"group": "Same", "starts off": True, "events": [count("both")]}, {"if": [{"is": "pressed", "key": "b"}], "do": [{"do": "previous frame"}]}, {"if": [{"is": "pressed", "key": "m"}], "do": [{"do": "next frame"}]}]}
        always = {"values": {"every": 0}, "texts": {}, "events": [count("every")]}
        plain = frame3d.text(frame3d.new())
        whole = {"name": "T", "events": ["always.events"], "frames": [{"file": "levels/start.frame3d", "events": ["rules.events"]}, {"file": "levels/cellar.frame3d", "events": ["cellar.events"], "fade in": 0.3, "fade out": 0.5}, {"file": "levels/end.frame3d"}]}
        script = "from lapix import *\ngame = open_game('game.lapix')\nif __name__ == '__main__':\n    game.run()\n"
        path = self.make(first, starter.LEVEL, script, **{"game.lapix": project.text(whole), "cellar.events": events.text(events.complete(second)), "always.events": events.text(events.complete(always)), "levels/cellar.frame3d": plain, "levels/end.frame3d": plain})
        self.assertEqual(self.play(path, """
wait(0.3); expect(ask("here") > 10 and ask("there") == 0 and ask("both") == ask("here") and ask("lapix.level") == "start", "only the first frame's events")
press("n"); wait(0.1); expect(ask("lapix.level") == "cellar", "the next one, without a fade out"); here = ask("here"); before = ask("every"); wait(0.5)
expect(ask("here") == here and ask("there") > 20 and ask("both") == here and ask("every") > before + 20, "now only the second's, and those of all frames: %s" % ask("[here, there, both, every]"))
press("m"); wait(0.2); expect(ask("lapix.level") == "cellar", "it fades out first"); wait(0.6); expect(ask("lapix.level") == "end", "and then the last one comes")
"""), 0)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_collisions_and_limits(self):
        level = json.loads(json.dumps(starter.LEVEL))
        for name, z in ("Ball", 0), ("Wall", 60):
            level["objects"][name] = {"kind": "sphere", "radius": 4, "material": "shine"}
        add = lambda name: [{"do": "add", "value": name, "number": "1"}]
        data = {"values": dict.fromkeys(("hits", "over", "ones", "slow", "frames", "early", "late", "none", "left"), 0), "events": [
            {"if": [{"is": "pressed", "key": "e"}], "do": [{"do": "create", "thing": "Ball", "x": "0", "y": "100", "z": "0"}, {"do": "create", "thing": "Wall", "x": "40", "y": "100", "z": "0"}, {"do": "create", "thing": "Wall", "x": "-90", "y": "100", "z": "0"}]},
            {"if": [{"is": "held", "key": "r"}], "do": [{"do": "set part", "thing": "Ball", "part": "x", "number": "40"}]},
            {"if": [{"is": "held", "key": "t"}], "do": [{"do": "set part", "thing": "Ball", "part": "x", "number": "0"}]},
            {"if": [{"is": "collides", "thing": "Ball", "to": "Wall"}], "do": add("hits")},
            {"if": [{"is": "touches", "thing": "Ball", "to": "Wall"}], "do": add("over")},
            {"if": [{"is": "held", "key": "f"}, {"is": "one time"}], "do": add("ones")},
            {"if": [{"is": "held", "key": "f"}, {"is": "restrict", "seconds": "0.5"}], "do": add("slow")},
            {"if": [{"is": "frame starts"}], "do": add("frames")},
            {"if": [{"is": "timer less", "seconds": "0.2"}], "do": add("early")},
            {"if": [{"is": "timer greater", "seconds": "0.2"}], "do": add("late")},
            {"if": [{"is": "never"}], "do": add("none")},
            {"if": [{"is": "pressed", "key": "c"}, {"is": "closest", "thing": "Wall", "to": "Ball"}], "do": [{"do": "destroy", "thing": "Wall"}, {"do": "subtract", "value": "left", "number": "1"}]},
            {"if": [{"is": "pressed", "key": "n"}], "do": [{"do": "next frame"}]},
            {"if": [{"is": "pressed", "key": "b"}], "do": [{"do": "previous frame"}]},
            {"if": [{"is": "pressed", "key": "g"}], "do": [{"do": "level", "level": "levels/cellar.frame3d"}]}]}
        path = self.make(data, level, starter.script("T", events=True), **{"levels/cellar.frame3d": frame3d.text(frame3d.new())})
        self.assertEqual(self.play(path, """
wait(0.4); expect(ask("frames") == 1 and 8 < ask("early") < 15 and ask("late") > 5 and ask("none") == 0, "the timer: %s" % ask("[frames, early, late, none]"))
press("e"); wait(0.2); expect(ask("[hits, over]") == [0, 0], "apart at first")
hold("r", 0.5); wait(0.1); expect(ask("hits") == 1 and ask("over") > 20, "one collision, and overlapping all the time: %s" % ask("[hits, over]"))
hold("t", 0.2); wait(0.1); hold("r", 0.2); wait(0.1); expect(ask("hits") == 2, "again after a break: %s" % ask("hits"))
hold("f", 1.2); expect(ask("ones") == 1 and ask("slow") == 3, "once, and at most twice a second: %s" % ask("[ones, slow]"))
press("c"); wait(0.1); expect(count("Wall") == 1 and get("Wall.x") == -90 and ask("left") == -1, "only the closest")
first = ask("lapix.level"); press("n"); wait(0.2); expect(ask("lapix.level") == "cellar" and ask("frames") == 2, "the next frame"); press("b"); wait(0.2); expect(ask("lapix.level") == first and ask("frames") == 3, "and back")
"""), 0)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_screen(self):
        """A title with a button, a field and a list; a menu with a bar; one name for two things; a group with values; events of each crate."""
        data = {"values": {"name": "", "music": 5, "total": 0, "said": ""}, "texts": {"Hint": [12, 12, 190, 24]}, "kinds": {"Loose": ["Crate", "Light"]},
                "controls": {"Go": {"kind": "button", "at": [110, 60, 100, 24], "words": "Go"}, "Name": {"kind": "field", "at": [110, 90, 100, 24], "hint": "Name"}, "Way": {"kind": "list", "at": [110, 120, 100, 36], "rows": ["Easy", "Hard"]}},
                "menus": {"Pause": {"at": [80, 60, 160, 66], "title": "Pause", "rows": ["Go on", {"words": "Music", "value": "music", "to": 10}, "Give up"]}},
                "events": [
                    {"if": [{"is": "button", "control": "Go"}], "do": [{"do": "set", "value": "name", "number": "typed(Name)"}, {"do": "set", "value": "said", "number": "chosen(Way)"}, *({"do": "hide control", "control": one} for one in ("Go", "Name", "Way")), {"do": "write", "text": "Hint", "words": "Hello {typed(Name)}"}]},
                    {"if": [{"is": "picked", "menu": "Pause", "row": "Give up"}], "do": [{"do": "run", "group": "Count", "number": "2", "with": {"much": "100"}}]},
                    {"group": "Count", "called": True, "takes": ["much"], "events": [{"do": [{"do": "add", "value": "total", "number": "much * loop"}]}]},
                    {"if": [{"is": "pressed", "key": "k"}], "do": [{"do": "set", "value": "total", "number": "count(Loose)"}]},
                    {"if": [{"is": "pressed", "key": "h"}, {"is": "place", "thing": "Loose", "part": "x", "how": "<", "number": "25"}], "do": [{"do": "hide", "thing": "Loose"}]},
                    {"group": "Own", "of": "Crate", "events": [{"if": [{"is": "every", "seconds": "Crate.x / 60"}], "do": [{"do": "add own", "thing": "Crate", "value": "beats", "number": "1"}]}]},
                    {"if": [{"is": "pressed", "key": "l"}], "do": [{"do": "level", "level": "levels/cellar.frame3d", "fade": "0.3"}]}]}
        path = self.make(data, **{"levels/cellar.frame3d": frame3d.text(frame3d.new())})
        self.assertEqual(self.play(path, """
wait(0.3); click(360, 230); type("Ada"); click(360, 326); wait(0.1); picture("title"); click(360, 162); wait(0.2)
expect(ask("(name, said)") == ("Ada", "Hard"), "field and list: %s" % (ask("(name, said)"),)); expect(ask("lapix.text('Hint').said") == "Hello Ada" and not ask("lapix.player.frozen"), "the title is gone")
press("escape"); wait(0.1); press("down"); press("right"); press("right"); wait(0.1); expect(ask("music") == 7, "a bar changes a value: %s" % ask("music")); press("down"); wait(0.1); press("enter"); wait(0.2)
expect(ask("total") == 300, "a group with a value, twice: %s" % ask("total")); press("k"); wait(0.1); expect(ask("total") == 6, "one name for two things: %s" % ask("total"))
wait(1); beats = ask("[(round(c.x), c.beats) for c in lapix.objects['Crate']]"); expect(max(beats)[1] < min(beats)[1], "each crate has its own clock: %s" % beats)
press("h"); wait(0.1); expect(ask("[c.visible for c in lapix.all_of('Crate', 'Light')].count(False)") == 3, "picked among both: %s" % ask("[(c.name, c.x, c.visible) for c in lapix.all_of('Crate', 'Light')]"))
press("l"); wait(0.15); expect(ask("lapix.level") == "start", "getting dark"); wait(0.6); expect(ask("lapix.level") == "cellar", "there")
"""), 0)

    @staticmethod
    def play(path, test):
        file = os.path.join(os.path.dirname(path), "play.py")
        with open(file, "w") as opened:
            opened.write(test)
        return play.play(path, file, game_in)


if __name__ == "__main__":
    unittest.main(argv=[a for a in sys.argv if a != "play"])

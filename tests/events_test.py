"""Event lists: python3 tests/events_test.py. With `play` it also plays games that are made of them alone, without a window."""
import glob
import shutil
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
        usual = {"thing": "Crate", "someone": "Star", "value": "points", "textbox": "Hint", "level": "cellar", "sound": "sounds/bell.ogg", "material": "wood", "group": "Later", "loop": "Later", "animation": "walk", "counter": "Count", "best": "Best", "check": "Tick", "radio": "Pick", "combo": "Box", "picture": "Face", "picture file": "face.png", "array": "Map", "thing name": "Crate", "words": "Hello", "button": "Go", "field": "Name", "list": "Rows", "control": "Go", "menu": "Pause", "row": "Quit"}
        more = dict(values={"points": 0}, texts={"Hint": [0, 0, 100, 20]}, controls={"Go": {"kind": "button"}, "Name": {"kind": "field"}, "Rows": {"kind": "list"}, "Count": {"kind": "counter"}, "Best": {"kind": "best"}, "Tick": {"kind": "check"}, "Pick": {"kind": "radio"}, "Box": {"kind": "combo"}, "Face": {"kind": "picture"}}, arrays={"Map": {"size": [10, 1, 1]}}, menus={"Pause": {"rows": ["Quit"]}})
        group = {"group": "Later", "called": True, "events": [{"if": [], "do": []}]}
        for kind, (_, words, fields) in events.CONDITIONS.items():
            if kind == "else":                      # Only after another event: test_play_else_players_forces
                continue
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
        names = {"one": "Crate", "counter": "Count", "best": "Best", "array": "Map", "textbox": "Hint", "list": "Rows", "field": "Name", "check": "Tick", "radio": "Pick", "combo": "Box", "sound": "bell"}
        from lapix import events_more
        for name, (many, _) in events_more.FUNCTIONS.items():
            kind = events_more.NAMED.get(name)
            given = ([names[kind]] if kind else []) + ["1"] * ((many or 2) - bool(kind) if many != 0 else 0)
            python({"do": [{"do": "set", "value": "n", "number": "%s(%s)" % (name, ", ".join(given))}]}, values={"n": 0}, texts={"Hint": [0, 0, 100, 20]}, arrays={"Map": {"size": [10]}},
                   controls={"Rows": {"kind": "list"}, "Name": {"kind": "field"}, "Count": {"kind": "counter"}, "Best": {"kind": "best"}, "Tick": {"kind": "check"}, "Pick": {"kind": "radio"}, "Box": {"kind": "combo"}})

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
        level["things"] += [{"object": "Star", "at": [0, 60, 0]}, {"object": "Dust", "at": [0, 90, 0]}]
        controls = {"Go": {"kind": "button"}, "Name": {"kind": "field"}, "Rows": {"kind": "list", "rows": ["One", "Two"]}, "Count": {"kind": "counter", "at": [10, 40, 60, 24]}, "Best": {"kind": "best", "at": [10, 70, 200, 100]}, "Tick": {"kind": "check"},
                    "Pick": {"kind": "radio", "rows": ["One", "Two"], "at": [110, 60, 100, 40]}, "Box": {"kind": "combo", "rows": ["One", "Two"]}, "Face": {"kind": "picture", "picture": "face.png", "at": [100, 50, 32, 32]}}
        for how in controls.values():
            how.setdefault("at", [110, 60, 100, 40])
            how["shown"] = False
        return level, {"values": {"points": 0, "n": 0}, "texts": {"Hint": [12, 12, 190, 24]}, "controls": controls, "menus": {"Pause": {"at": [80, 60, 160, 66], "title": "Pause", "rows": ["Quit"]}}, "arrays": {"Map": {"size": [10, 10, 10]}},
                       "paragraphs": {"Hint": ["First", "Second"]}, "events": []}

    USUAL = {"thing": "Crate", "someone": "Star", "value": "points", "textbox": "Hint", "level": "start", "sound": "sounds/bell.wav", "material": "wood", "group": "Later", "loop": "Later", "animation": "walk", "counter": "Count", "best": "Best", "check": "Tick",
             "radio": "Pick", "combo": "Box", "picture": "Face", "picture file": "face.png", "font file": "", "array": "Map", "thing name": "Star", "button": "Go", "field": "Name", "list": "Rows", "control": "Go", "menu": "Pause", "row": "Quit"}
    # What ends or stops the game, or needs something that a test hasn't
    LEFT = {"quit", "restart game", "pause", "pause any", "program", "level", "frame number", "next frame", "previous frame", "password", "restart", "join", "shader", "light", "reach", "burst", "emit", "words of", "record demo", "play demo", "screenshot", "push", "throw", "body speed", "body spin", "gravity"}

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_every_entry(self):
        """Each condition and each action once in a running game: none may stop with a mistake."""
        level, data = self.full()
        given = lambda known, kind: {name: self.USUAL.get(field, usual) if field in self.USUAL and (not usual or field == "someone") else usual or "Hello" for name, (field, usual) in known[kind][2].items()}
        plain, given = given, lambda known, kind: {**plain(known, kind), **({"thing": "Dust"} if kind.startswith("particle") else {})}
        conditions = [kind for kind in events.CONDITIONS if kind not in ("python", "else")]
        actions = [kind for kind in events.ACTIONS if kind not in self.LEFT]
        data["events"] = [{"group": "Later", "called": True, "events": [{"if": [], "do": []}]},
                          *({"if": [{"is": "value", "value": "n", "how": "=", "number": str(number)}, {"is": kind, **given(events.CONDITIONS, kind)}], "do": [{"do": "add", "value": "points", "number": "1"}]} for number, kind in enumerate(conditions, 1)),
                          *({"if": [{"is": "value", "value": "n", "how": "=", "number": str(number)}], "do": [{"do": kind, **given(events.ACTIONS, kind)}]} for number, kind in enumerate(actions, 1001))]
        next(one for one in data["events"] if one.get("do", [{}])[0].get("do") == "create named")["do"][0]["words"] = "Star"
        path = self.make(data, level)
        os.makedirs(os.path.join(os.path.dirname(path), "sounds"))
        from PIL import Image
        Image.new("RGBA", (32, 32), (250, 200, 60, 255)).save(os.path.join(os.path.dirname(path), "face.png"))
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
    def test_play_movements(self):
        level = json.loads(json.dumps(starter.LEVEL))
        level["world"] = {**level.get("world", {}), "fog": None}
        put = lambda name, at, *moves, **more: (level["objects"].__setitem__(name, {"kind": "box", "size": [4, 4, 4], "material": "wood", "movements": list(moves), **more}), level["things"].append({"object": name, "at": at}))
        put("Runner", [100, 50, 0], {"kind": "path", "speed": 60, "nodes": [{"at": [0, 0, 30], "name": "corner"}, {"at": [30, 0, 30], "pause": 0.2}], "loop": False}, {"kind": "circle", "speed": 360, "radius": 10})
        put("Bird", [200, 50, 0], {"kind": "vector", "speed": 30, "yaw": 90})
        put("Pong", [0, 100, 100], {"kind": "ball", "speed": 60, "ways": [90]})
        put("Side", [40, 100, 100], size=[4, 40, 40], solid="moves")
        put("Walker", [-100, 50, 0], {"kind": "eight", "speed": 40, "gain": 1000, "loss": 1000, "camera": False})
        put("Car", [-200, 50, 0], {"kind": "race", "speed": 60, "gain": 60, "turning": 90})
        put("Hopper", [-150, 60, 200], {"kind": "platform", "speed": 40, "jump": 60, "gravity": 150, "camera": False})
        put("Table", [-150, 40, 200], size=[80, 4, 80], solid="moves")
        put("Dog", [300, 50, 0], {"kind": "chase", "speed": 30, "goal": "Bird", "near": 10})
        add = lambda name: [{"do": "add", "value": name, "number": "1"}]
        data = {"values": dict.fromkeys(("corners", "ends", "bounces"), 0), "events": [
            {"if": [{"is": "named node", "thing": "Runner", "words": "corner"}], "do": add("corners")}, {"if": [{"is": "path over", "thing": "Runner"}], "do": add("ends")}, {"if": [{"is": "bounces", "thing": "Pong"}], "do": add("bounces")},
            {"if": [{"is": "pressed", "key": "n"}], "do": [{"do": "next movement", "thing": "Runner"}]}, {"if": [{"is": "pressed", "key": "v"}], "do": [{"do": "movement stop", "thing": "Bird"}]}, {"if": [{"is": "pressed", "key": "b"}], "do": [{"do": "reverse", "thing": "Bird"}, {"do": "movement start", "thing": "Bird"}]},
            {"if": [{"is": "pressed", "key": "l"}], "do": [{"do": "launch", "thing": "Side", "what": "Light", "speed": "50"}]}]}
        self.assertEqual(self.play(self.make(data, level), """
at = lambda name: ask("[round(v, 1) for v in lapix.objects['%s'][0].position]" % name)
first = at("Bird")[0]; wait(0.5); expect(abs(at("Bird")[0] - first - 15) < 1.5, "straight on: %s" % at("Bird")); expect(at("Runner")[0] > 100 or at("Runner")[2] > 10, "along the path: %s" % at("Runner"))
expect(abs(at("Hopper")[1] - 44) < 1, "it fell on the table: %s" % at("Hopper")); press("space"); wait(0.2); expect(at("Hopper")[1] > 48, "a jump: %s" % at("Hopper")); wait(1); expect(abs(at("Hopper")[1] - 44) < 1, "and down again")
wait(0.3); expect(ask("corners") >= 1 and ask("ends") >= 1 and at("Runner") == [130, 50, 30], "a named node, and the end: %s" % ask("[corners, ends]")); expect(ask("lapix.movement(lapix.objects['Runner'][0]).stopped"), "it stands")
expect(ask("bounces") >= 1 and at("Pong")[0] < 36, "it bounced off the wall: %s" % at("Pong"))
press("n"); wait(0.25); x, _, z = at("Runner"); expect(abs(((x - 130) ** 2 + (z - 20) ** 2) ** 0.5 - 10) < 0.3 and x > 131, "around a circle: %s" % at("Runner"))
press("v"); wait(0.1); there = at("Bird"); wait(0.3); expect(at("Bird") == there, "stopped"); press("b"); wait(0.5); expect(at("Bird")[0] < there[0] - 10, "and back")
hold("right", 0.5); expect(at("Walker")[0] > -85 and at("Walker")[2] == 0, "keys: %s" % at("Walker")); x = at("Walker")[0]; wait(0.3); expect(abs(at("Walker")[0] - x) < 1, "it stops when they are let go")
hold("up", 0.8); expect(at("Car")[2] > 8, "the car: %s" % at("Car")); hold("up", "right", 0.5); expect(ask("lapix.objects['Car'][0].yaw") > 15, "turned")
expect(ask("lapix.objects['Dog'][0].distance_to(lapix.objects['Bird'][0])") < 60, "the dog follows")
lights = count("Light"); press("l"); wait(0.3); expect(count("Light") == lights + 1 and at("Light") is not None, "launched")
"""), 0)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_results(self):
        """What the many entries of events_more.py do."""
        level, data = self.full()
        level["objects"]["Crate"].pop("movements")
        level["objects"]["Crate"]["qualifiers"], level["objects"]["Star"]["qualifiers"] = ["Good"], ["Good"]
        level["objects"]["Star"].update(events=["star.events"], values={"power": 7})
        press = lambda key, *do, more=(), **rest: {"if": [{"is": "pressed", "key": key}, *more], "do": list(do), **rest}
        data["values"].update(dict.fromkeys(("fires", "odd", "gone", "goods", "deep", "loops", "waits", "got", "keys", "left", "quits"), 0), name="")
        plus = lambda name, number="1": {"do": "add", "value": name, "number": number}
        data["events"] = [
            press("a", {"do": "set timer", "seconds": "100"}), press("b", {"do": "fire often", "words": "tick", "number": "3", "seconds": "0.1", "between": "0.1"}), {"if": [{"is": "on event", "words": "tick"}], "do": [plus("fires")]},
            press("c", {"do": "add score", "number": "250"}, {"do": "subtract lives", "number": "3"}, {"do": "set counter", "counter": "Count", "number": "score_plus(1)" if False else "Player.score + 1"}), {"if": [{"is": "no lives"}], "do": [plus("gone")]},
            press("d", {"do": "array write", "array": "Map", "number": "42", "x": "3", "y": "4"}, {"do": "set", "value": "got", "number": "array(Map, 3, 4) + array(Map, 0)"}, {"do": "ini set", "words": "test", "place": "A", "item": "B", "number": "5"}, plus("got", "ini('test', 'A', 'B')")),
            press("e", more=[{"is": "near", "thing": "Good", "far": "1000", "to": "Player"}], *[plus("goods", "picked(Good)")]),
            press("f", {"do": "spread", "thing": "Crate", "number": "10", "value": "number"}, {"do": "each", "thing": "Crate", "group": "all"}), {"if": [{"is": "on each", "thing": "Crate", "loop": "all"}], "do": [plus("loops", "Crate.number")]},
            press("g", plus("deep"), more=[{"is": "random one", "thing": "Crate"}], children=[{"if": [{"is": "value", "value": "deep", "how": ">", "number": "0"}], "do": [{"do": "destroy", "thing": "Crate"}, plus("deep", "10")]}, {"if": [{"is": "never"}], "do": [plus("deep", "100")]}]),
            press("h", {"do": "save frame", "words": "one"}), press("i", {"do": "load frame", "words": "one"}), press("j", {"do": "destroy", "thing": "Crate"}, {"do": "set", "value": "deep", "number": "99"}, {"do": "put player", "x": "0", "y": "14", "z": "20"}), {"if": [{"is": "all gone", "thing": "Crate"}], "do": [plus("gone", "10")]},
            press("k", {"do": "animate once", "thing": "Star", "animation": "spin"}), press("l", {"do": "run", "group": "Later", "number": "1000"}), {"group": "Later", "called": True, "events": [{"if": [], "do": [plus("waits")]}, {"if": [{"is": "compare", "number": "loop", "how": "=", "other": "5"}], "do": [{"do": "stop loop", "group": "Later"}]}]},
            press("m", {"do": "insert score", "best": "Best", "number": "300", "words": "Ann"}, {"do": "insert score", "best": "Best", "number": "500", "words": "Bo"}, {"do": "show control", "control": "Best"}), press("n", {"do": "combo choose", "control": "Box", "place": "2"}, {"do": "check", "control": "Tick"}, {"do": "insert row", "control": "Rows", "words": "Zero", "place": "1"}),
            press("p", {"do": "next paragraph", "text": "Hint"}, {"do": "next paragraph", "text": "Hint"}), press("q", {"do": "loop on", "sound": "sounds/bell.wav", "channel": "4", "number": "0"}, {"do": "main volume", "number": "50"}, {"do": "sound volume", "sound": "sounds/bell.wav", "number": "80"}), press("r", {"do": "channel stop", "channel": "4"}),
            press("v", {"do": "show control", "control": "Face"}, {"do": "place control", "control": "Face", "x": "0", "y": "0"}, {"do": "place text", "text": "Hint", "x": "20", "y": "100"}),
            {"if": [{"is": "any key"}], "do": [plus("keys")]}, press("t", {"do": "pause any"}), press("u", {"do": "swap", "thing": "Star", "to": "Lamp"}, {"do": "flash", "thing": "Star", "seconds": "0.1"})]
        data["controls"]["Power"] = {"kind": "counter", "look": "bar right", "value": 40, "high": 100, "colour": [250, 40, 40], "at": [200, 200, 100, 14]}
        level["objects"]["Star"]["animations"] = {"spin": [0, 10, 50, True]}
        behaviour = {"values": {}, "texts": {}, "events": [{"if": [{"is": "own", "thing": "Star", "value": "power", "how": "<", "number": "10"}], "do": [{"do": "add own", "thing": "Star", "value": "power", "number": "1"}]}]}
        path = self.make(data, level, **{"star.events": events.text(events.complete(behaviour))})
        os.makedirs(os.path.join(os.path.dirname(path), "sounds"))
        from PIL import Image
        Image.new("RGBA", (32, 32), (250, 200, 60, 255)).save(os.path.join(os.path.dirname(path), "face.png"))
        import wave
        with wave.open(os.path.join(os.path.dirname(path), "sounds", "bell.wav"), "wb") as file:
            file.setparams((1, 2, 8000, 0, "NONE", ""))
            file.writeframes(bytes(16000))
        self.assertEqual(self.play(path, """
wait(0.4); expect(ask("lapix.objects['Star'][0].power") == 10, "its behaviour, from its own value: %s" % ask("lapix.objects['Star'][0].power")); now = ask("lapix.frame_time()"); expect(0.2 < now < 1, "the timer of the frame: %s" % now)
from PIL import Image; shown = Image.open(picture("bar")).convert("RGB"); scale = shown.height / 240; red = [shown.getpixel((int(x * scale), int(207 * scale)))[0] > 200 for x in (205, 230, 250, 290)]; expect(red == [True, True, False, False], "a bar that is 40 of 100 full: %s" % red)
press("a"); wait(0.1); expect(100 < ask("lapix.frame_time()") < 101, "set"); press("b"); wait(0.6); expect(ask("fires") == 3, "three events fired: %s" % ask("fires"))
press("c"); wait(0.1); expect(ask("[lapix.players[1].score, lapix.players[1].lives, lapix.counter('Count').value, gone]") == [250, 0, 251, 1], "score, lives, a counter: %s" % ask("[lapix.players[1].score, lapix.players[1].lives, lapix.counter('Count').value, gone]"))
press("d"); wait(0.1); expect(ask("got") == 47, "an array and a file: %s" % ask("got")); press("e"); wait(0.1); expect(ask("goods") == 4, "a qualifier of the properties: %s" % ask("goods"))
press("f"); wait(0.1); expect(ask("loops") == 10 + 11 + 12, "spread, and a loop for each: %s" % ask("loops")); press("h"); wait(0.1); deep = ask("deep")
press("g"); wait(0.1); expect(ask("deep") == 11 and count("Crate") == 2, "a child event acts on what its parent picked: %s" % ask("deep"))
press("j"); wait(0.1); expect(count("Crate") == 0 and ask("gone") == 11, "all are gone, once: %s" % ask("gone")); press("i"); wait(0.2); expect(count("Crate") == 3 and ask("deep") == 0 and ask("round(lapix.player.position[2])") == -50, "the frame as it was saved: %s" % ask("[deep, lapix.player.position]"))
press("k"); wait(0.4); expect(ask("lapix.objects['Star'][0].animation") == "spin" and ask("lapix.objects['Star'][0].animation_over") is True, "an animation that ended"); press("l"); wait(0.1); expect(ask("waits") == 5, "a loop that was stopped: %s" % ask("waits"))
press("m"); wait(0.1); expect(ask("lapix.high_score(lapix.counter('Best'), 1, 1)") == "Bo" and ask("lapix.high_score(lapix.counter('Best'), 2)") == 300, "the best scores"); press("n"); wait(0.1); expect(ask("[lapix.button('Box').value, lapix.button('Tick').checked, lapix.list('Rows').rows]") == ["Two", True, ["Zero", "One", "Two"]], "combo, check box and list: %s" % ask("[lapix.button('Box').value, lapix.button('Tick').checked, lapix.list('Rows').rows]"))
press("p"); wait(0.1); expect(ask("lapix.paragraph_of('Hint')") == 2 and ask("lapix.text('Hint').said") == "Second", "paragraphs")
press("q"); wait(0.2); expect(ask("lapix.is_playing(4)") and ask("lapix.is_playing('bell')"), "a sound on its channel"); press("r"); wait(0.1); expect(not ask("lapix.is_playing(4)"), "stopped")
keys = ask("keys"); press("x"); wait(0.1); expect(ask("keys") == keys + 1, "any key"); press("u"); wait(0.05); expect(ask("lapix.objects['Lamp'][0].y") == 60, "swapped")
press("v"); wait(0.1); expect(ask("lapix.button('Face').visible") and ask("[round(lapix.button('Face').x_on_view, 3), round(lapix.text('Hint').y_on_view, 3)]") == [round((0 + 16) / 240 - 960 / 540 / 2, 3), round((120 - 100 - 12) / 240, 3)], "a picture and a text at other places: %s" % ask("[lapix.button('Face').x_on_view, lapix.text('Hint').y_on_view]"))
press("t"); wait(0.1); time_ = ask("lapix.time()"); wait(0.4); expect(ask("lapix.time()") == time_, "everything stands still"); press("x"); wait(0.3); expect(ask("lapix.time()") > time_ + 0.1, "and goes on")
"""), 0)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_bodies_and_demos(self):
        level = json.loads(json.dumps(starter.LEVEL))
        level["world"] = {**level.get("world", {}), "gravity": -40}
        level["objects"]["Crate"].update(solid="", body={"kind": "falls", "weight": 1, "bounce": 0, "grip": 0.5, "shape": "box"})
        level["objects"]["Weight"] = {"kind": "sphere", "radius": 3, "material": "wood", "body": {"kind": "falls", "shape": "ball"}}
        level["things"].append({"object": "Weight", "at": [150, 80, 0]})
        level["objects"]["Hook"] = {"kind": "box", "size": [2, 2, 2], "material": "wood", "body": {"kind": "still"}}
        level["things"].append({"object": "Hook", "at": [150, 90, 0]})
        press = lambda key, *do: {"if": [{"is": "pressed", "key": key}], "do": list(do)}
        data = {"values": {"runs": 0, "ends": 0, "walked": 0}, "events": [
            {"if": [{"is": "start"}], "do": [{"do": "join", "thing": "Weight", "to": "Hook", "joint": "rope"}]}, press("u", {"do": "push", "thing": "Crate", "way": "up", "speed": "60"}), press("z", {"do": "gravity", "x": "0", "y": "0", "z": "0"}),
            press("r", {"do": "record demo", "words": "walk"}), press("s", {"do": "stop demo"}), press("p", {"do": "put player", "x": "0", "y": "14", "z": "-50"}, {"do": "play demo", "words": "walk"}),
            {"if": [{"is": "held", "key": "f"}, {"is": "one time"}], "do": [{"do": "add", "value": "runs", "number": "1"}]}, press("g", {"do": "restart"}), {"if": [{"is": "frame ends"}], "do": [{"do": "add", "value": "ends", "number": "1"}]},
            press("t", {"do": "transparency", "thing": "Hook", "number": "50"})]}
        self.assertEqual(self.play(self.make(data, level), """
at = lambda name: ask("[round(v, 1) for v in lapix.objects['%s'][0].position]" % name)
wait(1.5); expect(at("Weight")[1] > 70, "it hangs on a rope: %s" % at("Weight")); low = at("Crate")[1]; press("u"); wait(0.3); expect(at("Crate")[1] > low + 5, "pushed up: %s" % at("Crate"))
press("f"); wait(0.1); press("f"); wait(0.1); expect(ask("runs") == 1, "once"); press("g"); wait(0.3); expect(ask("ends") == 1, "the end of the frame"); press("f"); wait(0.1); expect(ask("runs") == 2, "and once more in the frame that began again: %s" % ask("runs"))
press("t"); wait(0.1); expect(ask("lapix.objects['Hook'][0].transparency") == 0.5, "half see-through")
"""), 0)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_else_players_forces(self):
        level = json.loads(json.dumps(starter.LEVEL))
        level["world"] = {**level.get("world", {}), "gravity": -40}
        def put(name, at, **more):
            level["objects"][name] = {"kind": "box", "size": [4, 4, 4], "material": "wood", **more}
            level["things"].append({"object": name, "at": at})
        falls = {"kind": "falls", "weight": 1, "bounce": 0, "grip": 0.5, "shape": "box"}
        put("Belt", [200, 0, 0], size=[80, 4, 20], solid="moves", body={"kind": "still"}, force={"kind": "carry", "strength": 20, "way": "to the right"})
        put("Parcel", [180, 4.2, 0], body=falls)
        put("Fan", [0, 2, 200], size=[20, 4, 20], body={"kind": "still"})
        put("Feather", [0, 8, 200], body=falls)
        put("Magnet", [-200, 60, 0], body={"kind": "still"}, force={"kind": "pull", "strength": 400, "reach": 60, "off": True})
        put("Shelf", [-200, 24, 0], size=[20, 4, 20], body={"kind": "still"})
        put("Nail", [-200, 28.2, 0], body=falls)
        put("Second", [300, 50, 100], movements=[{"kind": "eight", "speed": 40, "gain": 1000, "loss": 1000, "camera": False, "player": 2}])
        plus = lambda name: {"do": "add", "value": name, "number": "1"}
        press = lambda key, *do, more=(): {"if": [{"is": "pressed", "key": key}, *more], "do": list(do)}
        is_ = lambda number: {"is": "value", "value": "n", "how": "=", "number": str(number)}
        data = {"values": {**dict.fromkeys(("n", "ones", "twos", "others", "kids", "elses", "threes", "saved"), 0), "words": ""}, "texts": {"Hint": [20, 20, 200, 24]}, "controls": {"Name": {"kind": "field", "at": [20, 60, 120, 20], "shown": False}, "Rows": {"kind": "list", "at": [20, 100, 120, 60], "rows": ["Ash", "Birch"], "shown": False}}, "events": [
            {"if": [is_(1)], "do": [plus("ones")]}, {"if": [{"is": "else"}, is_(2)], "do": [plus("twos")]}, {"if": [{"is": "else"}], "do": [plus("others")]},
            {"if": [is_(3)], "do": [], "children": [{"if": [{"is": "compare", "number": "ones", "how": ">", "other": "9999"}], "do": [plus("kids")]}, {"if": [{"is": "else"}], "do": [plus("elses")]}]},
            {"if": [{"is": "held", "key": "x"}, {"is": "repeat", "times": "3"}], "do": [plus("threes")]},
            press("b", {"do": "blow", "thing": "Fan", "strength": "200", "reach": "80", "way": "up"}), press("m", {"do": "force on", "thing": "Magnet"}),
            press("p", {"do": "add score", "player": "2", "number": "30"}, {"do": "set lives", "player": "3", "number": "8"}, {"do": "set string", "value": "words", "words": "{score(2)} {lives(3)} {system()} {bit_and(6, 3)} {find_row(Rows, 'birch')}"}),
            press("c", {"do": "to clipboard", "words": "from the game"}, {"do": "show control", "control": "Name"}, {"do": "clear field", "control": "Name"}, {"do": "paste field", "control": "Name"}),
            press("r", {"do": "frame rate", "number": "20"}, {"do": "write", "text": "Hint", "words": "Red"}, {"do": "text colour", "text": "Hint", "colour": "#ff2020"}),
            press("v", {"do": "save frame", "words": "here"}), {"if": [{"is": "frame saved"}], "do": [plus("saved")]}, press("k", {"do": "player key", "player": "2", "way": "forward", "key": "o"})]}
        self.assertEqual(self.play(self.make(data, level), """
from PIL import Image
at = lambda name: ask("[round(v, 1) for v in lapix.objects['%s'][0].position]" % name)
number = lambda n: (ask("globals().update(n=%d)" % n), wait(0.2), ask("[ones, twos, others]"))[-1]
a = number(1); b = number(2); c = number(5); expect(b[0] > a[0] - 1 and b[1] > a[1], "the second: %s %s" % (a, b)); expect(c[2] > b[2], "neither of both: %s" % c)
before = ask("[ones, twos, others]"); d = number(1); expect(d[0] > before[0] and d[2] - before[2] <= 2, "the first keeps both others away: %s %s" % (before, d))
number(3); expect(ask("kids") == 0 and ask("elses") > 5, "Else of a child event: %s" % ask("[kids, elses]"))
hold("x", 0.4); expect(ask("threes") == 3, "three times: %s" % ask("threes"))
expect(at("Parcel")[0] > 190, "the treadmill: %s" % at("Parcel")); low = at("Feather")[1]; press("b"); wait(0.6); expect(at("Feather")[1] > low + 5, "the fan: %s %s" % (low, at("Feather")))
low = at("Nail")[1]; press("m"); wait(0.6); expect(at("Nail")[1] > low + 5, "the magnet: %s %s" % (low, at("Nail")))
z = at("Second")[2]; hold("up", 0.3); expect(at("Second")[2] == z, "not the keys of the first player"); hold("w", 0.3); expect(at("Second")[2] > z + 5, "but its own: %s" % at("Second"))
press("k"); wait(0.05); z = at("Second")[2]; hold("o", 0.3); expect(at("Second")[2] > z + 5, "another key")
press("p"); wait(0.1); expect(ask("words") == "30 8 Linux 2 2", "players and functions: %s" % ask("words"))
press("v"); wait(0.1); expect(ask("saved") == 1, "just saved: %s" % ask("saved"))
press("r"); wait(0.2); shown = Image.open(picture("red")).convert("RGB"); red = sum(p[0] > 200 and p[1] < 90 for p in shown.getdata()); expect(red > 20, "red words: %s dots" % red); expect(ask("lapix.frame_rate()") == 20, "the frame rate")
press("c"); wait(0.2); expect(ask("lapix.field('Name').value") == "from the game", "copied and pasted")
"""), 0)

    @unittest.skipUnless("play" in sys.argv, "needs the engine")
    def test_play_fonts_tooltips_selection_particles(self):
        level = json.loads(json.dumps(starter.LEVEL))
        level["world"] = {**level.get("world", {}), "gravity": 0}
        level["objects"]["Roof"] = {"kind": "box", "size": [60, 4, 60], "material": "wood"}
        for number, name in enumerate(("Stops", "Bounces", "Ends", "Leaves")):
            level["objects"][name] = {"kind": "particles", "material": "wood", "amount": 60, "seconds": [3, 3], "speed": 40, "spread": 0, "gravity": 0, "size": [2, 2]}
            level["things"].append({"object": name, "at": [500 * (number + 1), 0, 0]})
            if name != "Leaves":
                level["things"].append({"object": "Roof", "at": [500 * (number + 1), 32, 0]})
        fonts = sorted(glob.glob("/usr/share/fonts/**/DejaVuSans.ttf", recursive=True))
        on = lambda key, *do: {"if": [{"is": "pressed", "key": key}], "do": list(do)}
        hits = lambda thing, *do: {"if": [{"is": "particle hits one", "thing": thing, "what": "Roof"}], "do": [{"do": "add", "value": thing.lower(), "number": "1"}, *do]}
        data = {"values": dict.fromkeys(("stops", "bounces", "ends", "leaves", "marked", "high"), 0), "texts": {"Big": [10, 10, 300, 60], "Small": [10, 80, 200, 24]},
                "controls": {"Name": {"kind": "field", "at": [10, 120, 200, 24], "value": "one two three"}, "Go": {"kind": "button", "at": [10, 160, 80, 24]}},
                "menus": {"Pause": {"at": [80, 60, 200, 110], "rows": ["Go on", "Quit"], "escape": False}}, "styles": {"Big": {"size": 24, "bold": True}, "Go": {"tooltip": "Starts it"}, "Pause": {"size": 24}}, "events": [
            {"if": [{"is": "start"}], "do": [{"do": "write", "text": "Big", "words": "Large"}, {"do": "write", "text": "Small", "words": "Large"}]},
            hits("Stops", {"do": "stop particles", "thing": "Stops"}, {"do": "set", "value": "high", "number": "particle_y(Stops)"}), hits("Bounces", {"do": "bounce particles", "thing": "Bounces", "percent": "100"}), hits("Ends", {"do": "destroy particles", "thing": "Ends"}),
            {"if": [{"is": "particle leaves", "thing": "Leaves", "x": "2000", "y": "0", "z": "0", "width": "20", "height": "40", "depth": "20"}], "do": [{"do": "add", "value": "leaves", "number": "1"}, {"do": "destroy particles", "thing": "Leaves"}]},
            {"if": [{"is": "text selected", "control": "Name"}, {"is": "once"}], "do": [{"do": "add", "value": "marked", "number": "1"}]},
            on("f1", {"do": "text font", "text": "Small", "font": "own.ttf"}, {"do": "text size", "text": "Small", "number": "16"}), on("f2", {"do": "text italic", "text": "Small", "on": "on"}), on("f3", {"do": "tooltip", "control": "Go", "words": "Another one, longer"}),
            on("f4", {"do": "select text", "control": "Name", "first": "1", "count": "3"}), on("f5", {"do": "replace selected", "control": "Name", "words": "1"}), on("f6", {"do": "select all", "control": "Name"}, {"do": "cut field", "control": "Name"})]}
        if not fonts:
            data["events"] = [event for event in data["events"] if "own.ttf" not in json.dumps(event)]
        path = self.make(data, level)
        if fonts:
            shutil.copy(fonts[0], os.path.join(os.path.dirname(path), "own.ttf"))
        self.assertEqual(self.play(path, """
from PIL import Image
S = 540 / 240
def seen(name, box):                                         # The letters in a part of the picture: how many dots, how wide and high in pixels of 240
    shown = Image.open(picture(name)).convert("RGB").crop([int(v * S) for v in box]); mask = shown.convert("L").point(lambda v: 255 * (v > 170)); found = mask.getbbox() or (0, 0, 0, 0)
    return sum(mask.histogram()[255:]), round((found[2] - found[0]) / S), round((found[3] - found[1]) / S)
field = lambda what="value": ask("lapix.field('Name').%%s" %% what)
wait(0.3); big, small = seen("fonts", (13, 13, 300, 66)), seen("fonts", (13, 83, 200, 101)); expect(abs(big[2] - 2 * small[2]) <= 2 and big[1] > 1.8 * small[1], "twice as large: %%s %%s" %% (big, small))
if %r:
    press("f1"); wait(0.2); own = seen("own", (13, 83, 200, 101)); expect(own != small and own[0] > 50, "another font: %%s" %% (own,)); expect(ask("lapix.text('Small').LINE") > 16, "with lines of its own")
press("f2"); wait(0.2); expect(seen("leans", (13, 83, 200, 101))[1] > small[1], "italic")
# Text in the field: with the mouse, the keys, and events
wait(0.2); drag(13 * S, 132 * S, 190 * S, 132 * S); wait(0.1); expect(field("selection") == "one two three", "pulled over: %%r" %% field("selection")); expect(ask("marked") == 1, "an event hears of it")
picture("selected"); shot = Image.open(picture("selected")).convert("RGB"); expect(shot.getpixel((int(18 * S), int(125.5 * S)))[0] > 200, "it is marked: %%s" %% (shot.getpixel((int(18 * S), int(125.5 * S))),))
click(200 * S, 132 * S); expect(field("selection") == "", "a click ends it"); hold("shift", "left", 0.1); wait(0.05); hold("shift", "left", 0.1); expect(field("selection") == "ee", "shift: %%r" %% field("selection"))
press("backspace"); expect(field() == "one two thr", "gone: %%r" %% field()); hold("ctrl", "a", 0.1); expect(field("selection") == "one two thr", "all"); hold("ctrl", "c", 0.1); press("end"); hold("ctrl", "v", 0.1); expect(field() == "one two throne two thr", "copied and pasted: %%r" %% field())
press("f4"); wait(0.05); expect(field("selection") == "one", "by an event"); press("f5"); expect(field() == "1 two throne two thr", "replaced: %%r" %% field()); 
click(45 * S, 132 * S); click(45 * S, 132 * S); wait(0.1); word = field("selection"); expect(word in ("two", "throne"), "a word with two clicks: %%r" %% word); type("X"); expect("X" in field() and word not in field().split("X")[0], "typed over it: %%r" %% field())
press("f6"); expect(field() == "" and ask("lapix.clipboard()").count("X") == 1, "all cut")
# A menu with a font of its own, which changes while it is open
ask("lapix.menu('Pause').open()"); wait(0.1); large = seen("menu", (88, 64, 270, 160))[2]; ask("lapix.menu('Pause').set_font(size=12)"); wait(0.1); expect(large > 1.6 * seen("menu12", (88, 64, 270, 160))[2] > 0, "the menu's font"); press("down"); wait(0.1); expect(ask("lapix.menu('Pause').chosen") == 1, "and it still works"); ask("lapix.menu('Pause').close()"); wait(0.1)
# The tooltip
tip = lambda: ask("lapix._tips_shown()")
mouse(40 * S, 172 * S); wait(0.2); expect(not tip(), "not at once"); wait(0.6); expect(tip(), "then it comes"); one = ask("list(lapix._tips_size())"); picture("tooltip"); press("f3"); mouse(40 * S, 60 * S); wait(0.2); expect(not tip(), "it goes")
mouse(40 * S, 172 * S); wait(0.8); expect(tip() and ask("list(lapix._tips_size())")[0] > one[0], "other words, wider"); click(40 * S, 172 * S); expect(not tip(), "a click hides it")
# Particles
v = {name: ask(name) for name in ("stops", "bounces", "ends", "leaves")}; expect(all(n > 20 for n in v.values()), "all of them: %%s" %% v); expect(abs(ask("high") - 30) < 0.1, "where they hit: %%s" %% ask("high"))
number = lambda name: ask("lapix.objects['%%s'][0].particles" %% name); expect(number("Ends") < 60 < 150 < number("Stops"), "destroyed, and stopped: %%s %%s" %% (number("Ends"), number("Stops"))); expect(number("Leaves") < 40, "gone behind the zone: %%s" %% number("Leaves"))
""" % bool(fonts)), 0)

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

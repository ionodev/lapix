"""Event lists: games without code. A file that ends in .events becomes rules in Python, which everybody can read:  lapix events FILE  shows them.

The file is JSON: "values" (numbers and texts that the game remembers), "texts" (text boxes: name to [x, y, width, height]) and "events". An event has
conditions and actions, each a dict: {"if": [{"is": "near", "thing": "Light", "to": "Player", "far": 8}], "do": [{"do": "destroy", "thing": "Light"}]}.
"not" in a condition turns it around. "any" in an event: one true condition is enough. {"group": name, "events": [...]} holds events that belong together,
{"note": text} is only for people.

"controls" has buttons, fields and lists: name to {"kind": "button", "at": [x, y, width, height], "words": "Play"}. "menus": name to {"at": ..., "title": ...,
"rows": [words, or {"words": "Music", "value": "music", "to": 10}], "escape": true}. "kinds": one name for several things, {"Enemy": ["Bat", "Rat"]}.
A group with "called" waits for the action that does it, and "takes": ["speed"] are values that it gets then. A group with "of": "Bat" belongs to a thing:
its events happen for each bat by itself.

Conditions pick things, and actions act on those that were picked: here every Light that is near is destroyed, and no other. A thing of which nothing was picked
is meant with all its copies. What an action has just created counts as picked.

A value changes once for each time the event happens, however many things were picked:  picked(Light)  says how many.

A field for a number takes a calculation, such as  found * 2 + random(1, 6)  or  Crate.y + 1, and a text shows one in curly brackets: Found {found} of 3."""
import ast
import json
import keyword
import os
import re

from . import assets

OPERATORS = {"=": "==", "≠": "!=", "<": "<", "≤": "<=", ">": ">", "≥": ">="}
PLACES = {"x": 0, "y": 1, "z": 2}
PARTS = ("x", "y", "z", "yaw", "pitch", "roll")                       # What every thing has. Any other name is a value of its own
COLOURS = {"", "white", "gold", "grey", "red", "green", "blue"}      # {gold} in a text box is a colour
RESERVED = {"lapix", "math", "random", "time", "count", "picked", "typed", "chosen", "row", "distance", "loop", "groups", "level"} | set(keyword.kwlist) | {"abs", "min", "max", "round", "int", "str", "len", "range", "float", "bool", "list", "dict", "set", "any", "all", "sum", "print", "sorted"}
WAYS = {"to the right": (1, 0, 0), "to the left": (-1, 0, 0), "up": (0, 1, 0), "down": (0, -1, 0), "away": (0, 0, 1), "closer": (0, 0, -1)}

# What can be chosen: name -> (heading, words, {field: (kind, usual)}). The words say it as a sentence, with the fields in {}
CONDITIONS = {
    "start": ("Time", "The game starts", {}),
    "always": ("Time", "Always", {}),
    "every": ("Time", "Every {seconds} seconds", {"seconds": ("number", "1")}),
    "after": ("Time", "{seconds} seconds after the start", {"seconds": ("number", "3")}),
    "once": ("Time", "Only once while the rest is true", {}),
    "chance": ("Time", "With a chance of {percent} %", {"percent": ("number", "50")}),
    "pressed": ("Keys", "{key} is pressed", {"key": ("key", "e")}),
    "held": ("Keys", "{key} is held", {"key": ("key", "space")}),
    "pad pressed": ("Keys", "{button} is pressed on a gamepad", {"button": ("pad", "a")}),
    "pad held": ("Keys", "{button} is held on a gamepad", {"button": ("pad", "a")}),
    "click": ("Keys", "The {button} mouse button is pressed", {"button": ("mouse", "left")}),
    "near": ("Things", "{thing} is closer than {far} to {to}", {"thing": ("thing", ""), "far": ("number", "10"), "to": ("someone", "Player")}),
    "touches": ("Things", "{thing} touches {to}", {"thing": ("thing", ""), "to": ("someone", "Player")}),
    "looked at": ("Things", "The player looks at {thing} from less than {far}", {"thing": ("thing", ""), "far": ("number", "30")}),
    "clicked": ("Things", "The mouse points at {thing}", {"thing": ("thing", "")}),
    "place": ("Things", "{part} of {thing} {how} {number}", {"thing": ("thing", ""), "part": ("part", "y"), "how": ("compare", "<"), "number": ("number", "0")}),
    "own": ("Things", "Value {value} of {thing} {how} {number}", {"thing": ("thing", ""), "value": ("own", "health"), "how": ("compare", "≤"), "number": ("number", "0")}),
    "visible": ("Things", "{thing} is visible", {"thing": ("thing", "")}),
    "gliding": ("Things", "{thing} is gliding", {"thing": ("thing", "")}),
    "random one": ("Things", "Pick one {thing}", {"thing": ("thing", "")}),
    "count": ("Things", "The number of {thing} {how} {number}", {"thing": ("thing", ""), "how": ("compare", "="), "number": ("number", "0")}),
    "value": ("Values", "{value} {how} {number}", {"value": ("value", ""), "how": ("compare", "="), "number": ("any", "0")}),
    "compare": ("Values", "{number} {how} {other}", {"number": ("any", "0"), "how": ("compare", "="), "other": ("any", "0")}),
    "on ground": ("Player", "The player stands on the ground", {}),
    "stands on": ("Player", "The player stands on {thing}", {"thing": ("thing", "")}),
    "player place": ("Player", "{part} of the player {how} {number}", {"part": ("part", "y"), "how": ("compare", "<"), "number": ("number", "-50")}),
    "says": ("Texts", "{text} is still writing", {"text": ("textbox", "")}),
    "button": ("Screen", "The button {control} is pressed", {"control": ("button", "")}),
    "entered": ("Screen", "Enter is pressed in {control}", {"control": ("field", "")}),
    "listed": ("Screen", "A row of {control} is chosen", {"control": ("list", "")}),
    "shown": ("Screen", "{control} is shown", {"control": ("control", "")}),
    "picked": ("Screen", "{row} is chosen in {menu}", {"menu": ("menu", ""), "row": ("row", "")}),
    "menu open": ("Screen", "The menu {menu} is open", {"menu": ("menu", "")}),
    "enters": ("Game", "The player comes to {level}", {"level": ("level", "")}),
    "in level": ("Game", "The level is {level}", {"level": ("level", "")}),
    "group on": ("Game", "The group {group} is on", {"group": ("group", "")}),
    "python": ("Game", "Python: {code}", {"code": ("code", "True")}),
}
PLACE = {"x": ("number", "0"), "y": ("number", "10"), "z": ("number", "0")}
ACTIONS = {
    "create": ("Things", "Create {thing} at {x}, {y}, {z}", {"thing": ("thing", ""), **PLACE}),
    "create at": ("Things", "Create {thing} at {to}", {"thing": ("thing", ""), "to": ("someone", "Player")}),
    "destroy": ("Things", "Destroy {thing}", {"thing": ("thing", "")}),
    "put": ("Things", "Put {thing} at {x}, {y}, {z}", {"thing": ("thing", ""), **PLACE}),
    "put at": ("Things", "Put {thing} where {to} is", {"thing": ("thing", ""), "to": ("someone", "Player")}),
    "show": ("Things", "Show {thing}", {"thing": ("thing", "")}),
    "hide": ("Things", "Hide {thing}", {"thing": ("thing", "")}),
    "paint": ("Things", "Paint {thing} with {material}", {"thing": ("thing", ""), "material": ("material", "")}),
    "set own": ("Things", "Set value {value} of {thing} to {number}", {"thing": ("thing", ""), "value": ("own", "health"), "number": ("any", "0")}),
    "add own": ("Things", "Add {number} to value {value} of {thing}", {"thing": ("thing", ""), "value": ("own", "health"), "number": ("number", "-1")}),
    "move": ("Movement", "Move {thing} {way} by {speed} per second", {"thing": ("thing", ""), "way": ("way", "up"), "speed": ("number", "10")}),
    "forward": ("Movement", "Move {thing} forward by {speed} per second", {"thing": ("thing", ""), "speed": ("number", "10")}),
    "turn": ("Movement", "Turn {thing} by {speed} degrees per second", {"thing": ("thing", ""), "speed": ("number", "90")}),
    "set part": ("Movement", "Set {part} of {thing} to {number}", {"thing": ("thing", ""), "part": ("part", "y"), "number": ("number", "0")}),
    "face": ("Movement", "Turn {thing} towards {to}", {"thing": ("thing", ""), "to": ("someone", "Player")}),
    "glide": ("Movement", "Let {thing} glide to {x}, {y}, {z} with speed {speed}", {"thing": ("thing", ""), **PLACE, "speed": ("number", "20")}),
    "glide to": ("Movement", "Let {thing} glide to {to} with speed {speed}", {"thing": ("thing", ""), "to": ("someone", "Player"), "speed": ("number", "20")}),
    "halt": ("Movement", "Stop {thing}", {"thing": ("thing", "")}),
    "push": ("Movement", "Push {thing} {way} with {speed}", {"thing": ("thing", ""), "way": ("way", "up"), "speed": ("number", "30")}),
    "throw": ("Movement", "Throw {thing} where the player looks with speed {speed}", {"thing": ("thing", ""), "speed": ("number", "60")}),
    "hold": ("Movement", "Let the player hold {thing}", {"thing": ("thing", "")}),
    "let go": ("Movement", "Let go of {thing}", {"thing": ("thing", "")}),
    "frames": ("Looks", "Play the frames {first} to {last} of {thing}", {"thing": ("thing", ""), "first": ("number", "0"), "last": ("number", "20")}),
    "size": ("Looks", "Make {thing} {number} times as large", {"thing": ("thing", ""), "number": ("number", "2")}),
    "burst": ("Looks", "Let {thing} throw {number} particles", {"thing": ("thing", ""), "number": ("number", "40")}),
    "light": ("Looks", "Give the lamp {thing} the colour {colour}", {"thing": ("thing", ""), "colour": ("colour", "#ffd0a0")}),
    "reach": ("Looks", "Let the lamp {thing} reach {number} far", {"thing": ("thing", ""), "number": ("number", "200")}),
    "set": ("Values", "Set {value} to {number}", {"value": ("value", ""), "number": ("any", "0")}),
    "add": ("Values", "Add {number} to {value}", {"value": ("value", ""), "number": ("number", "1")}),
    "save": ("Values", "Save all values", {}),
    "load": ("Values", "Load the saved values", {}),
    "write": ("Texts", "Write in {text}: {words}", {"text": ("textbox", ""), "words": ("words", "")}),
    "say": ("Texts", "Write in {text}, letter by letter: {words}", {"text": ("textbox", ""), "words": ("words", "")}),
    "clear": ("Texts", "Clear {text}", {"text": ("textbox", "")}),
    "show control": ("Screen", "Show {control}", {"control": ("control", "")}),
    "hide control": ("Screen", "Hide {control}", {"control": ("control", "")}),
    "words": ("Screen", "Write on the button {control}: {words}", {"control": ("button", ""), "words": ("words", "Play")}),
    "fill": ("Screen", "Put into the field {control}: {words}", {"control": ("field", ""), "words": ("words", "")}),
    "add row": ("Screen", "Add to the list {control}: {words}", {"control": ("list", ""), "words": ("words", "")}),
    "clear list": ("Screen", "Empty the list {control}", {"control": ("list", "")}),
    "open menu": ("Screen", "Open the menu {menu}", {"menu": ("menu", "")}),
    "close menu": ("Screen", "Close the menu {menu}", {"menu": ("menu", "")}),
    "fade out": ("Screen", "Let the picture disappear in {seconds} seconds behind {colour}", {"seconds": ("number", "1"), "colour": ("colour", "#000000")}),
    "fade in": ("Screen", "Bring the picture back in {seconds} seconds", {"seconds": ("number", "1")}),
    "sound": ("Sounds", "Play {sound}", {"sound": ("sound", "")}),
    "sound at": ("Sounds", "Play {sound} from {to}", {"sound": ("sound", ""), "to": ("someone", "")}),
    "loop": ("Sounds", "Play {sound} again and again", {"sound": ("sound", "")}),
    "silence": ("Sounds", "Stop {sound}", {"sound": ("sound", "")}),
    "put player": ("Player", "Put the player at {x}, {y}, {z}", {**PLACE, "y": ("number", "14")}),
    "player speed": ("Player", "Set the player's speed to {number}", {"number": ("number", "40")}),
    "player jump": ("Player", "Set how high the player jumps to {number}", {"number": ("number", "60")}),
    "freeze": ("Player", "Freeze the player", {}),
    "unfreeze": ("Player", "Let the player move again", {}),
    "level": ("Game", "Go to {level}, dark for {fade} seconds", {"level": ("level", ""), "fade": ("number", "0")}),
    "wait": ("Game", "Wait {seconds} seconds, then go on", {"seconds": ("number", "1")}),
    "group on": ("Game", "Turn the group {group} on", {"group": ("group", "")}),
    "group off": ("Game", "Turn the group {group} off", {"group": ("group", "")}),
    "run": ("Game", "Do the group {group}, {number} times", {"group": ("group", ""), "number": ("number", "1")}),
    "python": ("Game", "Python: {code}", {"code": ("code", "pass")}),
    "quit": ("Game", "End the game", {}),
}


class EventError(ValueError):
    """A mistake in an event list."""

    def __init__(self, message, number=0, file=""):
        super().__init__(message)
        self.number, self.file = number, file

    def __str__(self):
        return "%s%s" % ("%s, event %d: " % (self.file, self.number) if self.number else self.file and self.file + ": ", self.args[0])


# --- The file ------------------------------------------------------------------

SECTIONS = "values", "texts", "controls", "menus", "kinds"


def new():
    return {**{name: {} for name in SECTIONS}, "events": []}


def load(path):
    with open(path, encoding="utf-8") as file:
        try:
            return complete(json.load(file))
        except ValueError as problem:
            raise EventError(str(problem), file=os.path.basename(path)) from None


def complete(data):
    if not isinstance(data, dict) or not isinstance(data.get("events", []), list):
        raise EventError("this isn't an event list")
    return {**{name: dict(data.get(name) or {}) for name in SECTIONS}, "events": list(data.get("events") or [])}


def text(data):
    """The file's text: one event in a line, so that git shows what changed."""
    data = complete(data)
    line = lambda value: json.dumps(value, ensure_ascii=False)

    def rows(events, deep):
        made = []
        for event in events:
            if "group" in event:
                rest = {key: value for key, value in event.items() if key != "events"}
                made.append("%s%s, \"events\": %s}" % (" " * deep, line(rest)[:-1], rows(event.get("events", []), deep + 1)))
            else:
                made.append(" " * deep + line(event))
        return "[\n" + ",\n".join(made) + "\n" + " " * (deep - 1) + "]" if made else "[]"
    sections = "".join(' "%s": %s,\n' % (name, line(data[name])) for name in SECTIONS if data[name] or name in ("values", "texts"))
    return '{\n "format": 1,\n%s "events": %s\n}\n' % (sections, rows(data["events"], 2))


def numbered(events, inside=(), count=None):
    """(number, event, the groups around it): every row has a number, as the editor shows it."""
    count = count if count is not None else [0]
    for event in events:
        count[0] += 1
        yield count[0], event, inside
        if "group" in event:
            yield from numbered(event.get("events", []), (*inside, event), count)


# --- Calculations ----------------------------------------------------------------

FUNCTIONS = {"random": 2, "count": 1, "picked": 1, "typed": 1, "chosen": 1, "row": 1, "distance": 2, "abs": 1, "min": None, "max": None, "round": None, "int": 1, "sin": 1, "cos": 1, "sqrt": 1}
ALLOWED = (ast.BinOp, ast.UnaryOp, ast.Compare, ast.BoolOp, ast.IfExp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.USub, ast.UAdd, ast.Not, ast.And, ast.Or,
           ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Load)


class Calculation(ast.NodeTransformer):
    """What somebody typed into a field becomes Python."""

    def __init__(self, event):
        self.event, self.rules = event, event.rules

    def python(self, words):
        words = str(words).strip()
        if not words:
            raise EventError("a field is empty")
        try:
            tree = ast.parse(words, mode="eval")
        except SyntaxError:
            raise EventError("%r isn't a calculation" % words) from None
        return ast.unparse(self.visit(tree))

    def visit(self, node):
        if isinstance(node, (ast.Name, ast.Attribute, ast.Call, ast.Constant, ast.Expression)):
            return super().visit(node)
        if not isinstance(node, ALLOWED):
            raise EventError("%r can't be in a calculation" % ast.unparse(node))
        return self.generic_visit(node)

    def visit_Constant(self, node):
        if not isinstance(node.value, (int, float, str)):
            raise EventError("%r can't be in a calculation" % node.value)
        return node

    def visit_Name(self, node):
        if node.id in self.rules.values or node.id in self.event.takes or node.id == "loop":
            return node
        if node.id == "time":
            return self.made("lapix.time()")
        if node.id == "level":
            return self.made("lapix.level")
        if self.rules.thing(node.id, False):
            raise EventError("what of %s? Such as %s.x" % (node.id, node.id))
        raise EventError("there is no value %r" % node.id)

    def visit_Attribute(self, node):
        if not isinstance(node.value, ast.Name):
            raise EventError("%r can't be in a calculation" % ast.unparse(node))
        return self.made(self.event.part_of(node.value.id, node.attr))

    def visit_Call(self, node):
        name = getattr(node.func, "id", "")
        if name not in FUNCTIONS or node.keywords:
            raise EventError("there is no %s(). There are: %s" % (name or ast.unparse(node.func), ", ".join(FUNCTIONS)))
        if FUNCTIONS[name] is not None and len(node.args) != FUNCTIONS[name]:
            raise EventError("%s() takes %d values" % (name, FUNCTIONS[name]))
        if name in ("typed", "chosen", "row"):
            control = node.args[0].value if isinstance(node.args[0], ast.Constant) else getattr(node.args[0], "id", "")
            control = self.rules.control(control, "field" if name == "typed" else "list")
            return self.made({"typed": "lapix.field(%r).value", "chosen": "(lapix.list(%r).value or '')", "row": "(-1 if lapix.list(%r).chosen is None else lapix.list(%r).chosen) + 1"}[name] % ((control,) * (2 if name == "row" else 1)))
        if name in ("count", "picked", "distance"):
            names = [one.value if isinstance(one, ast.Constant) else getattr(one, "id", "") for one in node.args]
            if name == "count":
                return self.made("len(%s)" % self.rules.all(self.rules.thing(names[0])))
            if name == "picked":
                thing = self.rules.thing(names[0])
                return self.made("len(%s)" % (self.event.many(thing) if thing in self.event.picked else self.rules.all(thing)))
            one, other = (self.event.first(n) for n in names)
            return self.made("math.dist(%s.position, %s.position)" % (one, other))
        given = [ast.unparse(self.visit(one)) for one in node.args]
        if name == "random":
            self.rules.imports.add("random")
            whole = all(isinstance(one, ast.Constant) and isinstance(one.value, int) for one in node.args)
            return self.made("random.%s(%s)" % ("randint" if whole else "uniform", ", ".join(given)))
        if name in ("sin", "cos"):
            return self.made("math.%s(math.radians(%s))" % (name, given[0]))
        return self.made("%s(%s)" % ("math.sqrt" if name == "sqrt" else name, ", ".join(given)))

    def made(self, code):
        if "math." in code:
            self.rules.imports.add("math")
        return ast.parse(code, mode="eval").body


# --- One event -------------------------------------------------------------------

def _word(name):
    """A name for a variable, from the name of a thing."""
    made = re.sub(r"\W+", "_", name.lower()).strip("_") or "thing"
    return "_" + made if made[0].isdigit() else made


class Event:
    """Writes the function of one event."""

    def __init__(self, rules, number, takes=(), of=None):
        """takes: names of values that its group gets. of: the thing that its group belongs to."""
        self.rules, self.number, self.takes, self.of = rules, number, takes, of
        self.lines, self.deep, self.picked, self.current, self.ending, self.changes, self.waits, self.asked = [], 1, {}, {}, [], set(), [], 0

    def say(self, line): self.lines.append("    " * self.deep + line if line else "")
    def number_(self, words): return Calculation(self).python(words)

    def one(self, name):
        """The variable for one of these things."""
        word = _word(name)
        return word + "_" if word in RESERVED or word in self.rules.values or word + "s" in self.rules.values else word

    def many(self, name): return self.one(name) + "s"

    def first(self, name):
        """What "Crate" means where a single one is needed."""
        if name.lower() == "player":
            return "lapix.player"
        name = self.rules.thing(name)
        if name in self.current:
            return self.current[name]
        return self.many(name) + "[0]" if name in self.picked else self.rules.all(name) + "[0]" * (name in self.rules.kinds)

    def part_of(self, name, part):
        """Crate.x, Player.yaw or Crate.health."""
        if name.lower() == "player":
            if part in PLACES:
                return "lapix.player.position[%d]" % PLACES[part]
            if part in ("yaw", "pitch"):
                return "lapix.player.heading[%d]" % (part == "pitch")
            if part in ("speed", "falling", "walked"):
                return "lapix.player." + part
            raise EventError("the player has no %s" % part)
        if name.lower() == "mouse" and part in ("x", "y"):
            return "lapix.mouse." + part
        one = self.first(name)
        return "%s.%s" % (one, part) if part in PARTS else self.own(one, name, part)

    def own(self, one, name, value):
        """A value that belongs to a thing. Before anybody sets it, it is 0, or what the list of values says: "Crate.health": 3"""
        if not str(value).isidentifier():
            raise EventError("%r can't be the name of a value: use letters, digits and _" % value)
        return "getattr(%s, %r, %r)" % (one, value, self.rules.usual.get((self.rules.thing(name), value), 0))

    def each(self, name, line):
        """The same for all that were picked, or for all there are. line: gets the variable of one."""
        name = self.rules.thing(name)
        one = self.one(name)
        self.say("for %s in %s:" % (one, self.many(name) if name in self.picked else self.rules.all(name)))
        self.current[name] = one
        self.deep += 1
        try:
            for each in [line(one)] if isinstance(line(one), str) else line(one):
                self.say(each)
        finally:
            self.deep -= 1
            del self.current[name]

    # -- Conditions
    def test(self, condition):
        """(thing, code): thing is what it picks, or None."""
        kind, get = condition.get("is"), condition.get
        if kind not in CONDITIONS:
            raise EventError("there is no condition %r" % kind)
        given = {name: get(name, usual) for name, (_, usual) in CONDITIONS[kind][2].items()}
        thing = self.rules.thing(given["thing"]) if "thing" in given else None
        if thing and kind not in ("count",):
            self.current[thing] = self.one(thing)
        try:
            return thing if kind != "count" else None, self.question(kind, given, thing)
        finally:
            self.current.pop(thing, None)

    def question(self, kind, given, thing):
        number, one = self.number_, thing and self.one(thing)
        how = lambda: OPERATORS.get(given["how"]) or self.wrong("there is no comparison %r" % given["how"])
        name = "event %d" % self.number
        self.asked += 1
        mark = lambda text: "%r %% %s.id" % (text + " %d", self.one(self.of)) if self.of else repr(text)            # Each thing has a clock of its own
        if kind == "start":
            return "lapix.just_started()"
        if kind == "always":
            return "True"
        if kind == "every":
            return "lapix.every(%s, %s)" % (number(given["seconds"]), mark("%s.%d" % (name, self.asked)))
        if kind == "after":
            return "lapix.time() >= %s and lapix.begins(%s)" % (number(given["seconds"]), mark("%s.%d" % (name, self.asked)))
        if kind == "once":
            return "lapix.begins(%s)" % mark(name)
        if kind == "chance":
            self.rules.imports.add("random")
            return "random.random() * 100 < %s" % number(given["percent"])
        if kind in ("pressed", "held"):
            return "lapix.key_%s(%r)" % ("pressed" if kind == "pressed" else "down", self.rules.key(given["key"]))
        if kind in ("pad pressed", "pad held"):
            return "lapix.pad_%s(%r)" % ("pressed" if kind == "pad pressed" else "down", self.rules.button(given["button"]))
        if kind == "click":
            return "lapix.mouse_pressed(%r)" % given["button"]
        if kind in ("near", "touches"):
            other = given["to"]
            if other.lower() == "player":
                return "%s.distance_to(lapix.player) < %s" % (one, number(given["far"])) if kind == "near" else "lapix.player.touches(%s)" % one
            other = self.rules.thing(other)
            if other == thing:
                whom = self.rules.all(other)
                return ("any(%s.id != other.id and %s.distance_to(other) < %s for other in %s)" % (one, one, number(given["far"]), whom)) if kind == "near" else "any(%s.id != other.id and %s.touches(other) for other in %s)" % (one, one, whom)
            whom = self.many(other) if other in self.picked else self.rules.all(other)
            test = "%s.distance_to(%s) < %s" % (one, self.one(other), number(given["far"])) if kind == "near" else "%s.touches(%s)" % (one, self.one(other))
            return "any(%s for %s in %s)" % (test, self.one(other), whom)
        if kind == "looked at":
            return "lapix.player.looks_at(%s, %s)" % (one, number(given["far"]))
        if kind == "clicked":
            return "getattr(getattr(lapix.under_mouse(), 'thing', None), 'id', None) == %s.id" % one
        if kind == "place":
            return "%s %s %s" % (self.part_of(thing, self.part(given["part"])), how(), number(given["number"]))
        if kind == "own":
            return "%s %s %s" % (self.own(one, thing, given["value"]), how(), number(given["number"]))
        if kind in ("visible", "gliding"):
            return "%s.%s" % (one, kind)
        if kind == "random one":
            return "one of them"
        if kind == "count":
            return "len(%s) %s %s" % (self.rules.all(thing), how(), number(given["number"]))
        if kind == "value":
            return "%s %s %s" % (self.rules.value(given["value"]), how(), number(given["number"]))
        if kind == "compare":
            return "%s %s %s" % (number(given["number"]), how(), number(given["other"]))
        if kind == "on ground":
            return "lapix.player.on_ground"
        if kind == "stands on":
            return "lapix.player.standing_on is not None and lapix.player.standing_on.id == %s.id" % one
        if kind == "player place":
            return "%s %s %s" % (self.part_of("Player", self.part(given["part"])), how(), number(given["number"]))
        if kind == "says":
            return "lapix.text(%r).busy" % self.rules.textbox(given["text"])
        if kind == "button":
            return "lapix.button(%r).pressed" % self.rules.control(given["control"], "button")
        if kind == "entered":
            return "lapix.field(%r).entered" % self.rules.control(given["control"], "field")
        if kind == "listed":
            return "lapix.list(%r).pressed" % self.rules.control(given["control"], "list")
        if kind == "shown":
            return "lapix.button(%r).shown" % self.rules.control(given["control"])
        if kind == "picked":
            return "lapix.menu(%r).picked == %r" % self.rules.row(given["menu"], given["row"])
        if kind == "menu open":
            return "lapix.menu(%r).is_open" % self.rules.menu(given["menu"])
        if kind == "enters":
            return "lapix.just_entered(%r)" % self.rules.level(given["level"])
        if kind == "in level":
            return "lapix.level == %r" % self.rules.level(given["level"])
        if kind == "group on":
            return "groups[%r]" % self.rules.group(given["group"])
        if kind == "python":
            return self.rules.python(given["code"], "eval")

    @staticmethod
    def wrong(message): raise EventError(message)
    def part(self, part): return part if part in PARTS else self.wrong("%r isn't one of %s" % (part, ", ".join(PARTS)))

    def ask(self, event):
        conditions = event.get("if", [])
        if event.get("any") and len(conditions) > 1:
            asked = []
            for condition in conditions:
                thing, code = self.test(condition)
                if condition.get("is") in ("once", "random one"):
                    raise EventError("%r can't be one of several where any is enough" % CONDITIONS[condition["is"]][1])
                code = "not (%s)" % code if condition.get("not") else code
                asked.append("any(%s for %s in %s)" % (code, self.one(thing), self.many(thing) if thing in self.picked else self.rules.all(thing)) if thing else code)
            return self.unless("(%s)" % " or ".join(asked))
        last = [one for one in conditions if one.get("is") == "once"]               # Only after all others are true
        for condition in [one for one in conditions if one.get("is") != "once"] + last:
            thing, code = self.test(condition)
            if not thing:
                self.unless("not (%s)" % code if condition.get("not") else code)
                continue
            many, one = self.many(thing), self.one(thing)
            source = many if thing in self.picked else self.rules.all(thing)
            if condition["is"] == "random one":
                self.rules.imports.add("random")
                self.say("%s = list(%s)" % (many, source))
                self.say("%s = random.sample(%s, min(1, len(%s)))" % (many, many, many))
            else:
                self.say("%s = [%s for %s in %s if %s]" % (many, one, one, source, "not (%s)" % code if condition.get("not") else code))
            self.picked[thing] = many
            self.unless(many)
            # Both that touch are picked, not only the first
            other = condition.get("to", "Player")
            if condition["is"] in ("near", "touches") and not condition.get("not") and other.lower() != "player" and self.rules.thing(other) != thing:
                other = self.rules.thing(other)
                source = self.many(other) if other in self.picked else self.rules.all(other)
                far = " < " + self.number_(condition.get("far", "10")) if condition["is"] == "near" else ""
                self.say("%s = [%s for %s in %s if any(%s.%s(%s)%s for %s in %s)]" % (
                    self.many(other), self.one(other), self.one(other), source, one, "distance_to" if far else "touches", self.one(other), far, one, many))
                self.picked[other] = self.many(other)

    def unless(self, code):
        if code == "True":
            return
        self.say("if not %s:" % (code if re.fullmatch(r"[\w.]+(\([^()]*\))?|\(.*\)", code) and not re.search(r"\).*\(", code) else "(%s)" % code))
        self.say("    return")

    # -- Actions
    def act(self, action):
        kind = action.get("do")
        if kind not in ACTIONS:
            raise EventError("there is no action %r" % kind)
        given = {name: action.get(name, usual) for name, (_, usual) in ACTIONS[kind][2].items()}
        number, each, say = self.number_, self.each, self.say
        thing = self.rules.thing(given["thing"]) if "thing" in given else None
        place = lambda: ", ".join(number(given[axis]) for axis in "xyz")
        if kind in ("create", "create at"):
            if thing in self.rules.kinds:
                raise EventError("%s means several things: choose which one is created" % thing)
            where = place() if kind == "create" else "*%s.position" % self.first(given["to"])
            say("%s = [lapix.objects[%r].create(%s)]" % (self.many(thing), thing, where))
            self.picked[thing] = self.many(thing)
        elif kind == "destroy":                                             # In the end: the other actions may still ask where it is
            if thing not in self.ending:
                self.ending.append(thing)
        elif kind == "put":
            each(thing, lambda one: "%s.move_to(%s)" % (one, place()))
        elif kind == "put at":
            each(thing, lambda one: "%s.position = %s.position" % (one, self.first(given["to"])))
        elif kind in ("show", "hide"):
            each(thing, lambda one: "%s.visible = %s" % (one, kind == "show"))
        elif kind == "paint":
            each(thing, lambda one: "%s.paint(%r)" % (one, self.rules.material(given["material"])))
        elif kind in ("set own", "add own"):
            def own(one):
                now = self.own(one, thing, given["value"])
                return "%s.%s = %s" % (one, given["value"], number(given["number"]) if kind == "set own" else "%s + %s" % (now, self.bracket(number(given["number"]))))
            each(thing, own)
        elif kind == "move":
            way = WAYS.get(given["way"]) or self.wrong("there is no way %r" % given["way"])
            axis = next(n for n, part in enumerate(way) if part)
            each(thing, lambda one: "%s.%s %s= %s / 60" % (one, "xyz"[axis], "+" if way[axis] > 0 else "-", self.bracket(number(given["speed"]))))
        elif kind == "forward":
            each(thing, lambda one: "%s.move_forward(%s / 60)" % (one, self.bracket(number(given["speed"]))))
        elif kind == "turn":
            each(thing, lambda one: "%s.yaw += %s / 60" % (one, self.bracket(number(given["speed"]))))
        elif kind == "set part":
            each(thing, lambda one: "%s.%s = %s" % (one, self.part(given["part"]), number(given["number"])))
        elif kind == "face":
            each(thing, lambda one: "%s.face(%s.position[0], %s.position[2])" % (one, self.first(given["to"]), self.first(given["to"])))
        elif kind == "glide":
            each(thing, lambda one: "%s.glide_to(%s, %s)" % (one, place(), number(given["speed"])))
        elif kind == "glide to":
            each(thing, lambda one: "%s.glide_to(*%s.position, %s)" % (one, self.first(given["to"]), number(given["speed"])))
        elif kind == "halt":
            each(thing, lambda one: "%s.halt()" % one)
        elif kind == "push":
            way = WAYS.get(given["way"]) or self.wrong("there is no way %r" % given["way"])
            each(thing, lambda one: "%s.push(%s)" % (one, ", ".join("0" if not part else number(given["speed"]) if part > 0 else "-" + self.bracket(number(given["speed"])) for part in way)))
        elif kind == "throw":
            each(thing, lambda one: "%s.velocity = tuple(part * %s for part in lapix.player.ahead)" % (one, self.bracket(number(given["speed"]))))
        elif kind == "hold":
            each(thing, lambda one: "%s.attach_to(lapix.objects['Camera'], at=(4, -4, 12))" % one)
        elif kind == "let go":
            each(thing, lambda one: "%s.detach()" % one)
        elif kind == "frames":
            each(thing, lambda one: "%s.play_frames(%s, %s)" % (one, number(given["first"]), number(given["last"])))
        elif kind == "size":
            each(thing, lambda one: "%s.scale = tuple(part * %s for part in %s.scale)" % (one, self.bracket(number(given["number"])), one))
        elif kind == "burst":
            each(thing, lambda one: "%s.burst(int(%s))" % (one, number(given["number"])))
        elif kind == "light":
            each(thing, lambda one: "%s.colour = %r" % (one, self.colour(given["colour"])))
        elif kind == "reach":
            each(thing, lambda one: "%s.reach = %s" % (one, number(given["number"])))
        elif kind == "set":
            self.changes.add(self.rules.value(given["value"]))
            say("%s = %s" % (given["value"], number(given["number"])))
        elif kind == "add":
            self.changes.add(self.rules.value(given["value"]))
            say("%s += %s" % (given["value"], number(given["number"])))
        elif kind == "save":
            say("lapix.save('values', {%s})" % ", ".join("%r: %s" % (name, name) for name in self.rules.values))
        elif kind == "load":
            if self.rules.values:
                self.changes |= set(self.rules.values)
                say("saved = lapix.load('values', {})")
                for name in self.rules.values:
                    say("%s = saved.get(%r, %s)" % (name, name, name))
        elif kind in ("write", "say"):
            say("lapix.text(%r).%s(%s)" % (self.rules.textbox(given["text"]), kind, self.words(given["words"])))
        elif kind == "clear":
            say("lapix.text(%r).hide()" % self.rules.textbox(given["text"]))
        elif kind in ("sound", "loop", "silence", "sound at"):
            sound = "lapix.sounds[%r]" % self.rules.sound(given["sound"])
            if kind == "sound at":
                say("%s.play(at=%s)" % (sound, self.first(given["to"]) + (".position" if given["to"].lower() == "player" else "") if given["to"].lower() == "player" or self.rules.thing(given["to"]) in {**self.picked, **self.current}
                                       else "%s[0]" % self.rules.all(self.rules.thing(given["to"]))))
            else:
                say(sound + {"sound": ".play()", "loop": ".play(times=0)", "silence": ".stop()"}[kind])
        elif kind == "put player":
            say("lapix.player.position = (%s)" % place())
        elif kind in ("player speed", "player jump"):
            say("lapix.player.%s = %s" % (kind[7:], number(given["number"])))
        elif kind in ("freeze", "unfreeze"):
            say("lapix.player.frozen = %s" % (kind == "freeze"))
        elif kind == "level":
            fade = number(given["fade"])
            say("lapix.go_to(%r%s)" % (self.rules.level(given["level"]), "" if fade == "0" else ", fade=" + fade))
        elif kind in ("show control", "hide control"):
            say("lapix.button(%r).%s()" % (self.rules.control(given["control"]), kind[:4]))
        elif kind == "words":
            say("lapix.button(%r).words = %s" % (self.rules.control(given["control"], "button"), self.words(given["words"])))
        elif kind == "fill":
            say("lapix.field(%r).value = %s" % (self.rules.control(given["control"], "field"), self.words(given["words"])))
        elif kind == "add row":
            say("lapix.list(%r).add(%s)" % (self.rules.control(given["control"], "list"), self.words(given["words"])))
        elif kind == "clear list":
            say("lapix.list(%r).rows = []" % self.rules.control(given["control"], "list"))
        elif kind in ("open menu", "close menu"):
            say("lapix.menu(%r).%s()" % (self.rules.menu(given["menu"]), kind.split()[0]))
        elif kind == "fade out":
            say("lapix.fade(1, %s, %r)" % (number(given["seconds"]), self.colour(given["colour"])))
        elif kind == "fade in":
            say("lapix.fade(0, %s)" % number(given["seconds"]))
        elif kind in ("group on", "group off"):
            say("groups[%r] = %s" % (self.rules.group(given["group"]), kind == "group on"))
        elif kind == "run":
            name = self.rules.group(given["group"])
            if not self.rules.groups[name].get("called"):
                raise EventError("the group %s runs by itself. Only one that waits can be done" % name)
            say("for loop in range(1, int(%s) + 1):" % number(given["number"]))
            takes = self.rules.groups[name].get("takes", [])
            values = action.get("with") or {}
            missing = [one for one in takes if one not in values]
            if missing:
                raise EventError("the group %s needs %s" % (name, " and ".join(missing)))
            say("    %s(%s)" % (self.rules.called(name), ", ".join(["loop", *(number(values[one]) for one in takes)])))
        elif kind == "python":
            for line in self.rules.python(given["code"], "exec").split("\n"):
                say(line)
        elif kind == "quit":
            say("lapix.quit()")

    @staticmethod
    def colour(value):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(value)):
            raise EventError("%r isn't a colour" % value)
        return tuple(int(value[n:n + 2], 16) for n in (1, 3, 5))

    @staticmethod
    def bracket(code): return code if re.fullmatch(r"[\w.]+", code) else "(%s)" % code

    def words(self, words):
        """A text with calculations in curly brackets."""
        parts, given = [], []
        for piece in re.split(r"(\{[^{}]*\})", str(words)):
            if piece.startswith("{") and piece.endswith("}") and (piece[1:-1] in self.rules.values or piece[1:-1] in self.takes or piece[1:-1].strip() not in COLOURS):
                parts.append("%s")
                given.append("lapix.as_text(%s)" % self.number_(piece[1:-1]))
            else:
                parts.append(piece.replace("%", "%%"))
        if not given:
            return repr(str(words))
        return "%r %% %s" % ("".join(parts), given[0] if len(given) == 1 else "(%s)" % ", ".join(given)) if len(given) == 1 else "%r %% (%s)" % ("".join(parts), ", ".join(given))

    def end(self):
        """Destroys what is to be destroyed, after everything else."""
        for thing in self.ending:
            self.say("for %s in %s:" % (self.one(thing), self.many(thing) if thing in self.picked else self.rules.all(thing)))
            self.say("    %s.destroy()" % self.one(thing))
            if thing in self.picked:
                self.picked.pop(thing)
        self.ending = []

    def write(self, event, name, given="", first=()):
        for line in first:
            self.say(line)
        if self.of:
            self.say("%s = [%s]" % (self.many(self.of), self.one(self.of)))
            self.picked[self.of] = self.many(self.of)
        self.ask(event)
        actions, later = event.get("do", []), 0
        for action in actions:
            if action.get("do") == "wait":                                      # The rest is a function of its own, with what was picked by then
                self.end()
                later += 1
                known = ", ".join("%s=%s" % (many, many) for many in dict.fromkeys(self.picked.values()))
                self.say("")
                self.say("def later%s(%s):" % ("" if later == 1 else "_%d" % later, known))
                self.deep += 1
                seconds = self.number_(action.get("seconds", "1"))
                self.waits.append((seconds, later))
                for thing, many in self.picked.items():
                    self.say("%s = [%s for %s in %s if %s.exists]" % (many, self.one(thing), self.one(thing), many, self.one(thing)))
            else:
                self.act(action)
        self.end()
        for seconds, later in reversed(self.waits):
            self.deep -= 1
            if self.lines[-1].strip().startswith("def later"):
                self.lines.append("    " * (self.deep + 1) + "pass")
            self.say("lapix.after(%s, later%s)" % (seconds, "" if later == 1 else "_%d" % later))
        body = self.lines or ["    pass"]
        if self.changes:                                                        # A function inside another needs to know it as well
            known, made = "global " + ", ".join(sorted(self.changes)), ["    global " + ", ".join(sorted(self.changes))]
            for line in body:
                made.append(line)
                if line.strip().startswith("def later"):
                    made.append(" " * (len(line) - len(line.lstrip()) + 4) + known)
            body = made
        return ["def %s(%s):" % (name, given), *body]


# --- The whole list ----------------------------------------------------------------

class Rules:
    """What the events of one file may name, and the Python that they become."""

    def __init__(self, data, things=None, materials=None, levels=None, sounds=None, keys=None, buttons=None, texts=None, controls=None, menus=None):
        """things and so on: the names that there are. None: they aren't known, and everything goes."""
        self.data, self.things, self.materials, self.levels, self.sounds, self.keys, self.buttons = data, things, materials, levels, sounds, keys, buttons
        self.texts, self.kinds = {**dict.fromkeys(texts or ()), **data["texts"]}, {}
        self.controls = {**(controls or {}), **{name: how.get("kind", "button") for name, how in data["controls"].items()}}
        self.menus = {**dict.fromkeys(menus or ()), **data["menus"]}
        for name, of in data["kinds"].items():
            if self.thing(name, False) and self.things is not None:
                raise EventError("%s is a thing already, so it can't be the name for several" % name)
            self.kinds[name] = [self.thing(one) for one in of]
        self.values, self.usual = {}, {}
        for name, value in data["values"].items():
            thing, dot, own = name.rpartition(".")
            if not own.isidentifier() or own in RESERVED or keyword.iskeyword(own):
                raise EventError("%r can't be the name of a value: use letters, digits and _" % name)
            if dot:
                self.usual[self.thing(thing), own] = value
            else:
                self.values[name] = value
        self.groups = {}
        for _, event, _ in numbered(data["events"]):
            if "group" in event:
                if event["group"] in self.groups:
                    raise EventError("there are two groups called %s" % event["group"])
                self.groups[event["group"]] = event
                for one in event.get("takes", ()):
                    if not str(one).isidentifier() or one in RESERVED or one in self.values:
                        raise EventError("%r can't be what the group %s takes: use another name" % (one, event["group"]))
                if event.get("of"):
                    self.thing(event["of"])
        self.imports = set()

    def _one_of(self, name, known, what):
        if not name:
            raise EventError("choose %s" % what)
        if known is None or name in known:
            return name
        raise EventError("there is no %s %r" % (what.split(" ", 1)[1], name))

    def thing(self, name, needed=True):
        """The real name: Big_Crate means "Big Crate" where a name can't have spaces."""
        name = str(name)
        for one in self.kinds:
            if one.replace(" ", "_").lower() == name.replace(" ", "_").lower():
                return one
        if self.things is None:
            return name if name or not needed else self._one_of(name, None, "a thing")
        found = next((one for one in self.things if one == name), None) or next((one for one in self.things if one.replace(" ", "_").lower() == name.replace(" ", "_").lower()), None)
        return found if found or not needed else self._one_of(name, self.things, "a thing")

    def all(self, name):
        """The Python for all that there are."""
        return "lapix.all_of(%s)" % ", ".join(map(repr, self.kinds[name])) if name in self.kinds else "lapix.objects[%r]" % name

    def control(self, name, kind=None):
        name = self._one_of(name, self.controls, "a %s" % (kind or "button"))
        if kind and self.controls[name] != kind:
            raise EventError("%s is a %s, not a %s" % (name, self.controls[name], kind))
        return name

    def menu(self, name): return self._one_of(name, self.menus, "a menu")

    def row(self, menu, words):
        menu = self.menu(menu)
        if self.menus[menu]:
            self._one_of(words, [row for row in self.menus[menu].get("rows", []) if isinstance(row, str)], "a row")
        return menu, words

    def value(self, name): return self._one_of(name, self.values, "a value")
    def group(self, name): return self._one_of(name, self.groups, "a group")
    def textbox(self, name): return self._one_of(name, self.texts, "a text")
    def material(self, name): return self._one_of(name, self.materials, "a material")
    def key(self, name): return self._one_of(str(name).lower(), None if self.keys is None or len(str(name)) == 1 else self.keys, "a key")
    def button(self, name): return self._one_of(name, self.buttons, "a button")
    def level(self, name): return self._one_of(name_of(name), self.levels, "a level")
    def sound(self, name): return self._one_of(name_of(name), self.sounds, "a sound")

    @staticmethod
    def called(name): return "do_" + _word(name)

    @staticmethod
    def python(code, how):
        try:
            ast.parse(str(code), mode=how)
        except SyntaxError as problem:
            raise EventError("Python doesn't understand %r: %s" % (code, problem.msg)) from None
        return str(code).strip() or "pass"

    def write(self):
        """(the Python, [the number of the event for each line])"""
        parts, calls, mistakes = [], {name: [] for name, group in self.groups.items() if group.get("called")}, []
        owned = {}                                                              # Groups that belong to a thing: where their function goes, and their events
        for number, event, inside in numbered(self.data["events"]):
            if "note" in event or event.get("off") or any(group.get("off") for group in inside):
                continue
            around = [*inside, event] if "group" in event else inside
            waits = next((group for group in reversed(around) if group.get("called")), None)
            of = next((group for group in reversed(around) if group.get("of")), None)
            if "group" in event:
                if event.get("called") and event.get("of") or waits and of:
                    mistakes.append((number, "a group that belongs to a thing can't be one that waits, or be inside one"))
                elif event.get("of"):
                    owned[event["group"]] = []
                    parts.append((number, event["group"]))
                continue
            switched = [group["group"] for group in inside if group is not waits]
            try:
                first = ["if not %s:" % (" and ".join("groups[%r]" % name for name in switched) if len(switched) == 1 else "(%s)" % " and ".join("groups[%r]" % name for name in switched)), "    return"] if switched else []
                name, thing, takes = "event_%d" % number, of and self.thing(of["of"]), waits.get("takes", []) if waits else []
                one = Event(self, number, takes, thing)
                lines = one.write(event, name, ", ".join(["loop", *takes]) if waits else one.one(thing) if of else "", first)
            except EventError as problem:
                mistakes.append((number, problem.args[0]))
                continue
            if waits:
                calls[waits["group"]].append(name)
            elif of:
                owned[of["group"]].append((name, one.one(thing), thing))
            parts.append((number, ["", "", *([] if waits or of else ["@lapix.every_frame"]), *lines]))
        for n, (number, group) in enumerate(parts):
            if isinstance(group, str):                                          # In the place of the group, so that the order of the events stays
                mine = owned[group]
                parts[n] = (number, ["", "", "@lapix.every_frame", "def each_%s():" % _word(group), *(["    for %s in %s:" % (mine[0][1], self.all(mine[0][2]))] if mine else ["    pass"]),
                                     *(line for name, one, _ in mine for line in ("        if %s.exists:" % one, "            %s(%s)" % (name, one)))])
        for name, inside in calls.items():
            given = ", ".join(["loop", *self.groups[name].get("takes", [])])
            parts.append((0, ["", "", "def %s(%s):" % (self.called(name), given), *(["    %s(%s)" % (one, given) for one in inside] or ["    pass"])]))
        for name, menu in self.data["menus"].items():
            rows = []
            for row in menu.get("rows", []):
                if isinstance(row, str):
                    rows.append(repr(row))
                else:                                                           # A bar for a value
                    rows.append("(%r, globals(), %r, range(%d, %d))" % (row.get("words", ""), self.value(row.get("value", "")), int(row.get("from", 0)), int(row.get("to", 10)) + 1))
            parts.append((0, ["", "", "@lapix.at_start", "def menu_%s():" % _word(name), "    lapix._start_menu(%r, %r, [%s], %r)" % (name, menu.get("title", name), ", ".join(rows), bool(menu.get("escape", True)))]))
        head = ["import lapix", *("import " + name for name in sorted(self.imports))]
        head += ["", *("%s = %r" % one for one in self.values.items())] if self.values else []
        head += ["", "groups = %r" % {name: not group.get("starts off") for name, group in self.groups.items()}] if self.groups else []
        lines, numbers = list(head), [0] * len(head)
        for number, more in parts:
            lines += more
            numbers += [number] * len(more)
        return "\n".join(lines) + "\n", numbers, mistakes


def name_of(path):
    """levels/cellar.frame3d and sounds/bell.ogg are called cellar and bell in a game."""
    return os.path.splitext(os.path.basename(str(path)))[0]


def uses(data, field):
    """What the events name in fields of this kind, such as all sounds."""
    found = {}
    for _, event, _ in numbered(data["events"]):
        for key, known, word in (("if", CONDITIONS, "is"), ("do", ACTIONS, "do")):
            for one in event.get(key, ()):
                for name, (kind, usual) in known.get(one.get(word), ("", "", {}))[2].items():
                    if kind == field and one.get(name, usual):
                        found[one.get(name, usual)] = None
    return list(found)


def add(world, file):
    """The events of a file become rules of this world's game."""
    from . import check
    from .game import Python
    game, path, short = world.frame.project, assets.find(file), file.replace("\\", "/")
    data = load(path)
    there = lambda name: any(thing.name == name for one in game.worlds for thing in one.things)
    for name, how in data["texts"].items():
        if not there(name):
            world.add_textbox(name, *how)
    for name, how in data["controls"].items():
        if not there(name):
            kind = how.get("kind", "button")
            more = {"button": {"words": how.get("words", name)}, "field": {key: how[key] for key in ("hint", "value", "most") if key in how}, "list": {"rows": how.get("rows", [])}}.get(kind)
            if more is None:
                raise EventError("%s: there is no kind %r of control" % (name, kind), file=short)
            x, y, width, height = how.get("at", (110, 100, 100, 24))
            getattr(world, "add_" + kind)(name, **more, x=x, y=y, width=width, height=height, shown=how.get("shown", True))
    for name, how in data["menus"].items():
        if not there(name):
            world.add_menu(name, *how.get("at", (90, 60, 140, 96)))
    for sound in uses(data, "sound"):
        if name_of(sound) not in game.sounds:
            if not os.path.isfile(assets.find(sound)):
                raise EventError("there is no sound %s" % sound, file=short)
            game.add_sound(sound)
    for level in uses(data, "level"):
        if level.endswith(".frame3d") and name_of(level) not in [frame.name for frame in game.frames]:
            game.open_frame(level)
    things = [thing.name for one in game.worlds for thing in one.things]
    lines = [line for one in game.worlds for line in one._panels]
    texts = [name for line in lines for name in re.findall(r"^lapix\._start_text\('(.+?)', 'text'", line)]
    menus = [name for line in lines for name in re.findall(r"^lapix\._start_text\('(.+?)', 'menu'", line)]
    controls = dict(found for line in lines for found in re.findall(r"^lapix\._start_control\('(.+?)', '(\w+)'", line))
    try:
        rules = Rules(data, things, {name for one in game.worlds for name in one.materials}, [frame.name for frame in game.frames], set(game.sounds), check.keys(), check.pad_buttons(), texts, controls, menus)
        script, numbers, mistakes = rules.write()
    except EventError as problem:
        raise EventError(problem.args[0], problem.number, short) from None
    if mistakes:
        raise EventError(mistakes[0][1], mistakes[0][0], short)
    made = Python(short, script, (1, short), lambda line: ("%s, event" % short, numbers[line - 1] if 0 < line <= len(numbers) else 0))
    world.frame.scripts.append((made, script, (1, short)))
    world.frame.objects.append(made)
    return made

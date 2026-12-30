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

from . import assets, events_more

OPERATORS = {"=": "==", "≠": "!=", "<": "<", "≤": "<=", ">": ">", "≥": ">="}
PLACES = {"x": 0, "y": 1, "z": 2}
PARTS = ("x", "y", "z", "yaw", "pitch", "roll")                       # What every thing has. Any other name is a value of its own
COLOURS = {"", "white", "gold", "grey", "red", "green", "blue"}      # {gold} in a text box is a colour
RESERVED = {"lapix", "math", "random", "time", "count", "picked", "typed", "chosen", "row", "distance", "loop", "groups", "level"} | set(keyword.kwlist) | {"abs", "again", "ran", "as_number", "merged", "true_parts", "pi", "min", "max", "round", "int", "str", "len", "range", "float", "bool", "list", "dict", "set", "any", "all", "sum", "print", "sorted"}
WAYS = {"to the right": (1, 0, 0), "to the left": (-1, 0, 0), "up": (0, 1, 0), "down": (0, -1, 0), "away": (0, 0, 1), "closer": (0, 0, -1)}

# What can be chosen: name -> (whose menu / submenu / entry, words, {field: (kind, usual)}). The words say it as a sentence, with the fields in {}.
# The names stay as they are: they stand in the files. "Object" is every thing in the world, each with a menu of its own
PLACE = {"x": ("number", "0"), "y": ("number", "10"), "z": ("number", "0")}
THING, TO, LIMIT = {"thing": ("thing", "")}, {"to": ("someone", "Player")}, ("once", "one time", "restrict", "repeat")
CONDITIONS = {
    "always": ("Special/Always", "Always", {}),
    "never": ("Special/Never", "Never", {}),
    "chance": ("Special/X chances out of 100 at random", "{percent} chances out of 100 at random", {"percent": ("number", "50")}),
    "value": ("Special/Compare to a global value", "{value} {how} {number}", {"value": ("value", ""), "how": ("compare", "="), "number": ("any", "0")}),
    "string": ("Special/Compare to a global string", "{value} = {words}", {"value": ("value", ""), "words": ("words", "")}),
    "compare": ("Special/Compare two general values", "{number} {how} {other}", {"number": ("any", "0"), "how": ("compare", "="), "other": ("any", "0")}),
    "else": ("Special/Else", "Else", {}),
    "one time": ("Special/Limit conditions/Run this event once", "Run this event once", {}),
    "once": ("Special/Limit conditions/Only one action when event loops", "Only one action when event loops", {}),
    "restrict": ("Special/Limit conditions/Restrict actions", "Restrict actions for {seconds} seconds", {"seconds": ("number", "1")}),
    "group on": ("Special/Group of events/Check for activation", "Group {group} is activated", {"group": ("group", "")}),
    "on loop": ("Special/On loop", "On loop {loop}", {"loop": ("loop", "")}),
    "python": ("Special/Python", "Python: {code}", {"code": ("code", "True")}),
    "frame starts": ("Storyboard/Start of frame", "Start of frame", {}),
    "start": ("Storyboard/Start of application", "Start of application", {}),
    "enters": ("Storyboard/Start of a certain frame", "Start of frame {level}", {"level": ("level", "")}),
    "in level": ("Storyboard/Compare the current frame", "Current frame is {level}", {"level": ("level", "")}),
    "every": ("Timer/Every", "Every {seconds} seconds", {"seconds": ("number", "1")}),
    "after": ("Timer/Is the timer equal to a certain value?", "Timer equals {seconds} seconds", {"seconds": ("number", "3")}),
    "timer less": ("Timer/Is the timer less than a certain value?", "Timer is less than {seconds} seconds", {"seconds": ("number", "3")}),
    "timer greater": ("Timer/Is the timer greater than a certain value?", "Timer is greater than {seconds} seconds", {"seconds": ("number", "3")}),
    "pressed": ("Keyboard/The keyboard/Upon pressing a key", "Upon pressing {key}", {"key": ("key", "e")}),
    "held": ("Keyboard/The keyboard/Repeat while key is pressed", "Repeat while {key} is pressed", {"key": ("key", "space")}),
    "clicked": ("Keyboard/The mouse/Check for mouse pointer over an object", "Mouse pointer is over {thing}", THING),
    "click": ("Keyboard/The mouse/User clicks", "User clicks with {button} button", {"button": ("mouse", "left")}),
    "clicks on": ("Keyboard/The mouse/User clicks on an object", "User clicks with {button} button on {thing}", {"button": ("mouse", "left"), **THING}),
    "pad pressed": ("Player/Gamepad/Upon pressing a button", "Upon pressing {button} on a gamepad", {"button": ("pad", "a")}),
    "pad held": ("Player/Gamepad/Repeat while button is pressed", "Repeat while {button} is pressed on a gamepad", {"button": ("pad", "a")}),
    "on ground": ("Player/Collisions/Is on the ground?", "Player is on the ground", {}),
    "stands on": ("Player/Collisions/Is standing on an object?", "Player is standing on {thing}", THING),
    "looked at": ("Player/Direction/Is looking at an object?", "Player is looking at {thing} closer than {far}", {**THING, "far": ("number", "30")}),
    "player place": ("Player/Position/Compare position to a value", "{part} of Player {how} {number}", {"part": ("part", "y"), "how": ("compare", "<"), "number": ("number", "-50")}),
    "collides": ("Object/Collisions/Another object", "Collision between {thing} and {to}", {**THING, **TO}),
    "touches": ("Object/Collisions/Overlapping another object", "{thing} is overlapping {to}", {**THING, **TO}),
    "gliding": ("Object/Movement/Is moving to a position?", "{thing} is moving to a position", THING),
    "near": ("Object/Position/Compare distance to another object", "{thing} is closer than {far} to {to}", {**THING, "far": ("number", "10"), **TO}),
    "place": ("Object/Position/Compare position or angle to a value", "{part} of {thing} {how} {number}", {**THING, "part": ("part", "y"), "how": ("compare", "<"), "number": ("number", "0")}),
    "random one": ("Object/Pick or count/Pick at random", "Pick {thing} at random", THING),
    "closest": ("Object/Pick or count/Pick closest", "Pick {thing} closest to {to}", {**THING, **TO}),
    "count": ("Object/Pick or count/Compare to the number of objects", "Number of {thing} {how} {number}", {**THING, "how": ("compare", "="), "number": ("number", "0")}),
    "visible": ("Object/Visibility/Is visible?", "{thing} is visible", THING),
    "own": ("Object/Compare to one of the alterable values", "{value} of {thing} {how} {number}", {**THING, "value": ("own", "health"), "how": ("compare", "≤"), "number": ("number", "0")}),
    "own string": ("Object/Compare to one of the alterable strings", "{value} of {thing} = {words}", {**THING, "value": ("own", "title"), "words": ("words", "")}),
    "flag": ("Object/Flags/Is a flag on?", "Flag {value} of {thing} is on", {**THING, "value": ("own", "awake")}),
    "says": ("Text/Is still writing?", "{text} is still writing", {"text": ("textbox", "")}),
    "button": ("Button/Button clicked?", "Button {control} clicked", {"control": ("button", "")}),
    "entered": ("Field/Is Enter pressed?", "Enter pressed in {control}", {"control": ("field", "")}),
    "listed": ("List/Has a line been selected?", "Line selected in {control}", {"control": ("list", "")}),
    "shown": ("Control/Is visible?", "{control} is visible", {"control": ("control", "")}),
    "picked": ("Menu/Has an option been selected?", "Option {row} of {menu} selected", {"menu": ("menu", ""), "row": ("row", "")}),
    "menu open": ("Menu/Is open?", "{menu} is open", {"menu": ("menu", "")}),
}
ACTIONS = {
    "set": ("Special/Change a global value/Set", "Set {value} to {number}", {"value": ("value", ""), "number": ("any", "0")}),
    "add": ("Special/Change a global value/Add to", "Add {number} to {value}", {"value": ("value", ""), "number": ("number", "1")}),
    "subtract": ("Special/Change a global value/Subtract from", "Subtract {number} from {value}", {"value": ("value", ""), "number": ("number", "1")}),
    "set string": ("Special/Set global string", "Set {value} to {words}", {"value": ("value", ""), "words": ("words", "")}),
    "group on": ("Special/Group of events/Activate", "Activate group {group}", {"group": ("group", "")}),
    "group off": ("Special/Group of events/Deactivate", "Deactivate group {group}", {"group": ("group", "")}),
    "run": ("Special/Fast loops/Start loop", "Start loop {group} {number} times", {"group": ("loop", ""), "number": ("number", "1")}),
    "python": ("Special/Python", "Python: {code}", {"code": ("code", "pass")}),
    "sound": ("Sound/Play sample", "Play sample {sound}", {"sound": ("sound", "")}),
    "loop": ("Sound/Play and loop sample", "Play and loop sample {sound}", {"sound": ("sound", "")}),
    "sound at": ("Sound/Play sample at an object", "Play sample {sound} at {to}", {"sound": ("sound", ""), "to": ("someone", "")}),
    "silence": ("Sound/Stop a specific sample", "Stop sample {sound}", {"sound": ("sound", "")}),
    "next frame": ("Storyboard/Next frame", "Next frame", {}),
    "previous frame": ("Storyboard/Previous frame", "Previous frame", {}),
    "level": ("Storyboard/Jump to frame", "Jump to frame {level}, fade {fade} seconds", {"level": ("level", ""), "fade": ("number", "0")}),
    "restart": ("Storyboard/Restart the current frame", "Restart the current frame", {}),
    "quit": ("Storyboard/End the application", "End the application", {}),
    "fade out": ("Storyboard/Transitions/Fade out", "Fade out in {seconds} seconds to {colour}", {"seconds": ("number", "1"), "colour": ("colour", "#000000")}),
    "fade in": ("Storyboard/Transitions/Fade in", "Fade in in {seconds} seconds", {"seconds": ("number", "1")}),
    "save": ("Storyboard/Global values/Save", "Save the global values", {}),
    "load": ("Storyboard/Global values/Load", "Load the global values", {}),
    "wait": ("Timer/Wait", "Wait {seconds} seconds", {"seconds": ("number", "1")}),
    "create": ("Create/Create object", "Create {thing} at ({x}, {y}, {z})", {**THING, **PLACE}),
    "create at": ("Create/Create object at another object", "Create {thing} at {to}", {**THING, **TO}),
    "put player": ("Player/Position/Select position", "Set position at ({x}, {y}, {z})", {**PLACE, "y": ("number", "14")}),
    "player speed": ("Player/Movement/Set speed", "Set speed to {number}", {"number": ("number", "40")}),
    "player jump": ("Player/Movement/Set jump strength", "Set jump strength to {number}", {"number": ("number", "60")}),
    "freeze": ("Player/Player control/Ignore control", "Ignore control of player {player}", {"player": ("player", "1")}),
    "unfreeze": ("Player/Player control/Restore control", "Restore control of player {player}", {"player": ("player", "1")}),
    "halt": ("Object/Movement/Stop", "{thing}: Stop", THING),
    "glide": ("Object/Movement/Move to a position", "{thing}: Move to ({x}, {y}, {z}) with speed {speed}", {**THING, **PLACE, "speed": ("number", "20")}),
    "glide to": ("Object/Movement/Move to another object", "{thing}: Move to {to} with speed {speed}", {**THING, **TO, "speed": ("number", "20")}),
    "move": ("Object/Movement/Move in a direction", "{thing}: Move {way} by {speed} per second", {**THING, "way": ("way", "up"), "speed": ("number", "10")}),
    "forward": ("Object/Movement/Move forward", "{thing}: Move forward by {speed} per second", {**THING, "speed": ("number", "10")}),
    "push": ("Object/Movement/Physics/Apply impulse", "{thing}: Apply impulse {way} of {speed}", {**THING, "way": ("way", "up"), "speed": ("number", "30")}),
    "throw": ("Object/Movement/Physics/Launch where the player looks", "{thing}: Launch where Player looks with speed {speed}", {**THING, "speed": ("number", "60")}),
    "hold": ("Object/Movement/Attach to the player", "{thing}: Attach to Player", THING),
    "let go": ("Object/Movement/Detach", "{thing}: Detach", THING),
    "put": ("Object/Position/Select position", "{thing}: Set position at ({x}, {y}, {z})", {**THING, **PLACE}),
    "put at": ("Object/Position/Select position of another object", "{thing}: Set position at {to}", {**THING, **TO}),
    "set part": ("Object/Position/Set a coordinate or angle", "{thing}: Set {part} to {number}", {**THING, "part": ("part", "y"), "number": ("number", "0")}),
    "face": ("Object/Direction/Look in the direction of", "{thing}: Look in the direction of {to}", {**THING, **TO}),
    "turn": ("Object/Direction/Rotate", "{thing}: Rotate by {speed} degrees per second", {**THING, "speed": ("number", "90")}),
    "frames": ("Object/Animation/Play frames", "{thing}: Play animation frames {first} to {last}", {**THING, "first": ("number", "0"), "last": ("number", "20")}),
    "hide": ("Object/Visibility/Make object invisible", "{thing}: Make invisible", THING),
    "show": ("Object/Visibility/Make object reappear", "{thing}: Make reappear", THING),
    "paint": ("Object/Effect/Set material", "{thing}: Set material to {material}", {**THING, "material": ("material", "")}),
    "burst": ("Object/Effect/Emit particles", "{thing}: Emit {number} particles", {**THING, "number": ("number", "40")}),
    "light": ("Object/Effect/Set light colour", "{thing}: Set light colour to {colour}", {**THING, "colour": ("colour", "#ffd0a0")}),
    "reach": ("Object/Effect/Set light reach", "{thing}: Set light reach to {number}", {**THING, "number": ("number", "200")}),
    "set own": ("Object/Alterable values/Set", "{thing}: Set {value} to {number}", {**THING, "value": ("own", "health"), "number": ("any", "0")}),
    "add own": ("Object/Alterable values/Add to", "{thing}: Add {number} to {value}", {**THING, "value": ("own", "health"), "number": ("number", "1")}),
    "subtract own": ("Object/Alterable values/Subtract from", "{thing}: Subtract {number} from {value}", {**THING, "value": ("own", "health"), "number": ("number", "1")}),
    "set own string": ("Object/Alterable strings/Set", "{thing}: Set {value} to {words}", {**THING, "value": ("own", "title"), "words": ("words", "")}),
    "flag on": ("Object/Flags/Set on", "{thing}: Set flag {value} on", {**THING, "value": ("own", "awake")}),
    "flag off": ("Object/Flags/Set off", "{thing}: Set flag {value} off", {**THING, "value": ("own", "awake")}),
    "toggle": ("Object/Flags/Toggle", "{thing}: Toggle flag {value}", {**THING, "value": ("own", "awake")}),
    "size": ("Object/Scale/Multiply scale", "{thing}: Multiply scale by {number}", {**THING, "number": ("number", "2")}),
    "destroy": ("Object/Destroy", "{thing}: Destroy", THING),
    "write": ("Text/Set text", "{text}: Set text to {words}", {"text": ("textbox", ""), "words": ("words", "")}),
    "say": ("Text/Set text, letter by letter", "{text}: Write {words} letter by letter", {"text": ("textbox", ""), "words": ("words", "")}),
    "clear": ("Text/Clear", "{text}: Clear", {"text": ("textbox", "")}),
    "words": ("Button/Change text", "{control}: Change text to {words}", {"control": ("button", ""), "words": ("words", "Play")}),
    "fill": ("Field/Set text", "{control}: Set text to {words}", {"control": ("field", ""), "words": ("words", "")}),
    "add row": ("List/Add line", "{control}: Add line {words}", {"control": ("list", ""), "words": ("words", "")}),
    "clear list": ("List/Reset", "{control}: Reset", {"control": ("list", "")}),
    "show control": ("Control/Make visible", "{control}: Make visible", {"control": ("control", "")}),
    "hide control": ("Control/Make invisible", "{control}: Make invisible", {"control": ("control", "")}),
    "open menu": ("Menu/Open", "{menu}: Open", {"menu": ("menu", "")}),
    "close menu": ("Menu/Close", "{menu}: Close", {"menu": ("menu", "")}),
}
# Between the conditions of an event: one of the parts is enough. After "or" only objects that a true part picked are meant, and after "or logical" all of an
# object that no true part picked
OR = "or", "or logical"

CONDITIONS.update({
    "frame ends": ("Storyboard/End of frame", "End of frame", {}),
    "answer right": ("Menu/Is the answer correct?", "Answer to {menu} is correct", {"menu": ("menu", "")}),
    "answer wrong": ("Menu/Is the answer false?", "Answer to {menu} is false", {"menu": ("menu", "")}),
    "game ends": ("Storyboard/End of application", "End of application", {}),
    "on each": ("Object/Loops/On each one of a loop", "On each {thing} of loop {loop}", {**THING, "loop": ("loop", "")}),
    **{kind: how[:3] for kind, how in events_more.CONDITIONS.items()}})
ACTIONS.update({"each": ("Object/Loops/Start loop for each one", "{thing}: Start loop {group} for each one", {**THING, "group": ("loop", "")}), **{kind: how[:3] for kind, how in events_more.ACTIONS.items()}})
AXES, JOINTS, CONTROL_WAYS = ("X", "Y", "Z"), ("fixed", "hinge", "rope", "spring"), ("forward", "back", "left", "right", "jump")
CONTROLS = {"button": "Button", "field": "Field", "list": "List", "check": "Check", "radio": "Radio", "combo": "Combo", "counter": "Counter", "best": "Best", "picture": "Picture"}


class EventError(ValueError):
    """A mistake in an event list."""

    def __init__(self, message, number=0, file=""):
        super().__init__(message)
        self.number, self.file = number, file

    def __str__(self):
        return "%s%s" % ("%s, event %d: " % (self.file, self.number) if self.number else self.file and self.file + ": ", self.args[0])


# --- The file ------------------------------------------------------------------

SECTIONS = "values", "texts", "controls", "menus", "kinds", "arrays", "paragraphs", "styles"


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
            if event.get("children"):
                rest = {key: value for key, value in event.items() if key != "children"}
                made.append("%s%s, \"children\": %s}" % (" " * deep, line(rest)[:-1], rows(event["children"], deep + 1)))
            elif "group" in event:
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
        if event.get("children"):
            yield from numbered(event["children"], inside, count)


def offspring(events):
    """The child events of all these, by their id(): they are written with their parents."""
    found = set()
    for event in events:
        found |= {id(child) for child in event.get("children", ())} | offspring(event.get("children", ())) | offspring(event.get("events", ()))
    return found


# --- Calculations ----------------------------------------------------------------

FUNCTIONS = {"random": 2, "count": 1, "picked": 1, "typed": 1, "chosen": 1, "row": 1, "distance": 2, "abs": 1, "min": None, "max": None, "round": None, "int": 1, "sin": 1, "cos": 1, "sqrt": 1,
             "tan": 1, "asin": 1, "acos": 1, "atan2": 2, "floor": 1, "ceil": 1, "exp": 1, "log": 1, "text": 1, "number": 1, "left": 2, "right": 2, "mid": 3, "length": 1, "upper": 1, "lower": 1}
TEXTS = {"text": "lapix.as_text(%s)", "number": "as_number(%s)", "left": "(%s)[:int(%s)]", "mid": "(%s)[int(%s):][:int(%s)]", "right": "(%s)[::-1][:int(%s)][::-1]", "length": "len(%s)", "upper": "(%s).upper()", "lower": "(%s).lower()"}
ALLOWED = (ast.BinOp, ast.UnaryOp, ast.Compare, ast.BoolOp, ast.IfExp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.USub, ast.UAdd, ast.Not, ast.And, ast.Or,
           ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Load)

FUNCTIONS.update({name: many for name, (many, _) in events_more.FUNCTIONS.items()})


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
            return self.made("lapix.frame_time()")
        if node.id == "pi":
            return self.made("math.pi")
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
        if name in events_more.FUNCTIONS:
            return self.more(name, node.args)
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
        if name in ("sin", "cos", "tan"):
            return self.made("math.%s(math.radians(%s))" % (name, given[0]))
        if name in ("asin", "acos", "atan2"):                                   # In degrees, like all angles
            return self.made("math.degrees(math.%s(%s))" % (name, ", ".join(given)))
        if name in TEXTS:
            self.rules.reads_numbers |= name == "number"
            return self.made(TEXTS[name] % tuple(given))
        return self.made("%s(%s)" % ("math." + name if name in ("sqrt", "floor", "ceil", "exp", "log") else name, ", ".join(given)))

    def more(self, name, given):
        """What events_more.py has."""
        code, kind, parts = events_more.FUNCTIONS[name][1], events_more.NAMED.get(name), []
        if not given and FUNCTIONS[name] != 0:
            raise EventError("%s() needs a name" % name)
        for number, one in enumerate(given):
            if number or not kind:
                parts.append(ast.unparse(self.visit(one)))
                continue
            called = one.value if isinstance(one, ast.Constant) else getattr(one, "id", "")
            parts.append(self.event.first(called) if kind == "one" else self.event.given(kind, called))
        return self.made(code.format(*parts, rest=", ".join(parts[1:]), **self.rules.numbers_of_frames()))

    def made(self, code):
        if "math." in code:
            self.rules.imports.add("math")
        return ast.parse(code, mode="eval").body


def elses(events, numbers):
    """For events that begin with Else: ({id of the event: the number of the one before it}, {id of the one before it: its number})"""
    after, watched, before = {}, {}, None
    for event in events:
        for inside in event.get("events", ()), event.get("children", ()):
            more = elses(inside, numbers)
            after.update(more[0])
            watched.update(more[1])
        if "note" in event or "group" in event:
            continue
        if event.get("if") and event["if"][0].get("is") == "else" and before is not None and not event.get("off"):
            after[id(event)], watched[id(before)] = numbers[id(before)], numbers[id(before)]
        if not event.get("off"):
            before = event
    return after, watched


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
        self.lines, self.deep, self.picked, self.current, self.ending, self.changes, self.waits, self.asked, self.parts = [], 1, {}, {}, [], set(), [], 0, False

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
            if part in ("score", "lives"):
                return "lapix.players[1]." + part
            raise EventError("the player has no %s" % part)
        if name.lower() == "player" and part in ("score", "lives"):
            return "lapix.players[1]." + part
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

    def given(self, kind, value):
        """What stands in a field, as Python."""
        if kind in ("number", "any"):
            return self.number_(value)
        if kind == "words":
            return self.words(value)
        if kind == "font file":                                             # Empty: the pixel font
            return repr(value)
        if kind == "switch":
            return str(value == "on")
        if kind == "player":
            return str(value) if str(value) in "1234" and value else self.wrong("there are the players 1 to 4")
        if kind == "compare":
            return OPERATORS.get(value) or self.wrong("there is no comparison %r" % value)
        if kind == "colour":
            return repr(self.colour(value))
        if kind in ("counter", "best"):
            return "lapix.counter(%r)" % self.rules.control(value, kind)
        if kind in ("button", "field", "list", "check", "radio", "combo", "picture", "control"):
            return "lapix.button(%r)" % self.rules.control(value, None if kind == "control" else kind)
        if kind == "array":
            return "lapix.array(%r)" % self.rules._one_of(value, self.rules.data["arrays"], "an array")
        if kind in ("thing", "someone"):
            return self.first(value)
        if kind == "axis":
            return str(AXES.index(value)) if value in AXES else self.wrong("there is no axis %r" % value)
        known = {"textbox": self.rules.textbox, "sound": self.rules.sound, "material": self.rules.material, "key": self.rules.key, "group": self.rules.group, "thing name": self.rules.thing,
                 "loop": lambda name: self.rules._one_of(name, self.rules.groups, "a loop")}.get(kind)
        return repr(known(value) if known else value if value else self.wrong("choose %s" % kind))

    def coded(self, code, about, given, one=None):
        """A line of events_more.py with its fields filled in."""
        parts = {name: self.given(kind, given[name]) for name, (kind, _) in about.items() if "{%s}" % name in code}
        parts = {name: self.bracket(part) if about[name][0] in ("number", "any") else part for name, part in parts.items()}
        return re.sub(r"\{(\w+)\}", lambda found: {**parts, "one": one or "", "name": repr("%sevent %d.%d" % (self.rules.own, self.number, self.asked)), "groups": self.rules.groups_name, **self.rules.numbers_of_frames()}[found[1]], code)

    # -- Conditions
    def test(self, condition):
        """(thing, code): thing is what it picks, or None."""
        kind, get = condition.get("is"), condition.get
        if kind not in CONDITIONS:
            raise EventError("there is no condition %r" % kind)
        given = {name: get(name, usual) for name, (_, usual) in CONDITIONS[kind][2].items()}
        thing = self.rules.thing(given["thing"]) if "thing" in given else None
        if thing and kind not in WHOLE:
            self.current[thing] = self.one(thing)
        try:
            return thing if kind not in WHOLE else None, self.question(kind, given, thing)
        finally:
            self.current.pop(thing, None)

    def question(self, kind, given, thing):
        number, one = self.number_, thing and self.one(thing)
        how = lambda: OPERATORS.get(given["how"]) or self.wrong("there is no comparison %r" % given["how"])
        name = "%sevent %d" % (self.rules.own, self.number)
        self.asked += 1
        if kind in events_more.CONDITIONS and events_more.CONDITIONS[kind][3]:
            return self.coded(events_more.CONDITIONS[kind][3], CONDITIONS[kind][2], given, one)
        if kind in ("count in zone", "none in zone"):
            many = "sum(one.is_in(%s) for one in %s)" % (", ".join(number(given[part]) for part in ("x", "y", "z", "width", "height", "depth")), self.rules.all(thing))
            return "%s %s" % (many, "== 0" if kind == "none in zone" else "%s %s" % (how(), number(given["number"])))
        if kind == "all gone":
            return "lapix.all_gone(%r, len(%s))" % ("%s.%d" % (name, self.asked), self.rules.all(thing))
        if kind == "on each":
            return "lapix.each_one is not None and %s.id == lapix.each_one.id" % one
        if kind in ("answer right", "answer wrong"):
            menu = self.rules.menu(given["menu"])
            right = (self.rules.menus[menu] or {}).get("correct", "")
            return "lapix.menu(%r).picked == %r" % (menu, right) if kind == "answer right" else "lapix.menu(%r).picked not in (None, %r)" % (menu, right)
        if kind in ("frame ends", "game ends"):                              # Its event only runs then
            return "True"
        mark = lambda text: "%r %% %s.id" % (text + " %d", self.one(self.of)) if self.of else repr(text)            # Each thing has a clock of its own
        if kind == "start":
            return "lapix.just_started()"
        if kind == "always":
            return "True"
        if kind == "every":
            return "lapix.every(%s, %s)" % (number(given["seconds"]), mark("%s.%d" % (name, self.asked)))
        if kind == "after":
            return "lapix.frame_time() >= %s and lapix.begins(%s)" % (number(given["seconds"]), mark("%s.%d" % (name, self.asked)))
        if kind == "on loop":                                               # Its events only run when the loop asks
            return "True"
        if kind == "string":
            return "%s == %s" % (self.rules.value(given["value"]), self.words(given["words"]))
        if kind == "own string":
            return "%s == %s" % (self.own(one, thing, given["value"]), self.words(given["words"]))
        if kind == "flag":
            return "bool(%s)" % self.own(one, thing, given["value"])
        if kind == "never":
            return "False"
        if kind == "once":
            return "lapix.begins(%s)" % mark("%s.%d" % (name, self.asked) if self.parts else name)
        if kind in ("one time", "restrict"):
            self.rules.restricts = True
            return "again(%s, %s)" % (mark("%s.%d" % (name, self.asked)), number(given["seconds"]) if kind == "restrict" else "float('inf')")
        if kind in ("timer less", "timer greater"):
            return "lapix.frame_time() %s %s" % ("<" if kind == "timer less" else ">", number(given["seconds"]))
        if kind == "frame starts":
            return "lapix.just_entered()"
        if kind == "chance":
            self.rules.imports.add("random")
            return "random.random() * 100 < %s" % number(given["percent"])
        if kind in ("pressed", "held"):
            return "lapix.key_%s(%r)" % ("pressed" if kind == "pressed" else "down", self.rules.key(given["key"]))
        if kind in ("pad pressed", "pad held"):
            return "lapix.pad_%s(%r)" % ("pressed" if kind == "pad pressed" else "down", self.rules.button(given["button"]))
        if kind == "click":
            return "lapix.mouse_pressed(%r)" % given["button"]
        if kind == "collides":                                              # Each of them by itself, in the moment when it begins
            return "%s and lapix.begins(%r %% %s.id)" % (self.question("touches", given, thing), "%s.%d %%d" % (name, self.asked), one)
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
        if kind in ("clicked", "clicks on"):
            return ("lapix.mouse_pressed(%r) and " % given["button"] if kind == "clicks on" else "") + "getattr(getattr(lapix.under_mouse(), 'thing', None), 'id', None) == %s.id" % one
        if kind == "place":
            return "%s %s %s" % (self.part_of(thing, self.part(given["part"])), how(), number(given["number"]))
        if kind == "own":
            return "%s %s %s" % (self.own(one, thing, given["value"]), how(), number(given["number"]))
        if kind in ("visible", "gliding"):
            return "%s.%s" % (one, kind)
        if kind in ("random one", "closest"):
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
            return "%s[%r]" % (self.rules.groups_name, self.rules.group(given["group"]))
        if kind == "python":
            return self.rules.python(given["code"], "eval")

    @staticmethod
    def wrong(message): raise EventError(message)
    def part(self, part): return part if part in PARTS else self.wrong("%r isn't one of %s" % (part, ", ".join(PARTS)))

    def either(self, event):
        """Conditions with OR between them: each part is a function that gives what it picked, or None."""
        parts, kind = [[]], "or"
        for condition in event["if"]:
            if condition.get("is") in OR:
                kind = condition["is"] if len(parts) == 1 else kind
                parts.append([])
            else:
                parts[-1].append(condition)
        if not all(parts):
            raise EventError("there is nothing on one side of OR")
        self.parts, before, known = True, dict(self.picked), []
        for number, conditions in enumerate(parts, 1):
            self.picked = dict(before)
            self.say("def part_%d():" % number)
            self.deep += 1
            self.ask_all({"if": conditions})
            self.say("return {%s}" % ", ".join("%r: %s" % (thing, many) for thing, many in self.picked.items()))
            self.deep -= 1
            known += [thing for thing in self.picked if thing not in known]
        self.say("true_parts = [part for part in (%s) if part is not None]" % ", ".join("part_%d()" % (n + 1) for n in range(len(parts))))
        self.unless("true_parts")
        self.picked, self.rules.merges = before, True
        for thing in known:
            many = self.many(thing)
            if kind == "or logical":
                self.say("%s = merged(true_parts, %r) if any(%r in part for part in true_parts) else %s" % (many, thing, thing, self.rules.all(thing)))
            else:
                self.say("%s = merged(true_parts, %r)" % (many, thing))
            self.picked[thing] = many

    def ask(self, event):
        """The conditions. An event with Else after it writes down that it happened."""
        rules, number, conditions = self.rules, self.rules.numbers.get(id(event)), event.get("if", [])
        before = rules.after.get(id(event))
        if any(one.get("is") == "else" for one in conditions[1:]) or before is None and conditions and conditions[0].get("is") == "else":
            raise EventError("Else is the first condition of an event, and the event before it is the one that is meant")
        if before is not None:
            say = "%s in %s" % (before, rules.ran_name)
            self.say("if %s:" % say)
            if id(event) in rules.watched:                              # Else, else: once one of them happened, none of the others does
                self.say("    %s.add(%s)" % (rules.ran_name, number))
            self.say("    return")
            event = {**event, "if": conditions[1:]}
        self.ask_all(event)
        if number is not None and number in rules.watched.values():
            self.say("%s.add(%s)" % (rules.ran_name, number))

    def ask_all(self, event):
        conditions = event.get("if", [])
        if any(condition.get("is") in OR for condition in conditions):
            return self.either(event)
        if event.get("any") and len(conditions) > 1:
            asked = []
            for condition in conditions:
                thing, code = self.test(condition)
                if condition.get("is") in (*LIMIT, "random one", "closest"):
                    raise EventError("%r can't be one of several where any is enough" % CONDITIONS[condition["is"]][1])
                code = "not (%s)" % code if condition.get("not") else code
                asked.append("any(%s for %s in %s)" % (code, self.one(thing), self.many(thing) if thing in self.picked else self.rules.all(thing)) if thing else code)
            return self.unless("(%s)" % " or ".join(asked))
        last = [one for one in conditions if one.get("is") in LIMIT]                # Only after all others are true
        for condition in [one for one in conditions if one.get("is") not in LIMIT] + last:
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
            elif condition["is"] == "closest":
                self.say("%s = sorted(%s, key=lambda one: one.distance_to(%s))[:1]" % (many, source, self.first(condition.get("to", "Player"))))
            else:
                self.say("%s = [%s for %s in %s if %s]" % (many, one, one, source, "not (%s)" % code if condition.get("not") else code))
            self.picked[thing] = many
            self.unless(many)
            # Both that touch are picked, not only the first
            other = condition.get("to", "Player")
            if condition["is"] in ("near", "touches", "collides") and not condition.get("not") and other.lower() != "player" and self.rules.thing(other) != thing:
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
        if kind in events_more.ACTIONS and events_more.ACTIONS[kind][3]:
            code, about = events_more.ACTIONS[kind][3], ACTIONS[kind][2]
            return each(thing, lambda one: self.coded(code, about, given, one)) if thing else say(self.coded(code, about, given))
        if kind in ("save frame", "load frame"):
            values = [name for name in self.rules.values]
            if kind == "save frame":
                return say("lapix.save_frame(%s, {%s})" % (self.words(given["words"]), ", ".join("%r: %s" % (name, name) for name in values)))
            self.changes |= set(values)
            say("kept = lapix.load_frame(%s) or {}" % self.words(given["words"]))
            for name in values:
                say("%s = kept.get(%r, %s)" % (name, name, name))
            return None
        if kind == "frame number":
            say("frames = %r" % list(self.rules.levels or ()))
            return say("lapix.go_to(frames[int(%s) - 1])" % number(given["number"]))
        if kind == "password":
            say("frames = %r" % self.rules.passwords)
            say("password = %s" % self.words(given["words"]))
            say("if password in frames:")
            return say("    lapix.go_to(frames[password])")
        if kind == "spread":
            value = given["value"]
            self.own("", thing, value)
            say("for number, one in enumerate(%s):" % (self.many(thing) if thing in self.picked else self.rules.all(thing)))
            return say("    one.%s = %s + number" % (value, self.bracket(number(given["number"]))))
        if kind == "each":
            loop = self.rules._one_of(given["group"], self.rules.groups, "a loop")
            say("for number, one in enumerate(list(%s), 1):" % (self.many(thing) if thing in self.picked else self.rules.all(thing)))
            say("    lapix.each_one = one")
            say("    %s(number)" % self.rules.called(loop))
            return say("lapix.each_one = None")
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
        elif kind in ("set own", "add own", "subtract own"):
            def own(one):
                now = self.own(one, thing, given["value"])
                return "%s.%s = %s" % (one, given["value"], number(given["number"]) if kind == "set own" else "%s %s %s" % (now, "+" if kind == "add own" else "-", self.bracket(number(given["number"]))))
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
        elif kind in ("add", "subtract"):
            self.changes.add(self.rules.value(given["value"]))
            say("%s %s %s" % (given["value"], "+=" if kind == "add" else "-=", number(given["number"])))
        elif kind == "set string":
            self.changes.add(self.rules.value(given["value"]))
            say("%s = %s" % (given["value"], self.words(given["words"])))
        elif kind == "set own string":
            self.own("", thing, given["value"])
            each(thing, lambda one: "%s.%s = %s" % (one, given["value"], self.words(given["words"])))
        elif kind in ("flag on", "flag off", "toggle"):
            self.own("", thing, given["value"])
            each(thing, lambda one: "%s.%s = %s" % (one, given["value"], "not " + self.own(one, thing, given["value"]) if kind == "toggle" else str(kind == "flag on")))
        elif kind == "restart":
            say("lapix.restart()")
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
                say({"sound": "lapix.play_sample(%r)", "loop": "lapix.play_sample(%r, times=0)", "silence": "lapix.change_sound(%r, 'stop')"}[kind] % self.rules.sound(given["sound"]))
        elif kind == "put player":
            say("lapix.player.position = (%s)" % place())
        elif kind in ("player speed", "player jump"):
            say("lapix.player.%s = %s" % (kind[7:], number(given["number"])))
        elif kind in ("freeze", "unfreeze"):
            who = self.given("player", given["player"])
            say("lapix.players[%s].ignored = %s" % (who, kind == "freeze"))
            if who == "1":
                say("if lapix.player:")
                say("    lapix.player.frozen = %s" % (kind == "freeze"))
        elif kind == "level":
            fade = number(given["fade"])
            say("lapix.go_to(%r%s)" % (self.rules.level(given["level"]), "" if fade == "0" else ", fade=" + fade))
        elif kind in ("next frame", "previous frame"):                      # After the last one the game ends
            say("frames = %r" % list(self.rules.levels or ()))
            say("if lapix.level in frames[%s]:" % (":-1" if kind == "next frame" else "1:"))
            say("    lapix.go_to(frames[frames.index(lapix.level) %s 1])" % ("+" if kind == "next frame" else "-"))
            if kind == "next frame":
                say("else:")
                say("    lapix.quit()")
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
            say("%s[%r] = %s" % (self.rules.groups_name, self.rules.group(given["group"]), kind == "group on"))
        elif kind == "run":
            name = self.rules._one_of(given["group"], self.rules.groups, "a loop")
            if not self.rules.groups[name].get("called"):
                raise EventError("the group %s runs by itself. Only one that waits can be done" % name)
            say("loop, last_loop = 1, int(%s)" % number(given["number"]))
            say("while loop <= last_loop:")
            takes = self.rules.groups[name].get("takes", [])
            values = action.get("with") or {}
            missing = [one for one in takes if one not in values]
            if missing:
                raise EventError("the group %s needs %s" % (name, " and ".join(missing)))
            say("    %s(%s)" % (self.rules.called(name), ", ".join(["loop", *(number(values[one]) for one in takes)])))
            say("    loop = lapix.next_loop(%r, loop)" % name)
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

    def children(self, event):
        """Events that only happen when this one does, with what it picked."""
        for number, child in enumerate(event.get("children", ()), 1):
            if child.get("off"):
                continue
            name, kept, ending = "child_%d_%d" % (self.deep, number), dict(self.picked), self.ending
            self.say("def %s(%s):" % (name, ", ".join("%s=%s" % (many, many) for many in dict.fromkeys(self.picked.values()))))
            self.deep, self.ending, waits, self.waits, asked = self.deep + 1, [], self.waits, [], len(self.lines)
            if id(child) in self.rules.watched:
                self.say("%s.discard(%s)" % (self.rules.ran_name, self.rules.numbers[id(child)]))
            self.ask(child)
            for action in child.get("do", ()):
                if action.get("do") == "wait":
                    raise EventError("a child event can't wait: let it start a loop or fire an event")
                self.act(action)
            self.children(child)
            self.end()
            if len(self.lines) == asked:
                self.say("pass")
            self.deep, self.ending, self.waits, self.picked = self.deep - 1, ending, waits, kept
            self.say("%s()" % name)

    def end(self):
        """Destroys what is to be destroyed, after everything else."""
        for thing in self.ending:
            self.say("for %s in %s:" % (self.one(thing), self.many(thing) if thing in self.picked else self.rules.all(thing)))
            self.say("    %s.destroy()" % self.one(thing))
            if thing in self.picked:
                self.picked.pop(thing)
        self.ending = []

    def write(self, event, name, given="", first=()):
        if id(event) in self.rules.watched:
            self.say("%s.discard(%s)" % (self.rules.ran_name, self.rules.numbers[id(event)]))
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
        self.children(event)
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
                if line.strip().startswith(("def later", "def child_")):
                    made.append(" " * (len(line) - len(line.lstrip()) + 4) + known)
            body = made
        return ["def %s(%s):" % (name, given), *body]


# --- The whole list ----------------------------------------------------------------

class Rules:
    """What the events of one file may name, and the Python that they become."""

    def __init__(self, data, things=None, materials=None, levels=None, sounds=None, keys=None, buttons=None, texts=None, controls=None, menus=None, shared=(), frame=None, passwords=None, animations=None, usual=None, qualifiers=None):
        """things and so on: the names that there are. None: they aren't known, and everything goes. shared: global values of other event lists.
        frame: the only one where these events happen."""
        self.passwords, self.animations = passwords or {}, animations
        self.frame, self.own = frame, _word(frame) + "_" if isinstance(frame, str) else ""
        self.data, self.things, self.materials, self.levels, self.sounds, self.keys, self.buttons = data, things, materials, levels, sounds, keys, buttons
        self.texts, self.kinds = {**dict.fromkeys(texts or ()), **data["texts"]}, {}
        self.controls = {**(controls or {}), **{name: how.get("kind", "button") for name, how in data["controls"].items()}}
        self.menus = {**dict.fromkeys(menus or ()), **data["menus"]}
        for name, of in {**{name: list(of) for name, of in (qualifiers or {}).items()}, **data["kinds"]}.items():
            if self.thing(name, False) and self.things is not None:
                raise EventError("%s is a thing already, so it can't be the name for several" % name)
            self.kinds[name] = [self.thing(one) for one in of]
        self.values, self.usual = {}, dict(usual or {})
        for name, value in data["values"].items():
            thing, dot, own = name.rpartition(".")
            if not own.isidentifier() or own in RESERVED or keyword.iskeyword(own):
                raise EventError("%r can't be the name of a value: use letters, digits and _" % name)
            if dot:
                self.usual[self.thing(thing), own] = value
            else:
                self.values[name] = value
        for name in shared:
            self.values.setdefault(name, None)
        self.others = set(self.values) - set(data["values"])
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
        for _, event, _ in numbered(data["events"]):                            # A loop that events name, without a group of its own
            for condition in event.get("if", ()):
                if condition.get("is") in ("on loop", "on each") and condition.get("loop"):
                    if not self.groups.setdefault(condition["loop"], {"group": condition["loop"], "called": True, "events": []}).get("called"):
                        raise EventError("%s is a group already, so it can't be the name of a loop" % condition["loop"])
        self.imports, self.restricts, self.reads_numbers, self.merges = set(), False, False, False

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

    def called(self, name): return self.own + "do_" + _word(name)

    @property
    def groups_name(self): return self.own + "groups"

    @property
    def ran_name(self): return self.own + "events_that_happened"

    def numbers_of_frames(self):
        frames = list(self.levels or ())
        return {"frame_number": "(%r.index(lapix.level) + 1 if lapix.level in %r else 0)" % (frames, frames), "frames_count": str(len(frames))}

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
        self.numbers = {id(event): number for number, event, _ in numbered(self.data["events"])}
        self.after, self.watched = elses(self.data["events"], self.numbers)
        owned = {}                                                              # Groups that belong to a thing: where their function goes, and their events
        children = offspring(self.data["events"])
        for number, event, inside in numbered(self.data["events"]):
            if id(event) in children or "note" in event or event.get("off") or any(group.get("off") for group in inside):
                continue
            around = [*inside, event] if "group" in event else inside
            waits = next((group for group in reversed(around) if group.get("called")), None)
            loop = next((one.get("loop") for one in event.get("if", ()) if one.get("is") in ("on loop", "on each")), None)
            if loop is not None:
                if not loop:
                    mistakes.append((number, "choose a loop"))
                    continue
                waits = self.groups[loop]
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
                first = ["if not %s:" % (" and ".join("%s[%r]" % (self.groups_name, name) for name in switched) if len(switched) == 1 else "(%s)" % " and ".join("%s[%r]" % (self.groups_name, name) for name in switched)), "    return"] if switched else []
                if self.frame and not waits:
                    first = ["if lapix.level != %r:" % self.frame if isinstance(self.frame, str) else "if lapix.level not in %r:" % (tuple(self.frame),), "    return", *first]
                name, thing, takes = "%sevent_%d" % (self.own, number), of and self.thing(of["of"]), waits.get("takes", []) if waits else []
                one = Event(self, number, takes, thing)
                lines = one.write(event, name, ", ".join(["loop", *takes]) if waits else one.one(thing) if of else "", first)
            except EventError as problem:
                mistakes.append((number, problem.args[0]))
                continue
            if waits:
                calls[waits["group"]].append(name)
            elif of:
                owned[of["group"]].append((name, one.one(thing), thing))
            parts.append((number, ["", "", *([] if waits or of else ["@lapix.on_end"] if any(one.get("is") == "game ends" for one in event.get("if", ())) else ["@lapix.on_leave(%r)" % (self.frame if isinstance(self.frame, str) else None)] if any(one.get("is") == "frame ends" for one in event.get("if", ())) else ["@lapix.every_frame"]), *lines]))
        for n, (number, group) in enumerate(parts):
            if isinstance(group, str):                                          # In the place of the group, so that the order of the events stays
                mine = owned[group]
                parts[n] = (number, ["", "", "@lapix.every_frame", "def %seach_%s():" % (self.own, _word(group)), *(["    for %s in %s:" % (mine[0][1], self.all(mine[0][2]))] if mine else ["    pass"]),
                                     *(line for name, one, _ in mine for line in ("        if %s.exists:" % one, "            %s(%s)" % (name, one)))])
        for name, inside in calls.items():
            given = ", ".join(["loop", *self.groups[name].get("takes", [])])
            parts.append((0, ["", "", "def %s(%s):" % (self.called(name), given), *(["    %s(%s)" % (one, given) for one in inside] or ["    pass"])]))
        for name, how in self.data["arrays"].items():
            parts.append((0, ["", "", "lapix._start_array(%r, %r, %r)" % (name, how.get("size", [10, 1, 1]), "" if how.get("words") else 0)]))
        for name, all_ in self.data["paragraphs"].items():
            parts.append((0, ["", "", "lapix._start_paragraphs(%r, %r)" % (name, all_)]))
        for name, menu in self.data["menus"].items():
            rows = []
            for row in menu.get("rows", []):
                if isinstance(row, str):
                    rows.append(repr(row))
                else:                                                           # A bar for a value
                    rows.append("(%r, globals(), %r, range(%d, %d))" % (row.get("words", ""), self.value(row.get("value", "")), int(row.get("from", 0)), int(row.get("to", 10)) + 1))
            parts.append((0, ["", "", "@lapix.at_start", "def %smenu_%s():" % (self.own, _word(name)), "    lapix._start_menu(%r, %r, [%s], %r)" % (name, menu.get("title", name), ", ".join(rows), bool(menu.get("escape", True)))]))
        head = ["import lapix", *("import " + name for name in sorted(self.imports))]
        head += ["", *("%s = %r" % one for one in self.values.items() if one[0] not in self.others)] if set(self.values) - self.others else []
        head += ["", self.groups_name + " = %r" % {name: not group.get("starts off") for name, group in self.groups.items()}] if self.groups else []
        head += ["", self.ran_name + " = set()"] if self.watched else []
        head += ["", "ran = {}", "", "", "def again(name, seconds):", "    now = lapix.time()", "    if name in ran and now < ran[name] + seconds:", "        return False",
                 "    ran[name] = now", "    return True", "", "", "@lapix.on_leave()", "def forget_what_ran():", "    ran.clear()"] if self.restricts else []
        head += ["", "", "def as_number(words):", "    try:", "        return float(words)", "    except ValueError:", "        return 0"] if self.reads_numbers else []
        head += ["", "", "def merged(found, name):", "    return list({thing.id: thing for part in found for thing in part.get(name, ())}.values())"] if self.merges else []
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


def values_of(folder, besides=""):
    """The global values of all event lists of the application in this folder, so that they can name each other's: {name: at the start}"""
    from . import project
    found, path = {}, os.path.join(folder, "game.lapix")
    if os.path.isfile(path):
        data = project.load(path)
        found.update(data["values"])
        for file in dict.fromkeys([*data["events"], *(one for frame in data["frames"] for one in frame["events"])]):
            if file != besides and os.path.isfile(os.path.join(folder, file)):
                found.update({name: value for name, value in load(os.path.join(folder, file))["values"].items() if "." not in name})
    return found


WHOLE = "count", "count in zone", "none in zone", "all gone"                 # About all there are: they pick nothing


def add(world, file, frame=None, of=None):
    """The events of a file become rules of this world's game. frame: the name of the only level where they happen. of: the object whose behaviour they are:
    then they happen for each one of it by itself."""
    from . import check
    from .game import Python
    game, path, short = world.frame.project, assets.find(file), file.replace("\\", "/")
    data = load(path)
    if of:
        data["events"] = [{"group": "Behaviour", "of": of, "events": data["events"]}]
    there = lambda name: any(thing.name == name for one in game.worlds for thing in one.things)
    for name, how in data["texts"].items():
        if not there(name):
            world.add_textbox(name, *how)
    for name, how in data["controls"].items():
        if not there(name):
            kind = how.get("kind", "button")
            chosen = lambda *keys: {key: how[key] for key in keys if key in how}
            more = {"button": {"words": how.get("words", name)}, "field": chosen("hint", "value", "most"), "list": {"rows": how.get("rows", [])}, "check": {"words": how.get("words", name), **chosen("checked")}, "radio": {"rows": how.get("rows", [])},
                    "combo": {"rows": how.get("rows", [])}, "counter": chosen("value", "low", "high", "look", "of", "player", "digits", "places", "colour", "second", "words"), "best": chosen("rows", "count"), "picture": {"picture": how.get("picture") or ""}}.get(kind)
            if more is None:
                raise EventError("%s: there is no kind %r of control" % (name, kind), file=short)
            x, y, width, height = how.get("at", (110, 100, 100, 24))
            getattr(world, {"best": "add_high_scores"}.get(kind, "add_" + kind))(name, **more, x=x, y=y, width=width, height=height, shown=how.get("shown", True))
    for name, how in data["menus"].items():
        if not there(name):
            world.add_menu(name, *how.get("at", (90, 60, 140, 96)))
    tips = {one["control"]: "" for _, event, _ in numbered(data["events"]) for one in event.get("do", ()) if one.get("do") == "tooltip" and one.get("control")}
    for name, how in data["styles"].items():
        if any(how.get(key) for key in ("font", "size", "bold", "italic")):
            if how.get("font") and not os.path.isfile(assets.find(how["font"])):
                raise EventError("there is no font %s" % how["font"], file=short)
            world.set_font(name, how.get("font", ""), how.get("size", 12), how.get("bold", False), how.get("italic", False))
        if how.get("tooltip"):
            tips[name] = how["tooltip"]
    for name, words in tips.items():
        world.add_tooltip(name, words)
    for sound in uses(data, "sound"):
        if name_of(sound) not in game.sounds:
            if not os.path.isfile(assets.find(sound)):
                raise EventError("there is no sound %s" % sound, file=short)
            game.add_sound(sound)
    for level in uses(data, "level"):
        if level.endswith(".frame3d") and name_of(level) not in [one.name for one in game.frames]:
            game.open_frame(level)
    for name, first in values_of(game.folder, short).items():
        game.values.setdefault(name, first)
    things = [thing.name for one in game.worlds for thing in one.things]
    lines = [line for one in game.worlds for line in one._panels]
    texts = [name for line in lines for name in re.findall(r"^lapix\._start_text\('(.+?)', 'text'", line)]
    menus = [name for line in lines for name in re.findall(r"^lapix\._start_text\('(.+?)', 'menu'", line)]
    controls = dict(found if len(found) == 2 else (found, "picture") for line in lines for found in re.findall(r"^lapix\._start_control\('(.+?)', '(\w+)'", line) if not found[0].endswith(" list"))
    controls.update({name: "picture" for line in lines for name in re.findall(r"^lapix\._start_picture\('(.+?)'", line)})
    game.add_files(*(path for kind in ("picture file", "font file") for path in uses(data, kind) if path))
    try:
        rules = Rules(data, things, {name for one in game.worlds for name in one.materials}, list(dict.fromkeys([*(game.order or ()), *(one.name for one in game.frames)])), set(game.sounds), check.keys(), check.pad_buttons(), texts, controls, menus, game.values, frame, game.passwords, None, game.start_values, game.qualifiers)
        if of:
            rules.own = _word(of) + "_" + _word(name_of(file)) + "_"
        game.values.update({name: None for name in rules.values})
        script, numbers, mistakes = rules.write()
    except EventError as problem:
        raise EventError(problem.args[0], problem.number, short) from None
    if mistakes:
        raise EventError(mistakes[0][1], mistakes[0][0], short)
    made = Python(short, script, (1, short), lambda line: ("%s, event" % short, numbers[line - 1] if 0 < line <= len(numbers) else 0))
    world.frame.scripts.append((made, script, (1, short)))
    world.frame.objects.append(made)
    return made

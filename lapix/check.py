"""lapix check GAME.py: finds mistakes in seconds, without building.

It makes the game, as lapix run does first, and then reads the rules that run inside it: names that don't exist, objects that the frame
doesn't have, names that are too long, keys, files that are missing."""
import ast
import builtins
import difflib
import functools
import inspect
import os
import re
import traceback

from . import build, game as making
from .editor import code

class Mistake(dict):
    def __init__(self, file, line, message, bad=True):
        super().__init__(file=file, line=line, message=message, bad=bad)

    def __str__(self):
        return "%s%s%d: %s%s" % (self["file"], " " if self["file"].endswith(", event") else ":", self["line"], "" if self["bad"] else "perhaps: ", self["message"])


def _close(name, known):
    found = difflib.get_close_matches(name, known, 1, 0.6)
    return ". Did you mean %s?" % found[0] if found else ""


@functools.lru_cache(None)
def keys():
    with open(code.LIBRARY, encoding="utf-8") as file:
        made = next(node for node in ast.parse(file.read()).body if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "_KEYS")
    return set(eval(compile(ast.Expression(made.value), "keys", "eval")))


@functools.lru_cache(None)
def pad_buttons():
    """The buttons of a gamepad, in the engine's order."""
    with open(code.PADS, encoding="utf-8") as file:
        made = next(node for node in ast.parse(file.read()).body if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "_PAD_BUTTONS")
    return list(eval(compile(ast.Expression(made.value), "pads", "eval")))


@functools.lru_cache(None)
def read_only():
    """{class of rules.py: what can't be changed}"""
    with open(code.LIBRARY, encoding="utf-8") as file:
        tree, found = ast.parse(file.read()), {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        fixed, free = set().union(*(found.get(getattr(b, "id", ""), set()) for b in node.bases)), set()
        for part in node.body:
            if isinstance(part, ast.FunctionDef):
                marks = [ast.unparse(d) for d in part.decorator_list]
                (free if any(m.endswith(".setter") for m in marks) else fixed if "property" in marks else set()).add(part.name)
            elif isinstance(part, ast.Assign):
                for target in part.targets:
                    pairs = zip(target.elts, part.value.elts) if isinstance(target, ast.Tuple) and isinstance(part.value, ast.Tuple) else [(target, part.value)]
                    for name, value in pairs:
                        if isinstance(value, ast.Call) and isinstance(name, ast.Name):
                            made = getattr(value.func, "id", "")
                            closed = made == "property" and len(value.args) < 2 or made == "_field" and len(value.args) > 1 and getattr(value.args[1], "value", True) is False
                            (fixed if closed else free).add(name.id)
        found[node.name] = fixed - free
    found["Things"] = found.get("Thing3D", set())
    return found


def _known_names(tree):
    """Every name that the rules make anywhere. Whether it is there at the right time isn't looked at."""
    known = set(dir(builtins)) | {"__file__", "__name__"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            known.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            known.add(node.name)
        elif isinstance(node, ast.arg):
            known.add(node.arg)
        elif isinstance(node, ast.alias):
            known.add((node.asname or node.name).split(".")[0])
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
            known.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            known.add(node.rest)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            known.update(node.names)
    return known


@functools.lru_cache(None)
def _taking(signature):
    """The Signature that is written like this, without the values of its defaults."""
    try:
        made = ast.parse("lambda %s: 0" % signature[1:-1], mode="eval")
    except SyntaxError:
        return None
    made.body.args.defaults = [ast.Constant(None) for _ in made.body.args.defaults]
    made.body.args.kw_defaults = [one and ast.Constant(None) for one in made.body.args.kw_defaults]
    return inspect.signature(eval(compile(ast.fix_missing_locations(made), "signature", "eval")))


def _wrong_call(node, signature):
    """What is wrong with the arguments of a call, or ""."""
    taking = _taking(signature)
    if not taking or any(isinstance(one, ast.Starred) for one in node.args) or any(one.arg is None for one in node.keywords):
        return ""
    try:
        taking.bind(*node.args, **{one.arg: one.value for one in node.keywords})
    except TypeError as problem:
        return str(problem)
    return ""


def _own_values(frame):
    """{material: names of the values of its own shader}"""
    return {name: [value for value, _ in how["values"]] for world in frame.project.worlds for name, how in world.materials.items() if how.get("values")}


class _Frame:
    """What code.py wants to know about a project."""

    def __init__(self, frame):
        self.objects = {thing.name: "" for one in frame.project.frames for thing in one.objects}


def _too_early(tree):
    """Calls of text() and menu() that run while the rules are read, before the frame has any."""
    inside = {id(one) for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) for part in (node.body if isinstance(node.body, list) else [node.body]) for one in ast.walk(part)}
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call) and id(node) not in inside and isinstance(node.func, ast.Attribute) and node.func.attr in ("text", "menu") and
            isinstance(node.func.value, ast.Name) and node.func.value.id == "lapix"]


def rules(frame, script, where):
    """Mistakes in one script of a frame. where(line) gives its (file, line)."""
    try:
        tree = ast.parse(script)
    except SyntaxError as problem:
        return [Mistake(*where(problem.lineno or 1), problem.msg)]
    found, known, project = [], _known_names(tree), _Frame(frame)
    names = {name.lower()[:23]: name for name in project.objects}
    types = code._Types(project, script.split("\n"), 0, True)
    given = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)}
    given |= {str(node.args[1].value) for node in ast.walk(tree) if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "setattr" and len(node.args) > 1 and isinstance(node.args[1], ast.Constant)}
    stars = any(isinstance(node, ast.ImportFrom) and node.names[0].name == "*" for node in ast.walk(tree))

    def say(node, message, bad=True): found.append(Mistake(*where(node.lineno), message, bad))
    for node in _too_early(tree):
        say(node, "texts and menus are there from at_start on: put this into a function with  @lapix.at_start  above it")

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in known and not stars:
            if node.id == "lapix":
                say(node, "the rules need  import lapix")
            else:
                more = ""
                if node.id in code.library()[0]:
                    more = ". It belongs into the script that makes the game"
                say(node, "%s isn't defined%s" % (node.id, more or _close(node.id, known)))
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "objects" and isinstance(node.slice, ast.Constant) and types.node(node.value) == "_Objects":
            if str(node.slice.value).lower()[:23] not in names:
                say(node, "frame %r has no object called %r%s" % (frame.name, node.slice.value, _close(str(node.slice.value), project.objects)))
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "materials" and isinstance(node.slice, ast.Constant) and types.node(node.value) == "_Materials":
            made = _own_values(frame)
            if node.slice.value not in made:
                say(node, "no material called %r has a shader with values%s" % (node.slice.value, _close(str(node.slice.value), made)))
        elif isinstance(node, ast.Attribute):
            types.line = node.lineno - 1
            on = node.value
            if isinstance(on, ast.Subscript) and isinstance(on.value, ast.Attribute) and on.value.attr == "materials" and isinstance(on.slice, ast.Constant) and types.node(on.value) == "_Materials":
                made = _own_values(frame).get(on.slice.value)
                if made is not None and node.attr not in made:
                    say(node, "the shader of %r has no value called %s%s" % (on.slice.value, node.attr, _close(node.attr, made)))
                continue
            kind = types.node(node.value)
            if kind not in code.rules_classes() or node.attr.startswith("_"):
                continue
            members = code.rules_classes()[kind]
            if isinstance(node.ctx, ast.Store):
                if node.attr in read_only().get(kind, ()):
                    say(node, "%s can't be changed" % node.attr)
            elif node.attr not in members and node.attr not in given and node.attr not in dir(object) + ["get", "items", "update", "id"]:
                say(node, "%s has no %s%s" % (ast.unparse(node.value), node.attr, _close(node.attr, members)))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            types.line = node.lineno - 1
            kind, signature, _ = code.rules_classes().get(types.node(node.func.value), {}).get(node.func.attr, ("", "", ""))
            wrong = _wrong_call(node, signature) if kind in ("method", "function") and node.func.attr not in given | {"LapixError"} else ""
            if wrong:
                say(node, "%s: %s. It takes %s" % (ast.unparse(node.func), wrong, signature))
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            first, name = node.args[0].value, node.func.attr if isinstance(node.func, ast.Attribute) else ""
            if name in ("key_down", "key_pressed") and isinstance(first, str) and first.lower() not in keys() and not (len(first) == 1 and first.isascii() and first.isalnum()):
                say(node, "there is no key %r: use a letter, a digit or one of %s" % (first, ", ".join(sorted(keys()))))
            reports = frame.project.reporter
            if name in ("key_down", "key_pressed") and isinstance(first, str) and reports and reports[0] and making.REPORT_KEYS.get(first.lower()) == reports[0]:
                say(node, "%s opens the bug reporter while you make the game, so the rules don't hear of it: choose another key with game.add_reporter()" % first.upper(), False)
            types.line = node.lineno - 1
            if isinstance(first, str) and first.lower() not in pad_buttons() and (name in ("pad_down", "pad_pressed") or name == "down" and types.node(node.func.value) == "_Pad"):
                say(node, "a gamepad has no button %r%s. There are %s" % (first, _close(first.lower(), pad_buttons()), ", ".join(pad_buttons())))
    return found


def _place(problem, folder, script):
    """(file, line) in the game's own code where something went wrong."""
    if isinstance(problem, SyntaxError) and problem.filename and os.path.exists(problem.filename):
        return _short(problem.filename, folder), problem.lineno or 1
    inside = [one for one in traceback.extract_tb(problem.__traceback__) if os.path.abspath(one.filename).startswith(folder + os.sep) and os.path.exists(one.filename)]
    return (_short(inside[-1].filename, folder), inside[-1].lineno) if inside else (_short(script, folder), 1)


def _short(path, folder):
    inside = os.path.relpath(os.path.abspath(path), folder)
    return (path if inside.startswith("..") else inside).replace(os.sep, "/")


def check(path, load):
    """Every Mistake in a game. load: makes the Game from its script, as __main__.game_in() does."""
    path = os.path.abspath(path)
    folder, shown = os.path.dirname(path), os.path.basename(path)
    with open(path, encoding="utf-8") as file:
        text = file.read()
    try:
        ast.parse(text)
    except SyntaxError as problem:
        return [Mistake(shown, problem.lineno or 1, problem.msg)]
    try:
        game = load(path)
        game.pack()
        game._needed_files()
    except (Exception, SystemExit) as problem:
        said = getattr(problem, "msg", None) if isinstance(problem, SyntaxError) else str(problem)
        more = "" if isinstance(problem, (ValueError, SystemExit, TypeError)) else type(problem).__name__ + ": "
        return [Mistake(*_place(problem, folder, path), more + (said or type(problem).__name__))]
    found = []
    for frame in game.frames:
        for thing, script, origin in getattr(frame, "scripts", ()):
            first, file = origin or (0, shown)
            where = thing.where or (lambda line, first=first, file=file: (file, first + line - 1)) if origin else (lambda line, name=thing.name: (shown + " (%s)" % name, line))
            found += rules(frame, script, where)
    for words in build.shader_mistakes(game):                 # "water.wgsl, line 4: ..." and the line itself
        place = re.match(r"(.+?), line (\d+): (.*)", words, re.S) or re.match(r"(.+?)(): (.*)", words, re.S)
        found.append(Mistake(place[1], int(place[2] or 1), " ".join(place[3].split())))
    return sorted({str(one): one for one in found}.values(), key=lambda one: (one["file"], one["line"]))

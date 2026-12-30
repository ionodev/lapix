"""What the Code page knows about Python, Lapix and the game: completions, mistakes, searching."""
import ast
import bisect
import builtins
import functools
import inspect
import json
import keyword
import os
import re

LIBRARY, HOST, SAVES, PADS = (os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine", "python", name) for name in ("rules.py", "host.py", "saves.py", "pads.py"))
FAST, LEVELS, MOMENTS, CONTROLS, BEHIND, MOVEMENTS, MORE, COMPUTER, LOOKS = (os.path.join(os.path.dirname(HOST), name) for name in ("fast.py", "levels.py", "moments.py", "controls.py", "behind.py", "movements.py", "more.py", "computer.py", "looks.py"))
TEXTS = (".py", ".txt", ".md", ".json", ".toml", ".ini", ".cfg", ".csv")        # Files that the Code page opens
# What the `lapix` module of a game's rules has: {name: class in rules.py, or None}
RULES = {"objects": "_Objects", "materials": "_Materials", "sounds": "_Sounds", "mouse": "_Mouse", "player": "Player", "panel": None, "text": None, "menu": None, "settings": None, "key_down": None,
          "at_start": None, "every_frame": None, "time": None, "frame_size": None, "shared": None, "LapixError": None, "Thing3D": "Thing3D", "Panel": "Panel",
          "typed": None, "view": None, "see_far": None, "wet_ground": None, "draw_reach": None, "ray": None, "under_mouse": None, "gravity": None, "go_to": None, "restart": None, "on_enter": None, "key_pressed": None, "mouse_pressed": None, "pad_pressed": None, "every": None, "after": None, "begins": None, "just_started": None, "just_entered": None, "as_text": None, "fade": None, "all_of": None, "button": None, "field": None, "list": None, "level": None, "join": None, "when_touching": None, "fog": None, "lines": None, "screenshot": None, "arguments": None, "quit": None, "letters": None,
          "save": None, "load": None, "saves": None, "forget": None, "was_called": None, "translate": None, "crt": None, "any_key": None, "may_sound": None, "pad_down": None, "pad": "_Pad", "pads": "_Pads"}


def _given():
    """What movements.py and more.py put into the module: {name: the function behind it, or ""}"""
    made = {}
    for path in (MOVEMENTS, MORE, COMPUTER, LOOKS):
        with open(path, encoding="utf-8") as file:
            for node in ast.parse(file.read()).body:
                if isinstance(node, ast.Assign):
                    names = node.targets[0].elts if isinstance(node.targets[0], ast.Tuple) else node.targets
                    values = node.value.elts if isinstance(node.value, ast.Tuple) else [node.value] * len(names)
                    for name, value in zip(names, values):
                        if isinstance(name, ast.Attribute) and getattr(name.value, "id", "") == "lapix" and not name.attr.startswith("_"):
                            made[name.attr] = getattr(value, "id", "")
    return made


GIVEN = _given()
RULES.update({name: RULES.get(name) for name in GIVEN})
ITEMS = {"_Objects": "Things", "Things": "Thing3D", "_Sounds": "_Sound", "_Pads": "_Pad"}         # What [...] and loops give


def _first_line(text):
    return (text or "").strip().split("\n\n")[0].replace("\n", " ")


@functools.lru_cache(None)
def rules_classes():
    """{class of rules.py: {member: (kind, signature, doc)}}, read without running it."""
    body = []
    for path in (LIBRARY, HOST, SAVES, PADS, FAST, LEVELS, MOMENTS, CONTROLS, BEHIND, MOVEMENTS, MORE, COMPUTER, LOOKS):                            # Classes that both have: Lapix adds to what rules.py says
        with open(path, encoding="utf-8") as file:
            body += ast.parse(file.read()).body
    found, functions = {}, {}
    for node in body:
        if isinstance(node, ast.FunctionDef):
            functions[node.name] = "function", "(%s)" % ast.unparse(node.args), _first_line(ast.get_docstring(node))
        if not isinstance(node, ast.ClassDef):
            continue
        members = {}
        for base in node.bases:
            members.update(found.get(getattr(base, "id", ""), {}))
        for part in node.body:
            if isinstance(part, ast.FunctionDef) and part.name == "__init__" and node.name == "Player":       # player.speed = 60
                for one in ast.walk(part):
                    if isinstance(one, ast.Attribute) and isinstance(one.ctx, ast.Store) and not one.attr.startswith("_"):
                        members.setdefault(one.attr, ("property", "", ""))
            if isinstance(part, ast.FunctionDef) and not part.name.startswith("_"):
                marks = [ast.unparse(d) for d in part.decorator_list]
                doc = _first_line(ast.get_docstring(part))
                if any(m == "property" or m.endswith(".setter") for m in marks):
                    members.setdefault(part.name, ("property", "", doc))
                else:
                    plain = ast.unparse(part.args)
                    members[part.name] = "method", "(%s)" % re.sub(r"^self(, )?", "", plain), doc
            elif isinstance(part, ast.Assign) and node.name == "Player" and any(getattr(target, "id", "").startswith("pad_") or isinstance(target, ast.Tuple) for target in part.targets):       # pad_jump, pad_run = "a", ...
                members.update({n.id: ("property", "", "") for target in part.targets for n in ast.walk(target) if isinstance(n, ast.Name) and n.id.startswith("pad_")})
            elif isinstance(part, ast.Assign) and any(isinstance(n, ast.Call) for n in ast.walk(part.value)):       # x, y = _field("x"), _field("y")
                texts = [n.value for n in ast.walk(part.value) if isinstance(n, ast.Constant) and isinstance(n.value, str) and " " in n.value]
                for target in part.targets:
                    for name in [n.id for n in ast.walk(target) if isinstance(n, ast.Name) and not n.id.startswith("_")]:
                        members[name] = "property", "", _first_line(texts[0]) if texts else ""
        found[node.name] = members
    found["Things"] = {**found["Thing3D"], **found["Things"]}
    private = {"at_start": "_at_start", "every_frame": "_every_frame", "key_down": "_key_down", "panel": "_panel", "text": "_words", "menu": "_words", "settings": "_settings", 
               "typed": "_typed", "view": "_view", "see_far": "_see_far", "wet_ground": "_wet_ground", "draw_reach": "_draw_reach", "ray": "_ray", "under_mouse": "_under_mouse", "gravity": "_gravity", "join": "_join", "go_to": "_go_to", "restart": "_restart", "on_enter": "_on_enter", "key_pressed": "_key_pressed", "mouse_pressed": "_mouse_pressed", "pad_pressed": "_pad_pressed", "every": "_every", "after": "_after", "begins": "_begins", "just_started": "_just_started", "just_entered": "_just_entered", "as_text": "_as_text", "fade": "_fade", "all_of": "_all_of", "button": "_control", "field": "_control", "list": "_control", "when_touching": "_when_touching", "fog": "_fog", "lines": "_lines", "screenshot": "_screenshot",
               "arguments": "_arguments", "quit": "_quit", "letters": "_letters_of_the_font",
               "save": "_save", "load": "_load", "saves": "_saves", "forget": "_forget", "was_called": "_was_called", "crt": "_crt", "pad_down": "_pad_down", "any_key": "_any_key", "may_sound": "_may_sound", **{name: function for name, function in GIVEN.items() if function}}
    found["lapix"] = {name: functions.get(private.get(name), ("property" if made or name == "shared" else "function", "" if made else "()", "")) for name, made in RULES.items()}
    return found


def _signature(thing):
    try:
        return re.sub(r"^\(self(, )?", "(", str(inspect.signature(thing)))
    except (TypeError, ValueError):
        return "(...)"


@functools.lru_cache(None)
def library():
    """({name: (kind, signature, doc)} of the script that makes a game, {class name: class})"""
    import lapix
    from .. import game
    classes = {name: getattr(game, name) for name in ("Game", "World", "Frame", "Camera")}
    names = {name: ("class" if inspect.isclass(getattr(lapix, name)) else "function", _signature(getattr(lapix, name)), _first_line(getattr(lapix, name).__doc__)) for name in lapix.__all__}
    return names, classes


def class_members(name):
    if name in rules_classes():
        return rules_classes()[name]
    found = {}
    for part, thing in inspect.getmembers_static(library()[1][name]) if name in library()[1] else ():
        if part.startswith("_"):
            continue
        if isinstance(thing, property):
            found[part] = "property", "", _first_line(thing.__doc__)
        elif callable(thing) or isinstance(thing, (staticmethod, classmethod)):
            thing = getattr(thing, "__func__", thing)
            found[part] = "method", _signature(thing), _first_line(thing.__doc__)
        else:
            found[part] = "property", "", ""
    return found


class Project:
    """The game's own names, from its levels and scripts."""

    def __init__(self, editor):
        self.editor, self.objects, self.sure = editor, {}, True          # {name: ""}
        for file in editor.files()["frames"]:
            try:
                with open(editor.path(file), encoding="utf-8") as opened:
                    self.objects.update(dict.fromkeys(json.load(opened).get("objects") or {}, ""))
            except (OSError, ValueError, AttributeError):
                continue
        for text in self.scripts().values():
            for method, name in re.findall(r"\.add_(\w+)\(\s*[\"']([^\"'\n]+)[\"']", text):
                if method not in ("files", "material", "sound", "body"):
                    self.objects.setdefault(name, "")
            if re.search(r"\.add_(?!files|python|fullscreen|material|sound|body|reporter)\w+\(\s*[^\"'\s)]", text):
                self.sure = False                             # A name that is only known when it runs

    def scripts(self):
        found = {}
        for file in self.editor.files()["scripts"]:
            try:
                with open(self.editor.path(file), encoding="utf-8") as opened:
                    found[file] = opened.read()
            except (OSError, ValueError):
                continue
        return found

# --- Completions -------------------------------------------------------------

# import lapix  is for the rules,  from lapix import *  for the script that makes the game
RULES_IMPORT = re.compile(r"\s*(import lapix|from lapix import (?!.*(\*|\bGame\b|\bWorld\b|\bpicture\b)).*)\s*(#.*)?$")


def _in_rules(lines, line):
    """Whether this line belongs to code that runs inside the game."""
    for text in reversed(lines[:line]):
        if RULES_IMPORT.match(text):
            return True
        if '"""' in text or "'''" in text or re.match(r"\s*from lapix import", text):
            return False
    return False


def _expression_before(text):
    """The expression that ends where the text ends:  x = foo(a, "b").bar  gives  foo(a, "b").bar"""
    at, closing = len(text), {")": "(", "]": "[", "}": "{"}
    while at:
        c = text[at - 1]
        if c in closing:
            depth, k = 1, at - 1
            while k and depth:
                k -= 1
                depth += (text[k] == c) - (text[k] == closing[c])
            if depth:
                break
            at = k
        elif c.isalnum() or c in "_.":
            at -= 1
        else:
            break
    return text[at:].strip(".")


class _Types:
    def __init__(self, project, lines, line, rules):
        self.project, self.lines, self.line, self.rules, self.busy, self._words = project, lines, line, rules, set(), None

    def words(self):
        """{word: the numbers of its lines}, worked out once. Every dot in a script asks for one."""
        if self._words is None:
            self._words = {}
            for n, text in enumerate(self.lines):
                for word in set(re.findall(r"\w+", text)):
                    self._words.setdefault(word, []).append(n)
        return self._words

    def of(self, text):
        try:
            return self.node(ast.parse(text.strip(), mode="eval").body)
        except (SyntaxError, ValueError, RecursionError):
            return None

    def node(self, node):
        if isinstance(node, ast.Name):
            return self.name(node.id)
        if isinstance(node, ast.Attribute):
            return self.member(self.node(node.value), node.attr, None)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                return self.member(self.node(node.func.value), node.func.attr, node)
            return node.func.id if isinstance(node.func, ast.Name) and node.func.id in library()[1] else None
        if isinstance(node, ast.Subscript):
            base = self.node(node.value)
            if base == "_Objects":
                return "Things"
            return ITEMS.get(base)
        return None

    def member(self, base, name, call):
        if base == "lapix":
            return RULES.get(name)
        if base == "Game":
            if name == "open_frame":
                return "World"
            return "Frame" if name == "frame" else None
        if base == "World" and name == "frame":
            return "Frame"
        if base == "World" and name == "camera":
            return "Camera"
        return None

    def name(self, name):
        if name == "lapix" and self.rules:
            return "lapix"
        if name in self.busy:
            return None
        self.busy.add(name)
        try:
            word = re.escape(name)
            there = self.words().get(name, ())               # Only lines that have the word can say anything about it
            at = bisect.bisect_right(there, self.line)
            for n in [*reversed(there[:at]), *there[at:]]:
                text = self.lines[n]
                loop = re.match(r"\s*for\s+%s\s+in\s+(.+?):" % word, text)
                if loop:
                    base = self.of(loop[1])
                    made = ITEMS.get(base)
                    if made:
                        return made
                left, equals, right = text.partition("=")
                if not equals or right[:1] in ("", "=") or name not in left or not re.fullmatch(r"[\w\s,]*", left) or name not in re.findall(r"\w+", left):
                    continue
                names = [part.strip() for part in left.split(",")]
                try:
                    value = ast.parse(right.strip(), mode="eval").body
                except (SyntaxError, ValueError):
                    value = None
                    if len(names) == 1:                       # A call that goes on in the next lines
                        found = re.match(r"\s*([\w.]+)\(", right)
                        value = ast.parse(found[1] + "()", mode="eval").body if found else None
                if len(names) > 1:
                    value = value.elts[names.index(name)] if isinstance(value, ast.Tuple) and len(value.elts) == len(names) and name in names else None
                made = value is not None and self.node(value)
                if made:
                    return made
            return None
        finally:
            self.busy.discard(name)


def complete(editor, text, line, column):
    """What could come at this place: [{label, kind, detail, doc}]. line and column start at 0."""
    lines = text.split("\n")
    line = min(max(line, 0), len(lines) - 1)
    before = lines[line][:column]
    rules, project = _in_rules(lines, line), Project(editor)
    types = _Types(project, lines, line, rules)
    named = re.search(r"([\w.\])\"'(,\s]+)\[\s*[\"']([^\"']*)$", before)
    if named:
        base = types.of(_expression_before(named[1]))
        if base in ("_Objects", "World"):
            return [{"label": name, "kind": "object", "detail": kind, "doc": ""} for name, kind in sorted(project.objects.items())]
        return []
    if (before.count('"') - before.count('\\"')) % 2 and '"""' not in before:
        return []                                             # In the middle of a text
    dotted = re.search(r"\.\w*$", before)
    if dotted:
        if re.search(r"(^|[^\w.])\d+\.$", before):
            return []
        base = types.of(_expression_before(before[:dotted.start()]))
        return [{"label": name, "kind": kind, "detail": sign, "doc": doc} for name, (kind, sign, doc) in class_members(base).items()] if base else []
    found = {}
    if not rules:
        for name, (kind, sign, doc) in library()[0].items():
            found[name] = {"label": name, "kind": kind, "detail": sign, "doc": doc}
    for name in re.findall(r"\b[A-Za-z_]\w{2,}\b", re.sub(r"#.*", "", text)):
        found.setdefault(name, {"label": name, "kind": "variable", "detail": "", "doc": ""})
    for name in dir(builtins):
        if not name.startswith("_"):
            found[name] = {"label": name, "kind": "function" if name[0].islower() else "class", "detail": "", "doc": _first_line(getattr(builtins, name).__doc__)[:300]}
    for name in keyword.kwlist:
        found[name] = {"label": name, "kind": "keyword", "detail": "", "doc": ""}
    return list(found.values())


# --- Mistakes ---------------------------------------------------------------

def _mistake(problem, shift=0):
    line = (problem.lineno or 1) + shift
    return {"line": line, "column": problem.offset or 1, "end_line": (problem.end_lineno or problem.lineno or 1) + shift,
            "end_column": problem.end_offset or 0, "message": problem.msg, "bad": True}


def check(editor, file, text):
    """Mistakes that can be seen without running: also inside the rules that a script gives to add_python()."""
    if not file.endswith(".py"):
        return []
    try:
        tree = ast.parse(text)
    except SyntaxError as problem:
        return [_mistake(problem)]
    except ValueError as problem:
        return [{"line": 1, "column": 1, "end_line": 1, "end_column": 0, "message": str(problem), "bad": True}]
    found, texts = [], {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            texts.update({target.id: node.value for target in node.targets if isinstance(target, ast.Name)})
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_python"):
            continue
        for given in [*node.args[1:], *(k.value for k in node.keywords if k.arg == "script")]:
            given = texts.get(given.id) if isinstance(given, ast.Name) else given
            if isinstance(given, ast.Constant) and isinstance(given.value, str) and "\n" in given.value:
                try:
                    ast.parse(given.value)
                except SyntaxError as problem:
                    found.append(_mistake(problem, given.lineno - 1))
    project = Project(editor)
    if project.sure and project.objects:
        known = {name.lower() for name in project.objects} | {name.lower()[:23] for name in project.objects}
        for n, line in enumerate(text.split("\n"), 1):
            for name in re.finditer(r"\blapix\.objects\[\s*([\"'])([^\"']+)\1", line):
                if name[2].lower() not in known:
                    found.append({"line": n, "column": name.start(2) + 1, "end_line": n, "end_column": name.end(2) + 1, "message": "No frame has an object called %s" % name[2], "bad": False})
    return found


# --- Searching ---------------------------------------------------------------

def search(editor, words, limit=300):
    found = []
    for file, text in Project(editor).scripts().items():
        for n, line in enumerate(text.split("\n"), 1):
            at = line.lower().find(words.lower())
            if words and at >= 0:
                found.append({"file": file, "line": n, "column": at + 1, "text": line.strip()[:200]})
                if len(found) >= limit:
                    return found
    return found


def uses(editor, name):
    """Where the code has to do with an object, the best places first."""
    quoted = r"[\"']%s[\"']" % re.escape(name)
    ranks = [r"\bobjects\[\s*%s" % quoted, r"\w\[\s*%s" % quoted, r"\.add_\w+\(\s*%s" % quoted, quoted]
    found = []
    for file, text in Project(editor).scripts().items():
        for n, line in enumerate(text.split("\n"), 1):
            for rank, wanted in enumerate(ranks):
                if re.search(wanted, line, re.I):
                    found.append((rank, file, n, line.strip()[:200]))
                    break
    return [{"file": file, "line": n, "text": line} for _, file, n, line in sorted(found)]

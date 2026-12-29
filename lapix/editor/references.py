"""What the buttons "Copy for Claude" copy: short plain text about an object, an area, a mistake or lines of code, that says where it is and which code
has to do with it. Any other program or person can read it too. Nothing is sent anywhere: the page puts it into the clipboard."""
import ast
import os
import re

from .. import frame3d
from . import code

PROGRESS = re.compile(r"ready for \w+ in [\d.]+ seconds|is compiled")       # What build.py says while all is well
MOST_THINGS, MOST_LINES, MOST_USES = 60, 200, 6


def _number(value):
    return "%g" % round(value, 3) if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)


def _shown(value):
    return "(%s)" % ", ".join(map(_shown, value)) if isinstance(value, (list, tuple)) else _number(value)


def _uses(editor, name, most=MOST_USES):
    found = code.uses(editor, name)
    return ["  %(file)s:%(line)d: %(text)s" % one for one in found[:most]] + ["  ... and %d more" % (len(found) - most)] * (len(found) > most)


def _opened(editor, file):
    """The lines that open a frame."""
    return ["  %(file)s:%(line)d: %(text)s" % one for one in code.search(editor, os.path.basename(file), 5)]


def _spot(things, n):
    """Its name as playtests and bug reports know it: Crate#2 is the second one."""
    name = things[n]["object"]
    same = [k for k, thing in enumerate(things) if thing["object"] == name]
    return name if len(same) == 1 else "%s#%d" % (name, same.index(n) + 1)


def _place(thing):
    more = [("turned", [0, 0, 0]), ("scale", [1, 1, 1])]
    return "at %s" % _shown(thing["at"]) + "".join(", %s %s" % (key, _shown(thing[key])) for key, usual in more if thing.get(key, usual) != usual) + (", id %r" % thing["id"] if thing.get("id") else "")


def _object(data, name):
    """What an object is: only what differs from a new one."""
    known = data["objects"][name]
    usual = frame3d.KINDS.get(known["kind"], {})
    said = [known["kind"]] + ["%s %s" % (key, _shown(value)) for key, value in known.items() if key not in ("kind", "material") and value not in ("", None) and usual.get(key) != value]
    lines = ["%s: %s" % (name, ", ".join(said))]
    material = data.get("materials", {}).get(known.get("material"))
    if material:
        lines.append("material %s: %s" % (known["material"], ", ".join("%s %s" % (key, _shown(value)) for key, value in material.items() if value not in ("", None) and frame3d.MATERIAL.get(key) != value) or "as a new one"))
    return lines


def _bounds(area):
    return ", ".join("%s %s to %s" % (axis, _number(low), _number(high)) for axis, low, high in zip("xyz", *area) if low is not None and high is not None)


def things(editor, file, data, chosen=(), area=None, saved=True):
    """Objects of a 3D frame, or an area with everything in it. chosen: the numbers of things, -1 for the camera. area: (low, high), with None for an axis that doesn't count."""
    everything, chosen = data["things"], list(chosen)
    where = "%s%s" % (file, "" if saved else " (with changes that aren't saved yet)")
    names = list(dict.fromkeys(everything[n]["object"] for n in chosen if n >= 0))
    if chosen == [-1]:
        lines = ["The camera, where the game begins, in %s" % where, "at %s, turned %s" % (_shown(data["camera"]["at"]), _shown(data["camera"]["turned"]))]
    elif len(chosen) == 1:
        lines = ["%s in %s" % (_spot(everything, chosen[0]), where), _place(everything[chosen[0]])]
    elif area:
        lines = ["An area of %s: %s" % (where, _bounds(area))]
    else:
        raise ValueError("choose something first")
    if area and len(chosen) != 1:
        inside = lambda at: all(low is None or high is None or low <= v <= high for v, low, high in zip(at, *area))
        others = [n for n, thing in enumerate(everything) if n not in chosen and inside(thing["at"])]
        for title, some in ("Chosen", chosen), ("Also there" if chosen else "In it", others):
            if some:
                lines.append("%s:" % title)
                lines += ["  %s %s" % (_spot(everything, n), _place(everything[n])) for n in some[:MOST_THINGS]]
                lines += ["  ... and %d more" % (len(some) - MOST_THINGS)] * (len(some) > MOST_THINGS)
        if not chosen and not others:
            lines.append("Nothing stands there.")
        names = names or list(dict.fromkeys(everything[n]["object"] for n in others))
    for name in names[:12]:
        lines += _object(data, name)
    maker = data.get("made_by")
    if maker:
        lines.append("made by %s, which writes this frame" % maker)
    used = [line for name in names[:12] for line in _uses(editor, name, MOST_USES if len(names) == 1 else 2)]
    if used:
        lines += ["Code that has to do with it:", *dict.fromkeys(used)]
    opened = _opened(editor, file)
    if opened:
        lines += ["The frame is opened in:", *opened]
    return "\n".join(lines) + "\n"


def running(editor, one, tick=0):
    """An object of the running game, as the debugger sees it."""
    place = one.get("place") or [one.get("x", 0), one.get("y", 0)]
    lines = ["%s#%d in the running game, at tick %d" % (one["name"], one.get("which", 1), tick), "at %s" % _shown(place)]
    lines += ["%s %s" % (key, _shown(one[key])) for key in ("turned", "scale", "direction", "speed", "text", "value", "values", "material", "visible") if one.get(key) not in (None, "", [])]
    used = _uses(editor, one["name"])
    return "\n".join(lines + ["Code that has to do with it:"] * bool(used) + used) + "\n"


def _inside(text, line, shift=0):
    """The names of the functions and classes around a line, also in rules that a script has as a text."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    found = []
    for node in ast.walk(tree):                               # From the outside to the inside
        if not getattr(node, "lineno", 0) or not node.lineno + shift <= line <= node.end_lineno + shift:
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.append(node.name + "()" * (not isinstance(node, ast.ClassDef)))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and "\n" in node.value:
            found += _inside(node.value, line, shift + node.lineno - 1)
    return found


def _numbered(text, first, last, mark=0):
    rows = text.split("\n")
    first, last = max(1, first), min(len(rows), last)
    return ["%s%*d  %s" % (">" if n == mark else " ", len(str(last)), n, rows[n - 1].rstrip()) for n in range(first, last + 1)]


def lines(editor, file, text, first, last, mistakes=(), saved=True):
    """Lines of a file as they are on the page. mistakes: [(line, words)] that are marked there."""
    first, last = max(1, min(int(first), int(last))), max(int(first), int(last))
    around = _inside(text, first) if file.endswith(".py") else []
    told = ["%s, %s%s%s" % (file, "line %d" % first if first == last else "lines %d to %d" % (first, last), ", in %s" % ".".join(around) if around else "", "" if saved else " (with changes that aren't saved yet)")]
    told += _numbered(text, first, min(last, first + MOST_LINES - 1))
    told += ["  ... and %d lines more" % (last - first - MOST_LINES + 1)] * (last - first >= MOST_LINES)
    return "\n".join(told + ["Mistake on line %d: %s" % (line, words) for line, words in mistakes]) + "\n"


def mistake(editor, output):
    """The last mistake in what a game said, and the game's own code around it. Whole paths become names inside the game's folder."""
    begins = [n for n, line in enumerate(output) if line.startswith("Traceback (most recent call last)") or line.startswith("lapix: ") and not PROGRESS.search(line)]
    if not begins:
        raise ValueError("the game has told no mistake")
    said = output[begins[-1]:]
    end = next((n for n, line in enumerate(said) if n and re.match(r"\w[\w.]*(Error|Exception|Interrupt|Exit)\b", line)), None) if said[0].startswith("Traceback") else None
    said, places, scripts = said[:40 if end is None else end + 1], [], code.Project(editor).scripts()

    def shorter(found):
        path = found[1].replace(os.sep, "/")
        inside = os.path.relpath(os.path.realpath(path), editor.folder).replace(os.sep, "/") if os.path.isabs(path) else path
        name = inside if inside in scripts else next((one for one in scripts if path.endswith("/" + one) and "/lapix/lapix/" not in path), None)
        if name:
            places.append((name, int(found[2])))
        return 'File "%s", line %s' % (name or os.path.basename(path), found[2])
    said = [re.sub(r'File "(.+?)", line (\d+)', shorter, line) for line in said]
    said = [line.replace(editor.folder + os.sep, "").replace(os.path.expanduser("~") + os.sep, "~/") for line in said]
    made = ["A mistake of the game:", *("  " + line for line in said)]
    if places:
        name, line = places[-1]
        around = _inside(scripts[name], line)
        made += ["%s, line %d%s:" % (name, line, ", in %s" % ".".join(around) if around else ""), *_numbered(scripts[name], line - 4, line + 3, line)]
    return "\n".join(made) + "\n"

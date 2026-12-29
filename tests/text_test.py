"""Draws pixel text without a game: line breaks, colours, too much text, and the order in which letters come."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
with open(os.path.join(HERE, "..", "engine", "python", "rules.py"), encoding="utf-8") as file:
    source = file.read()
part = source[source.index("class _Letters:"):source.index("class Menu(Text):")]
space = {"Panel": object, "_python_open": open, "os": os, "sys": sys, "_ticks": 0}
exec(part, space)
Text, Letters = space["Text"], space["_Letters"]
Text._letters = Letters(os.path.join(HERE, "..", "lapix", "fonts", "pixel12.letters"))
saved = []
Text._save = classmethod(lambda cls, data: saved.append(data) or "%d.tga" % len(saved))


def draw(words, size=(120, 50), arrow=False):
    text = Text()
    text.name, text.size = "Test", size
    name, steps = text._draw(words, arrow)
    data = saved[int(name.split(".")[0]) - 1]
    assert len(data) == 18 + 4 * size[0] * size[1]
    return data[18:], steps, size


def rows_with_ink(picture):
    data, _, (wide, high) = picture
    return [y for y in range(high) if any(data[4 * (y * wide + x) + 3] for x in range(wide))]


assert Text._letters["A"][0] == 9 and Text._letters["中"][0] == 12 and Text._letters["\U0001F600"][0] == 8
one, two = rows_with_ink(draw("Hello")), rows_with_ink(draw("Hello you there, long line"))
assert max(one) < 18 < max(two), (one, two)                        # The second one is broken into lines
assert max(rows_with_ink(draw("中文中文中文中文中"))) < 18 < max(rows_with_ink(draw("中文中文中文中文中文")))
data, steps, size = draw("abc")
starts = [6, 6 + Text._letters["a"][0], 6 + Text._letters["a"][0] + Text._letters["b"][0]]
order = [min(data[4 * (y * size[0] + x) + 3] or 999 for y in range(size[1]) for x in range(a + 1, a + 5)) for a in starts]
assert steps == 3 and order == sorted(order) and order[0] == 1, (steps, order)
data, steps, size = draw("word " * 9, (140, 80))
assert steps <= 253
data, _, _ = draw("abc", arrow=True)
assert 255 in data[3::4]
gold = draw("{gold}ab{}c")[0]
assert bytes((88, 200, 248)) in {bytes(gold[n:n + 3]) for n in range(0, len(gold), 4)}
for words, problem in (("a\nb\nc\nd", "only 3 fit"), ("{pink}a", "unknown colour")):
    try:
        draw(words)
    except ValueError as error:
        assert problem in str(error), error
    else:
        raise AssertionError("no error for %r" % words)

# Words and menus are things of the 3D world too: a name used twice would stop them from moving
import ast
members = {}
for node in ast.parse(source).body:
    if isinstance(node, ast.ClassDef) and node.name in ("Thing", "Thing3D", "Panel", "Text", "Menu"):
        members[node.name] = {n.name for n in node.body if isinstance(n, ast.FunctionDef)} | {
            t.id for n in node.body if isinstance(n, ast.Assign) for target in n.targets for t in ast.walk(target) if isinstance(t, ast.Name)}
known = members["Thing"] | members["Thing3D"] | members["Panel"]
assert members["Text"] & known <= {"follow", "box"}, members["Text"] & known
assert members["Menu"] & (known | members["Text"]) <= {"hide"}, members["Menu"] & (known | members["Text"])
import ast  # noqa: E402
for folder in ("engine/python", "lapix", "crocotile"):            # A second function of the same name silently replaces the first
    for name in sorted(os.listdir(os.path.join(ROOT, folder))):
        if name.endswith(".py"):
            tree = ast.parse(open(os.path.join(ROOT, folder, name), encoding="utf-8").read())
            for owner in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
                seen = set()
                for part in owner.body:
                    if isinstance(part, ast.FunctionDef) and not part.decorator_list:
                        assert part.name not in seen, "%s/%s has %s twice" % (folder, name, part.name)
                        seen.add(part.name)
print("OK")

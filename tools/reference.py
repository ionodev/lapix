"""python3 tools/reference.py: writes guides/reference.md, everything a game can use, from the code itself. tests/guides_test.py notices if it is old."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lapix import events  # noqa: E402
from lapix.editor import features  # noqa: E402

TO = os.path.join(ROOT, "guides", "reference.md")
plain = lambda text: re.sub(r"\s+", " ", str(text or "")).strip().replace("|", "\\|")


def cell(text):
    """Words that may have * or _ or < in them."""
    return re.sub(r"([*_<])", r"\\\1", plain(text))


def heading(name): return re.sub(r"[^\w -]", "", name.lower()).replace(" ", "-")


def text():
    groups = {}
    for one in features.features():
        groups.setdefault(one["group"], []).append(one)
    order = sorted(groups, key=lambda name: (name.startswith("In the rules"), name == "Playtests"))
    parts = ["# Everything there is", "", "Made by `tools/reference.py`. In a terminal: `lapix features WORDS`.", ""]
    parts += ["- [%s](#%s)" % (name, heading(name)) for name in [*order, "Conditions of events", "Actions of events"]]
    for name in order:
        parts += ["", "## " + name, "", "| | |", "|---|---|"]
        for one in groups[name]:
            sign = plain(one["signature"])
            shown = sign if sign.startswith(one["name"].split(".")[-1].split("(")[0]) else one["name"] + (sign if sign.startswith("(") else "")
            parts.append("| `%s` | %s |" % (shown, cell(one["doc"])))
    for name, known in (("Conditions of events", events.CONDITIONS), ("Actions of events", events.ACTIONS)):
        parts += ["", "## " + name, "", "| In the editor | In the file |", "|---|---|"]
        for kind, (_, words, fields) in known.items():
            sentence = re.sub(r"\{(\w+)\}", r"*\1*", words)
            parts.append("| %s | `%s`%s |" % (sentence, kind, "".join(", `%s`" % field for field in fields)))
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    with open(TO, "w", encoding="utf-8") as file:
        file.write(text())
    print("Wrote", TO)

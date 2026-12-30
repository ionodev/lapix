"""python3 tools/licences.py: collects the licences of everything that a finished Lapix game contains, from the sources on this computer.

Writes engine/licences/linux.txt and web.txt, which every export takes along, and engine/licences/README.md, a table for people.
Run it again when Cargo.lock has changed: tests/licences_test.py notices if it wasn't done."""
import collections
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE, OUT = os.path.join(ROOT, "engine"), os.path.join(ROOT, "engine", "licences")
TARGETS = {"linux": "x86_64-unknown-linux-gnu", "web": "wasm32-unknown-unknown"}
OTHERS = {"windows": "x86_64-pc-windows-msvc", "mac-arm64": "aarch64-apple-darwin", "mac-x86_64": "x86_64-apple-darwin"}      # Only where their engine is made: the sources of their parts are there
ALLOWED = {"MIT", "Apache-2.0", "Zlib", "ISC", "0BSD", "BSD-2-Clause", "BSD-3-Clause", "Unlicense", "CC0-1.0", "Unicode-3.0", "MPL-2.0", "BSL-1.0"}        # All of them let a game be sold
FILES = re.compile(r"(?i)^(licen[cs]e|copying|unlicense|notice)")
BESIDES = {"Python": "PSF-2.0, in python/python-license.txt or python/LICENSE", "Fusion Pixel": "SIL Open Font License 1.1, in \"pixel12 licence.txt\"", "Pyodide (browser)": "MPL-2.0, source: https://github.com/pyodide/pyodide"}


def packages(target):
    """What is compiled into the engine: [(name, version, licence, where its source is, folder)]"""
    cargo = os.path.expanduser("~/.cargo/bin/cargo")
    made = json.loads(subprocess.run([cargo if os.path.exists(cargo) else "cargo", "metadata", "--offline", "--filter-platform", {**TARGETS, **OTHERS}[target], "--format-version", "1"], cwd=ENGINE, capture_output=True, check=True).stdout)
    nodes, about, root = {n["id"]: n for n in made["resolve"]["nodes"]}, {p["id"]: p for p in made["packages"]}, made["resolve"]["root"]
    seen, todo = set(), [root]
    while todo:
        one = todo.pop()
        if one not in seen:
            seen.add(one)
            todo += [d["pkg"] for d in nodes[one]["deps"] if any(k["kind"] is None for k in d["dep_kinds"])]          # Not what only builds or tests it
    return sorted((p["name"], p["version"], (p["license"] or "?").replace("/", " OR ").replace("  ", " "), p.get("repository") or "https://crates.io/crates/" + p["name"], os.path.dirname(p["manifest_path"])) for p in (about[i] for i in seen - {root}))


def fine(licence):
    """Whether one of the licences to choose from, or all that hold together, let a game be sold."""
    either = [part.strip("() ") for part in re.split(r"\bOR\b", licence)]
    return any(all(re.sub(r" WITH .*", "", one.strip("() ")) in ALLOWED for one in re.split(r"\bAND\b", part)) for part in either)


def collect(target):
    all_, texts, without = packages(target), collections.OrderedDict(), []
    for name, version, licence, source, folder in all_:
        found = [n for n in sorted(os.listdir(folder)) if FILES.match(n) and os.path.isfile(os.path.join(folder, n))]
        for n in found or [None]:
            if n is None:
                without.append((name, licence, source))
                continue
            with open(os.path.join(folder, n), encoding="utf-8", errors="replace") as file:
                text = "\n".join(line.rstrip() for line in file.read().strip().splitlines())
            texts.setdefault(re.sub(r"\s+", " ", text), (text, []))[1].append("%s %s" % (name, version))
    lines = ["This game was made with Lapix. These parts of others are in it. Their authors keep their rights, and give no warranty.", ""]
    lines += ["%s: %s" % pair for pair in BESIDES.items() if target == "web" or "browser" not in pair[0]] + [""]
    lines += ["%-34s %-46s %s" % ("%s %s" % (name, version), licence, source) for name, version, licence, source, _ in all_]
    if without:
        lines += ["", "Their packages come without the text itself. It is that of the licence named above, as printed below for others, and at their source: " + ", ".join(name for name, *_ in without) + "."]
    for text, names in texts.values():
        lines += ["", "=" * 100, ", ".join(sorted(set(names))), "=" * 100, "", text]
    return all_, "\n".join(lines) + "\n"


if __name__ == "__main__":
    if len(sys.argv) == 3:                                    # One system, into a folder
        os.makedirs(sys.argv[2], exist_ok=True)
        all_, text = collect(sys.argv[1])
        wrong = [(name, licence) for name, _, licence, _, _ in all_ if not fine(licence)]
        with open(os.path.join(sys.argv[2], sys.argv[1].split("-")[0] + ".txt"), "w", encoding="utf-8") as file:
            file.write(text)
        sys.exit("a game couldn't be sold with these: %s" % wrong if wrong else 0)
    os.makedirs(OUT, exist_ok=True)
    table, bad = {}, []
    for target in TARGETS:
        all_, text = collect(target)
        with open(os.path.join(OUT, target + ".txt"), "w", encoding="utf-8") as file:
            file.write(text)
        for name, version, licence, source, _ in all_:
            table.setdefault((name, version), [licence, source, []])[2].append(target)
            if not fine(licence):
                bad.append((name, licence))
        print(target, len(all_), "parts,", len(text) // 1024, "kB")
    with open(os.path.join(OUT, "README.md"), "w", encoding="utf-8") as file:
        file.write("# The licences of all parts of Lapix\n\nMade by `tools/licences.py`. Every export takes the full texts along, as `licences.txt`.\n\nAll of them allow selling a game. MPL-2.0 asks for one thing: whoever changes files of that part shares these changes. Lapix uses them unchanged.\n\n"
                   + "".join("- **%s:** %s\n" % pair for pair in BESIDES.items()) + "- **Monaco**, the code editor, is fetched by the editor and isn't in games: MIT\n\n| Part | Licence | In |\n|---|---|---|\n"
                   + "".join("| [%s](%s) %s | %s | %s |\n" % (name, source, version, licence, ", ".join(targets)) for (name, version), (licence, source, targets) in sorted(table.items())))
    if bad:
        sys.exit("Look at these before a game is sold: %s" % bad)

"""Whether the list of licences fits what is compiled, and lets games be sold: python3 tests/licences_test.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import licences

for target in licences.TARGETS:
    with open(os.path.join(licences.OUT, target + ".txt"), encoding="utf-8") as file:
        kept = file.read()
    all_ = licences.packages(target)
    missing = ["%s %s" % one[:2] for one in all_ if not re.search(r"(?m)^%s %s\s" % (re.escape(one[0]), re.escape(one[1])), kept)]
    assert not missing, "run python3 tools/licences.py again: " + ", ".join(missing)
    assert all(licences.fine(one[2]) for one in all_), [one[:3] for one in all_ if not licences.fine(one[2])]
assert licences.fine("MIT OR GPL-3.0") and licences.fine("(MIT OR Apache-2.0) AND Unicode-3.0") and not licences.fine("GPL-3.0") and not licences.fine("MIT AND AGPL-3.0")
print("OK")

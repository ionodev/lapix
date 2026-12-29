"""A figure from Python to its .b3d file and back: python3 figure_test.py"""
import json
import os
import sys
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "crocotile")]
from figure import Figure  # noqa: E402
from lapix import models  # noqa: E402

man = Figure("man.png")
hip = man.bone("hip", at=(0, 6, 0))
leg = man.bone("leg", hip, at=(0, 6, 0))
man.quad([(-1, 0, 0), (-1, 6, 0), (1, 6, 0), (1, 0, 0)], [(0, 0), (0, 1), (1, 1), (1, 0)], {leg: 1})
man.action("kick", 1, {leg: {"turn": [(0, (0, 0, 0)), (1, (-90, 0, 0))]}})
with tempfile.TemporaryDirectory() as folder:
    path = man.save("man", folder) + ".b3d"
    with open(os.path.join(folder, "man.json")) as file:
        first, last = json.load(file)["actions"]["kick"]
    corners, triangles, frames, _ = models.read(path, first)
    assert len(triangles) == 2 and frames == last + 1, (len(triangles), frames, last)
    a, b, c = corners["place"][triangles[0]].astype(float)
    assert np.cross(b - a, c - a) @ corners["normal"][triangles[0][0]] > 0 and corners["normal"][0][2] < -0.9, "it looks the wrong way"
    kicked = models.read(path, last)[0]["place"]
    assert abs(kicked[:, 1] - 6).max() < 1e-3 and abs(abs(kicked[:, 2]).max() - 6) < 1e-3, kicked
print("OK")

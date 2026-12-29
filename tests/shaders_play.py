"""lapix play game.py shaders_play.py: the pictures say whether the shaders do what they should."""
import os

import numpy as np
from PIL import Image

LOOK = os.environ.get("LOOK", "plain")


def dots(name):
    picture(LOOK + "_" + name)
    a = np.asarray(Image.open(os.path.join("pictures", LOOK + "_" + name + ".png")).convert("RGB")).astype(float)
    return a[::a.shape[0] // 240, ::a.shape[1] // 320]


def change(a, b, part): return float(np.abs(a[part] - b[part]).mean())


POND, SCREEN, PAPER = np.s_[125:200, 20:120], np.s_[95:125, 175:218], np.s_[76:126, 240:284]
wait(0.5)
first = dots("1")
wait(0.7)
second = dots("2")
expect(change(first, second, POND) > 3, "the water moves (%.1f)" % change(first, second, POND))
expect(change(first, second, PAPER) < 1, "the paper doesn't")
ask("setattr(screen, 'broken', 1)"); ask("setattr(paper, 'gone', 0.45)"); ask("setattr(water, 'deep', (0.4, 0.05, 0.05))")
wait(0.1)
third = dots("3")
expect(change(second, third, SCREEN) > 25, "the television is broken (%.1f)" % change(second, third, SCREEN))
expect(change(second, third, PAPER) > 25, "the paper burns (%.1f)" % change(second, third, PAPER))
expect((third - second)[POND][..., 0].mean() > 15, "the water is red now")
expect(ask("paper.gone") == 0.45 and len(ask("water.deep")) == 3, "values can be read")
ask("setattr(paper, 'gone', 1)"); wait(0.1)
expect(change(third, dots("4"), PAPER) > 20, "and it is gone")
expect("no value" in str(ask("exec('try:\\n    paper.gon = 1\\nexcept Exception as p:\\n    lapix.shared[0] = str(p)') or lapix.shared[0]")), "a wrong name is said")

"""lapix play game.py depth_play.py"""
import os
import numpy as np
from PIL import Image

wait(0.5)
bad = 0
for n in range(14):
    x, z, yaw, pitch = -50 + 7.3 * n, 10 + 53.7 * n, -9 + 1.3 * n, (4 - n % 5 * 4)
    ask("setattr(lapix.player, 'position', (%r, 13, %r))" % (x, z)); ask("setattr(lapix.player, 'yaw', %r)" % yaw); ask("setattr(lapix.player, 'pitch', %r)" % pitch)
    wait(0.15)
    name = picture("depth_%d" % n)
    a = np.asarray(Image.open(name if isinstance(name, str) else os.path.join("pictures", "depth_%d.png" % n)).convert("RGB")).astype(int)
    a = a[1::a.shape[0] // 240, 1::a.shape[1] // 320]       # One for each dot of the console
    green, other = (a[..., 1] > 40) & (a[..., 0] < 40) & (a[..., 2] < 40), (a[..., 0] > 40) | (a[..., 2] > 40)
    # Green between red (or blue) on both sides, close by, is floor or wall that comes through
    hit = np.zeros_like(green)
    for axis in (0, 1):
        near = lambda way: np.any([np.roll(other, way * k, axis) for k in range(1, 3)], axis=0)
        hit |= green & near(1) & near(-1)
    bad += int(hit.sum())
print("points that came through: %d in 14 pictures" % bad)
expect(bad < 40, "nothing comes through, but for single dots at outlines (without exact() it is about 7700)")

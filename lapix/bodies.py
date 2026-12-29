"""Nobody walks through people or things.

size() measures an animated model, so that first_person() keeps the player out of it. through() finds what can be seen but walked
through in scenery with a .solid file: everything between the player's step and the top of the head has to stop the player."""
import ctypes
import hashlib
import json
import os
import struct

import numpy as np

from . import scenery

CELL = 2.0                                                  # Between the places where the player is put
WIDE = 2.9                                                  # Half the player


class WalkedThrough(ValueError):
    pass


def size(path):
    """(half the width, height) of a person or animal in a .b3d file, or None."""
    if not path.lower().endswith(".b3d") or not os.path.exists(path):
        return None
    with open(path, "rb") as file:
        data = file.read()
    places = []

    def chunks(at, end):
        while at + 8 <= end:
            kind, long = data[at:at + 4], struct.unpack_from("<i", data, at + 4)[0]
            start, stop = at + 8, at + 8 + long
            if kind == b"NODE":
                chunks(data.index(b"\0", start) + 1 + 40, stop)
            elif kind == b"MESH":
                chunks(start + 4, stop)
            elif kind == b"VRTS":
                flags, sets, wide = struct.unpack_from("<3i", data, start)
                step = 3 + 3 * bool(flags & 1) + 4 * bool(flags & 2) + sets * wide
                numbers = np.frombuffer(data[start + 12:stop], "<f4")
                places.append(numbers[:len(numbers) // step * step].reshape(-1, step)[:, :3])
            at = stop
    chunks(12, len(data))
    if not places:
        return None
    all_of_it = np.concatenate(places)
    high = float(all_of_it[:, 1].max())
    if high <= 0:
        return None
    return round(min(float(np.abs(all_of_it[:, [0, 2]]).max()), 0.22 * high), 2), round(high, 2)      # Not the arms, if they are held out


def _spots(place, low, high):
    """Points about 0.7 apart on surfaces with 4 corners, between two heights."""
    place = place[(place[..., 1].min(1) < high) & (place[..., 1].max(1) > low)]
    a, b, c, d = (place[:, k] for k in range(4))
    longest = np.maximum(np.linalg.norm(b - a, axis=1), np.linalg.norm(c - d, axis=1)), np.maximum(np.linalg.norm(d - a, axis=1), np.linalg.norm(c - b, axis=1))
    up, across = (np.clip(np.ceil(v / 0.7), 1, 60).astype(int) for v in longest)
    out = []
    for n, m in set(zip(up.tolist(), across.tolist())):
        mine = (up == n) & (across == m)
        s, t = (v.reshape(-1, 1, 1) for v in np.meshgrid((np.arange(n) + 0.5) / n, (np.arange(m) + 0.5) / m, indexing="ij"))
        out.append((((a[mine] * (1 - s) + b[mine] * s) * (1 - t)) + (d[mine] * (1 - s) + c[mine] * s) * t).reshape(-1, 3))
    return np.concatenate(out) if out else np.zeros((0, 3))


def _near(feet, height, step, cell=16):
    """A function that tells which surfaces are where somebody walks, at a height that counts. The others needn't be looked at point by point."""
    base = np.floor(feet[:, [0, 2]].min(0) / cell).astype(int) - 2
    size = np.floor(feet[:, [0, 2]].max(0) / cell).astype(int) - base + 3
    at = np.floor(feet[:, [0, 2]] / cell).astype(int) - base
    low, high = np.full(size, np.inf), np.full(size, -np.inf)
    np.minimum.at(low, tuple(at.T), feet[:, 1])
    np.maximum.at(high, tuple(at.T), feet[:, 1])

    def look(place):
        a, b = (np.clip(np.floor(edge[:, [0, 2]] / cell).astype(int) - base, 0, size - 1) for edge in (place.min(1), place.max(1)))
        bottom, top, keep = place[..., 1].min(1), place[..., 1].max(1), np.zeros(len(place), bool)
        many = (b - a).max(1) > 3                            # So large that it is looked at anyway
        for i in range(4):
            for j in range(4):
                here = np.minimum(a + (i, j), b)
                keep |= (bottom < high[here[:, 0], here[:, 1]] + height) & (top > low[here[:, 0], here[:, 1]] + step)
        return keep | many
    return look


def through(parts, solids, start, height, step):
    """The places (x, y, z) of what the player walks through. parts: [(surfaces, at)]. solids: [(numbers of a .solid file, at)]."""
    feet = scenery.reach(solids, start, height, step, WIDE, CELL) - (0, height, 0)
    near = _near(feet, height, step)
    found = np.concatenate([_spots(place[near(place)], feet[:, 1].min() + step, feet[:, 1].max() + height) for place in (s.place + np.array(at, float) for s, at in parts)])
    low = np.floor(np.minimum(feet[:, [0, 2]].min(0), found[:, [0, 2]].min(0) if len(found) else 1e9) / CELL)
    number = lambda p: ((np.floor(p[:, 0] / CELL) - low[0]) * 1000003 + np.floor(p[:, 2] / CELL) - low[1]).astype(np.int64)
    order = np.argsort(number(feet), kind="stable")
    feet, squares, mine = feet[order], number(feet)[order], number(found)
    first, last = np.searchsorted(squares, mine), np.searchsorted(squares, mine, "right")
    hit = np.zeros(len(found), bool)
    for k in range(int((last - first).max()) if len(found) else 0):     # The floors above each other in one square
        there = first + k < last
        above = found[there, 1] - feet[(first + k)[there], 1]
        hit[np.flatnonzero(there)[(above > step + 0.5) & (above < height)]] = True
    found = found[hit]
    if not len(found):
        return []
    # What a solid thing surrounds or touches stops the player before it is reached
    numbers = np.concatenate([np.asarray(n, float).reshape(-1, 10)[:, 1:].reshape(-1, 3, 3) + np.array(at, float) for n, at in solids])
    walls = numbers[np.concatenate([np.asarray(n).reshape(-1, 10)[:, 0] for n, _ in solids]) == 1]
    # Many points lie on the same few surfaces: one in each small cube is enough
    found = found[np.unique(np.floor(found / 0.9).astype(np.int64), axis=0, return_index=True)[1]]
    beside = np.zeros(len(found), np.uint8)
    found, walls = np.ascontiguousarray(found, float), np.ascontiguousarray(walls, float)
    if not scenery._library().beside_walls(len(found), scenery._to(found), len(walls), scenery._to(walls), ctypes.c_double(1.0), ctypes.c_double(height / 2), scenery._to(beside, ctypes.c_ubyte)):
        raise MemoryError("not enough memory to look for what can be walked through")
    free = beside == 0
    found, groups = found[free], []
    while len(found):                                       # One place for each thing
        near = np.linalg.norm(found - found[0], axis=1) < 5
        if near.sum() > 2:
            groups.append(tuple(found[near].mean(0).round(1).tolist()))
        found = found[~near]
    return groups


def check(game):
    """Complains about scenery that can be walked through, in every 3D frame with first_person()."""
    from .build import CACHE
    for world in getattr(game, "worlds", ()):
        height, step = getattr(world, "walking", (0, 0))
        models = [m for m in world.scenery if m[0].endswith(".ply") and os.path.exists(os.path.join(game.folder, m[0]))]
        if not height or world.ghosts or not any(m[1] for m in models):
            continue
        near = lambda path: os.path.join(game.folder, path)
        start = tuple(world.camera.eye)
        mark = hashlib.sha1(repr((start, height, step, models)).encode())
        for path in [__file__, scenery.__file__] + [near(p) for m in models for p in m[:2] if p]:
            with open(path, "rb") as file:
                mark.update(hashlib.sha1(file.read()).digest())
        kept = os.path.join(CACHE, "scenery", "bodies-%s.json" % mark.hexdigest()[:16])
        if os.path.exists(kept):
            with open(kept) as file:
                found = json.load(file)
        else:
            surfaces = [(scenery.read(near(path)), at) for path, _, at in models]
            solids = [(np.fromfile(near(solid), "<f4"), at) for _, solid, at in models if solid]
            found = through(surfaces, solids, start, height, step)
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            with open(kept, "w") as file:
                json.dump(found, file)
        if found:
            if os.environ.get("LAPIX_DRAFT"):
                from .build import say
                say("NOT FINISHED: the player can walk through %s" % (found[:8],))
                continue
            raise WalkedThrough("the player can walk through %d thing%s, at %s%s. Make them solid (Model.block() in crocotile.py), or allow it with "
                                "first_person(..., ghosts=True)" % (len(found), "s" * (len(found) > 1), ", ".join("(%g, %g, %g)" % tuple(p) for p in found[:8]), " and more" * (len(found) > 8)))

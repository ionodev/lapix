"""Finds what looks unfinished in scenery: things that hang in the air, and places where the player looks at the back of a surface,
which isn't drawn, because something has no end, bottom or lid."""
import collections
import contextlib
import ctypes
import hashlib
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context

import numpy as np

from . import scenery

GAP = 0.8                                                   # Things this close to each other, or up to twice as far, hold each other
SQUARE = 320                                                # Cubes on a side that are looked at together
SEEN = 25                                                   # Pixels of a back, in one picture of 240 x 180
PLACES = 60                                                 # Where the player looks around


class Unfinished(ValueError):
    pass


def _groups(place, points, eyes, near=5.0):
    """One line for each spot: [(x, y, z, how much, seen from)]."""
    out, left = [], list(zip(place, points, eyes))
    left.sort(key=lambda v: -v[1])
    while left:
        first, _, left_from = left[0]
        mine = [v for v in left if np.linalg.norm(v[0] - first) < near]
        left = [v for v in left if np.linalg.norm(v[0] - first) >= near]
        out.append((*first.round(1).tolist(), int(sum(v[1] for v in mine)), [round(float(v), 1) for v in left_from]))
    return out


def _start(*scene):
    global SCENE
    SCENE = scene


def _behind(job):
    """The place, and {surface: pixels of its back} in one picture."""
    (eye, yaw, pitch), (three, number, wide, high, view, far, middle, reach) = job, SCENE
    if far:                                                  # Further away nothing is drawn
        away = np.linalg.norm(middle - np.array(eye), axis=1)
        near = away - reach < far * 1.25                    # What lies a little further can still hide something
        counts = set(number[away + reach < far].tolist())
        three, number = three[near], number[near]
    long = high / 2 / math.tan(math.radians(view) / 2)
    who, space = np.zeros(wide * high, np.intc), np.zeros(2 * wide * high, np.float32)
    q = three.reshape(-1, 3) - np.array(eye)
    sn, cs = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    x, z = q[:, 0] * cs - q[:, 2] * sn, q[:, 0] * sn + q[:, 2] * cs
    sn, cs = math.sin(math.radians(pitch)), math.cos(math.radians(pitch))
    y, z = q[:, 1] * cs - z * sn, q[:, 1] * sn + z * cs
    seen = np.stack([x * long, y * long, z], 1).reshape(-1, 3, 3)
    seen, mine = np.ascontiguousarray(seen[(seen[..., 2] > 1).any(1)]), number[(seen[..., 2] > 1).any(1)]
    scenery._library().backs(len(seen), scenery._to(seen), wide, high, scenery._to(who, ctypes.c_int), scenery._to(space, ctypes.c_float))
    much = collections.Counter(mine[who[who >= 0]].tolist())
    return eye, {n: v for n, v in much.items() if n in counts} if far else much


def backs(s, eyes, places=PLACES, wide=240, high=180, view=80, far=None):
    """[(x, y, z, pixels, where the player is)] of surfaces that are seen from behind. far: how far the game draws."""
    three = np.concatenate([s.place[:, [0, 1, 2]], s.place[:, [0, 2, 3]]])
    number = np.tile(np.arange(len(s)), 2)
    whole = np.linalg.norm(np.cross(three[:, 1] - three[:, 0], three[:, 2] - three[:, 0]), axis=1) > 1e-6
    found, best, middle = collections.Counter(), {}, three.mean(1)
    reach = np.linalg.norm(three - middle[:, None], axis=2).max(1)
    scenery._library()                                      # Compiled once, before the others start
    with get_context("fork").Pool(max(1, min(6, (os.cpu_count() or 2) // 2)), _start, (three[whole], number[whole], wide, high, view, far, middle[whole], reach[whole])) as pool:
        for eye, one in pool.imap_unordered(_behind, scenery.views(eyes, places)[:places * 6], 8):
            for n, much in one.items():
                if much > found[n]:
                    found[n], best[n] = much, eye
    much = [(n, v) for n, v in found.items() if v >= SEEN]
    return _groups([s.place[n].mean(0) for n, _ in much], [v for _, v in much], [best[n] for n, _ in much])


def _mark():
    """Another one when the code of the check changed."""
    with open(scenery.__file__[:-2] + "c", "rb") as file:
        return hashlib.sha1(file.read()).digest()


def loose(s, floor, kept=None):
    """[(x, y, z, surfaces)] of what nothing holds. What reaches down to the lowest floor stands on it, also far away.
    kept: a folder that remembers what holds what in each square, for squares where nothing changed."""
    parent, place = np.arange(len(s)), s.place
    base = np.floor(place.min((0, 1)) / GAP).astype(np.int64)
    a, b, c, d = (place[:, k] for k in range(4))
    size = lambda p, q: np.linalg.norm(p - q, axis=1)
    up, across = (np.clip(np.ceil(np.maximum(*v) / GAP), 1, 80).astype(np.intc) for v in ((size(b, a), size(c, d)), (size(d, a), size(c, b))))

    def top(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n
    left, right = (np.floor(f(1) / GAP).astype(np.int64)[:, [0, 2]] - base[[0, 2]] for f in (place.min, place.max))
    whole = lambda *v: scenery._to(np.array(v, np.int64), ctypes.c_longlong)

    def square(at):
        low, high = (at[0] - 1, at[1] - 1), (at[0] + SQUARE, at[1] + SQUARE)            # With one cube of the squares beside it
        here = np.flatnonzero((left <= high).all(1) & (right >= low).all(1))
        mine, points, ups, sides = np.arange(len(here), dtype=np.intc), np.ascontiguousarray(place[here]), up[here], across[here]
        if not len(here):
            return here, mine
        if kept:
            # The place of the cubes counts too: the world's lowest corner may be another one now
            mark = hashlib.sha1(b"".join([_mark(), points.tobytes(), ups.tobytes(), sides.tobytes(), (base + [low[0], 0, low[1]]).tobytes(), np.array(high).tobytes()])).hexdigest()
            path = os.path.join(kept, "holds-%s.npy" % mark[:24])
            if os.path.exists(path):
                with contextlib.suppress(OSError, ValueError):
                    os.utime(path)
                    return here, np.load(path)
        if not library.holds(len(here), scenery._to(points), scenery._to(ups, ctypes.c_int), scenery._to(sides, ctypes.c_int), ctypes.c_double(GAP),
                                           whole(*base), whole(*low), whole(*high), scenery._to(mine, ctypes.c_int)):
            raise MemoryError("not enough memory to look for things that float")
        if kept:
            np.save(path + ".%d.npy" % os.getpid(), mine)
            os.replace(path + ".%d.npy" % os.getpid(), path)
        return here, mine
    # Square by square: all cubes of a city together take gigabytes. C code runs beside other threads
    library = scenery._library()
    squares = [(x, z) for x in range(0, int(right[:, 0].max()) + 1, SQUARE) for z in range(0, int(right[:, 1].max()) + 1, SQUARE)]
    with ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2))) as pool:
        for here, mine in pool.map(square, squares):
            for n, other in enumerate(mine.tolist()):
                if n != other:
                    parent[top(here[n])] = top(here[other])
    all_, low = collections.defaultdict(list), s.place[..., 1].min(1)
    for n in range(len(s)):
        all_[top(n)].append(n)
    return [(*s.place[mine].mean((0, 1)).round(1).tolist(), len(mine)) for mine in all_.values() if low[mine].min() > floor + GAP]


def edges(s, eyes, places=None, ways=72, tilts=(-2, -8), far=900):
    """Where the player looks past the end of the world: [(eye, direction in degrees, tilt)]. Level or a little down, something must be there."""
    q = s.place
    three = np.concatenate([q[:, (0, 1, 2)], q[:, (0, 2, 3)]]).astype("f4")
    places = places or max(PLACES, len(eyes) // 1000)       # More in a big world
    left, right = three[..., [0, 2]].min(1), three[..., [0, 2]].max(1)
    pick = eyes[np.linspace(0, len(eyes) - 1, min(places, len(eyes))).round().astype(int)]
    turn, tilt = (np.radians(g.ravel()) for g in np.meshgrid(np.arange(ways) * 360 / ways + 1.7, tilts))
    rays = np.stack([np.sin(turn) * np.cos(tilt), np.sin(tilt), np.cos(turn) * np.cos(tilt)], 1).astype("f4")

    def around(eye):
        flat = eye[[0, 2]].astype("f4")
        mine = three[((left <= flat + far) & (right >= flat - far)).all(1)]
        met, at = np.zeros(len(rays), np.uint8), np.ascontiguousarray(eye, "f4")
        kind = ctypes.c_float
        scenery._library().meets(len(mine), scenery._to(mine, kind), len(rays), scenery._to(rays, kind), scenery._to(at, kind), ctypes.c_double(far), scenery._to(met, ctypes.c_ubyte))
        free = met == 0
        return [(tuple(eye.round(1).tolist()), round(math.degrees(turn[n]) % 360), round(math.degrees(tilt[n]))) for n in np.flatnonzero(free)]
    scenery._library()                                      # Compiled once, before the others start
    with ThreadPoolExecutor(max(1, min(6, (os.cpu_count() or 2) // 2))) as pool:
        return [one for some in pool.map(around, pick) for one in some]


def check(game):
    """Complains about scenery that is unfinished, in every 3D frame with first_person()."""
    from .build import CACHE
    for world in getattr(game, "worlds", ()):
        height, step = getattr(world, "walking", (0, 0))
        near = lambda path: os.path.join(game.folder, path)
        models = [m for m in world.scenery if m[0].endswith(".ply") and os.path.exists(near(m[0]))]
        if not height or world.unfinished or not any(m[1] for m in models):
            continue
        start = tuple(world.camera.eye)
        mark = hashlib.sha1(repr((start, height, step, models)).encode())
        for path in [__file__, scenery.__file__, scenery.__file__[:-2] + "c"] + [near(p) for m in models for p in m[:2] if p]:
            with open(path, "rb") as file:
                mark.update(hashlib.sha1(file.read()).digest())
        kept = os.path.join(CACHE, "scenery", "joins-%s.json" % mark.hexdigest()[:16])
        if os.path.exists(kept):
            with open(kept) as file:
                behind, free, open_ = json.load(file)
        else:
            parts = []
            for path, _, at in models:
                part = scenery.read(near(path))
                part.place = part.place + np.array(at, float)
                parts.append(part)
            s = scenery.Surfaces.join(parts)
            eyes = scenery.reach([(np.fromfile(near(solid), "<f4"), at) for _, solid, at in models if solid], start, height, step)
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            behind, free, open_ = backs(s, eyes, far=world.far), loose(s, float(eyes[:, 1].min()) - height, os.path.dirname(kept)), edges(s, eyes)
            with open(kept, "w") as file:
                json.dump((behind, free, open_), file)
        where = lambda found: ", ".join("(%g, %g, %g)" % tuple(p[:3]) for p in found[:8]) + " and more" * (len(found) > 8)
        if open_ and not getattr(world, "landscapes", None):        # Only told: a game may want an open view
            from .build import say
            say("the player looks past the end of the world from " + ", ".join("(%g, %g, %g) towards %d degrees" % (*eye, way) for eye, way, _ in open_[::max(1, len(open_) // 6)][:6]))
        faults = []
        if behind:
            faults.append("the player sees the back of a surface, where an end, bottom or lid is missing, at " + where(behind))
        if free:
            faults.append("nothing holds what is at " + where(free))
        if faults and os.environ.get("LAPIX_DRAFT"):     # To look at something half done
            from .build import say
            say("NOT FINISHED: " + "; ".join(faults))
        elif faults:
            raise Unfinished("; ".join(faults) + ". Repair the model, or allow it with first_person(..., unfinished=True)")

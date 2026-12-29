"""Makes scenery ready for the look of the first PlayStation, which stretches pictures without perspective and puts corners on whole
pixels. Big surfaces bend there, and things that lie on others flicker. ps1.py uses this for every scene:

1. reach() finds out where the player can walk, from the floors and walls
2. split() cuts surfaces into parts, smaller where the player comes closer, sew() gives neighbours the same corners,
   and tuck() sorts back what ends in another surface from behind
3. look_around() draws the scene from many of those places and compares it with what is really in front
4. prepare() brings surfaces forward that lie on others, and cuts those once more that are still wrong
5. complain() raises SceneryError if too much is left"""
import collections
import ctypes
import functools
import hashlib
import math
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):    # The views already run at the same time
    os.environ.setdefault(_name, "1")
import numpy as np  # noqa: E402

from . import system  # noqa: E402

SIZE = 6.0                                                  # Surfaces next to the player are at most this big
CLOSE = 18.0                                                # Up to here. Twice as far away they may be twice as big
SMALLEST = 1.5
MOST_PLACES = 1000000
BLOCK = 20000                                               # Surfaces that are turned at once, so that a city doesn't fill the memory
LOOK = 40                                                   # Pixels in all views together that make a surface worth cutting again
BY_MIDDLE = 0                                               # 1 sorts whole surfaces, as the console did: then ten times more is wrong
STEP = 0.0005                                               # Added to 1 / depth for each step: about a pixel of a floor or wall, near or far
FRONT = -2                                                  # At most, for signs and the like that lie on a surface
HIDDEN = 20                                                 # Pixels in all views together, up to which a surface counts as hidden
MARK = 1000.0                                               # Added to a corner's normal for each step
WRONG, WORST, BENT, HOLES = 0.1, 1.0, 1.0, 0.03             # Allowed, in % of the picture: WORST in one view, the others usually


class SceneryError(ValueError):
    pass


class _Result(ctypes.Structure):
    _fields_ = [(name, ctypes.c_double) for name in ("wrong", "bent", "holes", "drawn", "ties")]


def compile_c(source, to):
    """gcc and clang understand the same words on all three systems."""
    subprocess.run([os.environ.get("CC") or ("gcc" if system.WINDOWS else "cc"), "-O3", "-shared", *([] if system.WINDOWS else ["-fPIC"]), *(["-static-libgcc"] if system.WINDOWS else []), source, "-o", to, "-lm"], check=True)


@functools.lru_cache(None)
def _library():
    """scenery.c, compiled when it is new or was changed."""
    here = os.path.dirname(os.path.abspath(__file__))
    ready = os.path.join(os.path.dirname(here), "ready", system.HERE, system.library("scenery"))     # In a download
    if os.path.exists(ready):
        made = ctypes.CDLL(ready)
        made.look.restype = _Result
        return made
    source = os.path.join(here, "scenery.c")
    with open(source, "rb") as file:
        mark = hashlib.sha1(file.read()).hexdigest()[:12]
    folder = system.CACHE
    library = os.path.join(folder, system.library("scenery-" + mark))
    if not os.path.exists(library):
        os.makedirs(folder, exist_ok=True)
        new = "%s.%d" % (library, os.getpid())
        compile_c(source, new)
        os.replace(new, library)
    made = ctypes.CDLL(library)
    made.look.restype = _Result
    return made


def _to(a, kind=ctypes.c_double):
    return a.ctypes.data_as(ctypes.POINTER(kind))


class Surfaces:
    """Polygons with four corners; a triangle has its last corner twice. place: (n, 4, 3), uv: (n, 4, 2), colour: (n, 4, 3), or 4 with how
    firm each corner is: less than 255 moves in the wind.
    back: steps it is sorted further back, less than 0 for forward. origin: the number before it was cut. layer: the number of its picture."""
    NAMES = "place", "uv", "colour", "back", "origin", "layer"

    def __init__(self, *all_):
        self.place, self.uv, self.colour, self.back, self.origin, self.layer = all_

    def __len__(self):
        return len(self.place)

    def pick(self, which):
        return Surfaces(*(getattr(self, name)[which] for name in self.NAMES))

    @staticmethod
    def join(parts):
        return Surfaces(*(np.concatenate([getattr(p, name) for p in parts]) for name in Surfaces.NAMES))


def _way_up(place):
    """The front of each polygon, times twice its area. Corners go round clockwise as seen from the front."""
    return np.cross(place[:, 3] - place[:, 1], place[:, 2] - place[:, 0])


def read(path):
    """A .ply file as crocotile.py writes it: two triangles that share an edge and are flat become one polygon again."""
    with open(path, "rb") as file:
        head, data = file.read().split(b"end_header\n", 1)
    count, faces = (int(head.split(word)[1].split()[0]) for word in (b"element vertex", b"element face"))
    tones = 4 if b"property uchar alpha" in head else 3
    v = np.frombuffer(data, np.dtype([("f", "<8f4"), ("c", "%du1" % tones)]), count)
    t = np.frombuffer(data, np.dtype([("n", "u1"), ("i", "<3i4")]), faces, (32 + tones) * count)["i"]
    corner = np.concatenate([v["f"][:, [0, 2, 1]], v["f"][:, 6:8], v["c"], np.full((count, 4 - tones), 255)], 1).astype(float)          # In .ply files z goes up
    three = corner[t]
    fits, four = _joined(three[:-1], three[1:])
    first, n = [], 0
    while n < faces:                                        # Pairs from the start on
        first.append(n)
        n += 2 if n < faces - 1 and fits[n] else 1
    first = np.array(first)
    out = np.concatenate([three, three[:, 2:]], 1)[first]
    pairs = np.diff(np.append(first, faces)) == 2
    out[pairs] = four[first[pairs]]
    place = out[..., :3]
    return Surfaces(place, out[..., 3:5], out[..., 5:], np.zeros(len(out)), np.arange(len(out)), np.zeros(len(out), int))


def _joined(a, b):
    """Which triangles of a make a flat polygon with the one in b, and the polygons."""
    same = np.abs(a[:, :, None, :5] - b[:, None, :, :5]).max(-1) < 1e-4
    in_a, in_b = same.any(2), same.any(1)
    fits = (same.sum((1, 2)) == 2) & (in_a.sum(1) == 2) & (in_b.sum(1) == 2)
    n, k = np.arange(len(a)), (~in_a).argmax(1)
    four = np.stack([a[n, k], a[n, (k + 1) % 3], b[n, (~in_b).argmax(1)], a[n, (k + 2) % 3]], 1)
    p = four[..., :3]
    face = np.cross(p[:, 1] - p[:, 0], p[:, 3] - p[:, 0])
    size = np.maximum(np.linalg.norm(face, axis=1), 1e-9)
    fits &= np.abs(((p[:, 2] - p[:, 0]) * face).sum(1)) / size <= 0.05
    for i in range(4):                                      # No corner may point inwards
        fits &= (np.cross(p[:, (i + 1) % 4] - p[:, i], p[:, (i + 2) % 4] - p[:, (i + 1) % 4]) * face).sum(1) > 0
    return fits, four


def write(path, s):
    middle = s.place.mean(1)
    three = np.abs(s.place[:, 2] - s.place[:, 3]).max(1) < 1e-6
    middle[three] = s.place[three, :3].mean(1)
    way = middle[:, None] - s.place
    way[..., 1] += s.back[:, None] * MARK
    head = ["ply", "format binary_little_endian 1.0", "element vertex %d" % (4 * len(s))]
    head += ["property float " + name for name in ("x", "y", "z", "nx", "ny", "nz", "u", "v")]
    tones = 4 if s.colour.shape[2] == 4 and (s.colour[..., 3] < 254.5).any() else 3
    head += ["property uchar " + name for name in ("red", "green", "blue", "alpha")[:tones]]
    v = np.zeros((len(s), 4), np.dtype([("f", "<8f4"), ("c", "%du1" % tones)]))
    v["f"] = np.concatenate([s.place[..., [0, 2, 1]], way[..., [0, 2, 1]], s.uv], -1)
    v["c"] = np.clip(np.round(s.colour[..., :tones]), 0, 255)
    t = np.zeros((len(s), 2), np.dtype([("n", "u1"), ("i", "<3i4")]))
    t["n"] = 3
    t["i"] = np.arange(len(s))[:, None, None] * 4 + np.array([[0, 1, 2], [0, 2, 3]])
    faces = t.reshape(-1)[np.stack([np.ones(len(s), bool), ~three], 1).reshape(-1)]
    head += ["element face %d" % len(faces), "property list uchar int vertex_indices", "end_header", ""]
    with open(path + ".new", "wb") as file:
        file.write("\n".join(head).encode() + v.tobytes() + faces.tobytes())
    os.replace(path + ".new", path)


def reach(solids, start, height, step, wide=2.9, cell=4.0, _kept={}):
    """Where the player's eyes can be: walks from start over all floors of the solids, [(numbers from a .solid file, at)].
    wide: how close the player comes to walls."""
    parts = [np.asarray(n, float).reshape(-1, 10) for n, _ in solids]
    kinds = np.concatenate([p[:, 0] for p in parts]).astype(np.intc)
    three = np.ascontiguousarray(np.concatenate([p[:, 1:].reshape(-1, 3, 3) + np.array(at, float) for p, (_, at) in zip(parts, solids)]))
    mark = hashlib.sha1(three.tobytes() + kinds.tobytes() + repr((tuple(start), height, step, wide, cell)).encode()).digest()
    if mark in _kept:                                       # Several checks ask the same
        return _kept[mark].copy()
    out = np.zeros((MOST_PLACES, 3))
    n = _library().walk(len(three), _to(three), _to(kinds, ctypes.c_int), _to(np.array(start, float)), *map(ctypes.c_double, (height, step, wide, cell)), _to(out), len(out))
    if n == -1:
        raise SceneryError("there is no floor under the player's start at %s" % (tuple(start),))
    if n == -2:
        raise SceneryError("the scene has more than %d places to stand: use a bigger cell" % len(out))
    _kept.clear()
    _kept[mark] = out[:n] + (0, height, 0)
    return _kept[mark].copy()


def everywhere(solids, start, height, step):
    """Like reach(), and also inside every model that can't be walked to from the start: rooms behind doors, which the game's rules enter."""
    eyes = [reach(solids, start, height, step)]
    for numbers, at in solids:
        parts = np.asarray(numbers, float).reshape(-1, 10)
        three = parts[:, 1:].reshape(-1, 3, 3) + np.array(at, float)
        if not len(three):
            continue
        low, high = three.min((0, 1)), three.max((0, 1))
        if any(((e[:, [0, 2]] >= low[[0, 2]]) & (e[:, [0, 2]] <= high[[0, 2]])).all(1).any() for e in eyes):
            continue
        floors = three[parts[:, 0] == 0]
        area = np.abs(np.cross(floors[:, 1] - floors[:, 0], floors[:, 2] - floors[:, 0])[:, 1])
        best = None
        for n in np.argsort(-area)[:12]:                    # The largest floors first. Not all of them have room to stand on
            try:
                found = reach([(numbers, at)], floors[n].mean(0) + (0, height, 0), height, step)
            except SceneryError:
                continue
            if best is None or len(found) > len(best):
                best = found
            if len(best) > 20:
                break
        if best is not None:
            eyes.append(best)
    return np.concatenate(eyes)


APART, NEAR = 0.06, 0.02                                    # How far a surface is moved forward, and what counts as the same place


def apart(s):
    """Surfaces in exactly the same place, such as two walls of neighbours or a sign put right on its board: no depth can tell which one is in
    front, so each is moved a hair forward, in the order in which they were made. Gives (surfaces, [(how many lie below, one, the one below)])."""
    if not len(s):
        return s, []
    up = _way_up(s.place)
    up = np.ascontiguousarray(up / np.maximum(np.linalg.norm(up, axis=1), 1e-9)[:, None])
    place, level, below = np.ascontiguousarray(s.place, float), np.zeros(len(s), np.intc), np.zeros(len(s), np.intc)
    if not _library().layers(len(s), _to(place), _to(up), ctypes.c_double(NEAR), ctypes.c_double(0.05), _to(level, ctypes.c_int), _to(below, ctypes.c_int)):
        return s, []
    found = [(int(level[n]), int(n), int(below[n])) for n in np.flatnonzero(level)]
    return Surfaces(place + (up * (APART * np.minimum(level, 8))[:, None])[:, None], s.uv, s.colour, s.back, s.origin, s.layer), found


def _distance(s, eyes, cell=24.0):
    """How close the player's eyes come to each surface."""
    out, eyes, parts = np.zeros(len(s)), np.ascontiguousarray(eyes, float), max(1, min(6, (os.cpu_count() or 2) // 2))
    library = _library()                                     # Made before several threads want it
    def measure(which):
        place, found = np.ascontiguousarray(s.place[which]), np.zeros(len(which))
        library.distances_near(len(which), _to(place), len(eyes), _to(eyes), ctypes.c_double(cell), _to(found))
        out[which] = found
    with ThreadPoolExecutor(parts) as pool:                  # Every so many of them, since those far away take longest
        list(pool.map(measure, [np.arange(n, len(s), parts * 4) for n in range(min(len(s), parts * 4))]))
    return out


def split(s, size):
    """Cuts each surface into parts no bigger than its size."""
    q = s.place
    long = lambda a, b: np.linalg.norm(q[:, a] - q[:, b], axis=1)
    count = lambda a: np.maximum(1, np.ceil(a / size - 0.01)).astype(int)
    rows, columns = count(np.maximum(long(0, 1), long(3, 2))), count(np.maximum(long(1, 2), long(0, 3)))
    three = long(2, 3) < 1e-6
    rows[three] = columns[three] = np.maximum(rows, columns)[three]
    parts = []
    for r, c, t in sorted(set(zip(rows.tolist(), columns.tolist(), three.tolist()))):
        some = s.pick((rows == r) & (columns == c) & (three == t))
        if r == c == 1:
            parts.append(some)
            continue
        def at(all_, i, j):
            if t:                                           # From the first corner towards the other two
                return all_[:, 0] + (all_[:, 1] - all_[:, 0]) * (i / r) + (all_[:, 2] - all_[:, 0]) * (j / r)
            return (all_[:, 0] * (1 - i / r) + all_[:, 1] * i / r) * (1 - j / c) + (all_[:, 3] * (1 - i / r) + all_[:, 2] * i / r) * j / c
        for i in range(r):
            for j in range(r - i if t else c):
                shapes = [((i, j), (i + 1, j), (i, j + 1), (i, j + 1))] if t else [((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
                if t and i + j < r - 1:
                    shapes.append(((i + 1, j), (i + 1, j + 1), (i, j + 1), (i, j + 1)))
                for shape in shapes:
                    cut = lambda all_: np.stack([at(all_, *k) for k in shape], 1)
                    parts.append(Surfaces(cut(some.place), cut(some.uv), cut(some.colour), some.back, some.origin, some.layer))
    return Surfaces.join(parts)


def _once(corners):
    """np.unique(corners, axis=0, return_inverse=True) for places that are whole when multiplied by 128, many times faster."""
    whole = np.round(corners * 128).astype(np.int64)
    whole -= whole.min(0)
    if whole.max() >= 1 << 21:                              # Three numbers don't fit into one
        found, number = np.unique(corners, axis=0, return_inverse=True)
        return found, number.reshape(-1)
    _, first, number = np.unique(whole @ np.array([1 << 42, 1 << 21, 1]), return_index=True, return_inverse=True)
    return np.ascontiguousarray(corners[first]), number.reshape(-1)


def sew(s):
    """Gives neighbours the same corners. Where a corner of one surface lies on the edge of another, rounding to whole pixels would open a
    gap between them, and what is behind flickers through as a line. So that corner becomes a corner of the other surface as well."""
    place = np.round(s.place * 128) / 128                   # The same place is the same number everywhere
    s = Surfaces(place, s.uv, s.colour, s.back, s.origin, s.layer)
    corners, number = _once(place.reshape(-1, 3))
    number = number.reshape(-1, 4)
    pairs = np.stack([number, np.roll(number, -1, 1)], 2).reshape(-1, 2)            # Four edges for each surface
    edges, which = np.unique(np.sort(pairs, 1) @ np.array([1 << 32, 1]), return_inverse=True)
    edges, which = np.stack([edges >> 32, edges & 0xFFFFFFFF], 1), which.reshape(-1)
    edges = np.ascontiguousarray(edges, np.intc)
    most = 40 * len(edges) + 1000
    edge, corner, along = np.zeros(most, np.intc), np.zeros(most, np.intc), np.zeros(most)
    count = _library().on_edges(len(corners), _to(corners), len(edges), _to(edges, ctypes.c_int), ctypes.c_double(0.02), most,
                                _to(edge, ctypes.c_int), _to(corner, ctypes.c_int), _to(along))
    if count < 0:
        raise SceneryError("too many corners lie on the same edges")
    extra = collections.defaultdict(list)
    for n, m, t in zip(edge[:count].tolist(), corner[:count].tolist(), along[:count].tolist()):
        extra[n].append((t, m))
    has = np.zeros(len(edges), bool)
    has[edge[:count]] = True
    touched = has[which].reshape(-1, 4).any(1)
    made, all_ = [], np.concatenate([s.place, s.uv, s.colour], 2)
    for n in np.flatnonzero(touched).tolist():
        ring, lone = [], None                               # Corners all around: (place, uv, colour)
        whole = list(all_[n])
        for k in range(4):
            a, b = pairs[4 * n + k]
            if a == b:
                continue
            ring.append(whole[k])
            more = sorted({(t if a < b else 1 - t, m) for t, m in extra.get(which[4 * n + k], ())})
            for t, m in more:
                new = whole[k] * (1 - t) + whole[(k + 1) % 4] * t
                new[:3] = corners[m]
                if len(more) == 1:
                    lone = len(ring)
                ring.append(new)
        if lone is not None:                                # From this corner to all others
            ring = ring[lone:] + ring[:lone]
            fan = [(ring[0], ring[k], ring[k + 1]) for k in range(1, len(ring) - 1)]
        else:                                               # From the middle
            middle = np.mean([w for k, w in enumerate(whole) if pairs[4 * n + k][0] != pairs[4 * n + k][1]], axis=0)
            fan = [(middle, ring[k], ring[(k + 1) % len(ring)]) for k in range(len(ring))]
        made += [(n, a, b, c, c) for a, b, c in fan]
    if not made:
        return s
    from_, new = np.array([m[0] for m in made]), np.array([m[1:] for m in made])
    return Surfaces.join([s.pick(~touched), Surfaces(new[..., :3], new[..., 3:5], new[..., 5:], s.back[from_], s.origin[from_], s.layer[from_])])


def tuck(s, seen=None):
    """Sorts surfaces one step back that come from behind and end in another's face, such as paving that goes on under a kerb. There both
    are equally far away, and rounding would decide which one shows. seen: pixels of each in all views; what the player sees stays."""
    up = _way_up(s.place)
    up = np.ascontiguousarray(up / np.maximum(np.linalg.norm(up, axis=1), 1e-9)[:, None])
    place, behind = np.ascontiguousarray(s.place), np.zeros(len(s), np.uint8)
    _library().from_behind(len(s), _to(place), _to(up), ctypes.c_double(0.03), _to(behind, ctypes.c_ubyte))
    if seen is not None:
        behind[seen >= HIDDEN] = 0
    return Surfaces(s.place, s.uv, s.colour, s.back + behind, s.origin, s.layer)


def views(eyes, amount=16):
    """Places far away from each other, six directions from each, and all of it again one small step further: what flickers when the
    player moves is right in one picture and wrong in the next."""
    chosen, far = [0], np.linalg.norm(eyes - eyes[0], axis=1)
    while len(chosen) < min(amount, len(eyes)):
        chosen.append(int(far.argmax()))
        far = np.minimum(far, np.linalg.norm(eyes - eyes[chosen[-1]], axis=1))
    first = [(tuple(eyes[n]), yaw + 17 * k, pitch) for k, n in enumerate(chosen) for yaw, pitch in ((0, 0), (60, 0), (120, -30), (180, 0), (240, 15), (300, 0))]
    return first + [((x + 0.7, y, z + 0.4), yaw + 3, pitch) for (x, y, z), yaw, pitch in first]


def _start(*scene):
    global SCENE, SHARED
    SCENE, s = scene, scene[0]
    up = _way_up(s.place)
    SHARED = np.linalg.norm(s.place.max(1) - s.place.min(1), axis=1) / 1.4, np.bincount(s.origin)[s.origin], up / np.maximum(np.linalg.norm(up, axis=1), 1e-9)[:, None]


def _weight(s, eye, shared):
    """The PlayStation cut only what was close, for each picture anew. So parts far away count as less than one."""
    far = np.linalg.norm(s.place.mean(1) - np.array(eye), axis=1)
    long, parts, _ = shared
    return np.maximum(1 / parts, np.minimum(1, (long / (SIZE * np.maximum(1, far / CLOSE))) ** 2))


def _view(job):
    (eye, yaw, pitch) = job
    s, see, wide, high, view = SCENE
    long = high / 2 / math.tan(math.radians(view) / 2)
    sny, csy, snp, csp = (f(math.radians(a)) for a in (yaw, pitch) for f in (math.sin, math.cos))
    found, seen = [], []
    for first in range(0, len(s), BLOCK):                   # Only what can be in the picture, with a pixel more for the rounding below
        q = s.place[first:first + BLOCK] - np.array(eye)
        x, z = q[..., 0] * csy - q[..., 2] * sny, q[..., 0] * sny + q[..., 2] * csy
        y, z = q[..., 1] * csp - z * snp, q[..., 1] * snp + z * csp
        x, y = x * long, y * long
        w, h = (wide / 2 + 1) * np.abs(z), (high / 2 + 1) * np.abs(z)
        some = np.flatnonzero((z > 1).any(1) & ~((x > w).all(1) | (x < -w).all(1) | (y > h).all(1) | (y < -h).all(1)))
        found.append(np.stack([x[some], y[some], z[some]], 2))
        seen.append(some + first)
    raw, mine = np.concatenate(found), np.concatenate(seen)
    everything, s, shared = len(s), s.pick(mine), tuple(part[mine] for part in SHARED)
    three = np.abs(s.place[:, 2] - s.place[:, 3]).max(1) < 1e-6
    middle = np.where(three, raw[:, :3, 2].mean(1), raw[..., 2].mean(1))
    snapped = raw.copy()
    ahead = raw[..., 2] > 1
    for k in (0, 1):                                        # Whole pixels
        snapped[..., k] = np.where(ahead, np.floor(raw[..., k] / np.where(ahead, raw[..., 2], 1) + 0.5) * raw[..., 2], raw[..., k])
    bend = np.clip((middle - 9) / 18, 0, 1)[:, None]        # As the shader does it: with perspective where it is very close
    k = 1 - bend + bend * raw[..., 2] / np.maximum(middle, 1)[:, None]
    who, space = np.zeros((4, high * wide), np.intc), np.zeros((7, high * wide), np.float32)
    keep = [np.ascontiguousarray(a, float) for a in (raw, snapped, s.uv, k, s.back * STEP, np.maximum(middle, 2), _weight(s, eye, shared))] + [three.astype(np.uint8)]
    mask = None if see is None else np.ascontiguousarray(see, np.uint8)
    layer = np.ascontiguousarray(s.layer, np.intc)
    r = _library().look(len(s), *(_to(a) for a in keep[:7]), _to(keep[7], ctypes.c_ubyte), mask if mask is None else _to(mask, ctypes.c_ubyte),
                _to(layer, ctypes.c_int), *((0, 0) if see is None else see.shape[:0:-1]), BY_MIDDLE, wide, high, _to(who, ctypes.c_int), _to(space, ctypes.c_float))
    wrong = who[0] >= 0
    pairs = collections.Counter(zip(mine[who[0][wrong]].tolist(), mine[who[1][wrong]].tolist()))
    tie = who[2] >= 0
    a, b = np.minimum(who[1], who[2])[tie], np.maximum(who[1], who[2])[tie]
    flat = np.abs((shared[2][a] * shared[2][b]).sum(1)) > 0.98            # Others only meet at an edge
    ties = collections.Counter(zip(mine[a[flat]].tolist(), mine[b[flat]].tolist()))
    part = 100 / (wide * high)
    return job, r.wrong * part, r.bent * part, r.holes * part, pairs, int(r.drawn), flat.sum() * part, ties, np.bincount(mine[who[3][who[3] >= 0]], minlength=everything)


Report = collections.namedtuple("Report", "wrong worst where bent holes triangles most ties blame tied seen")


def look_around(s, places, see=None, wide=320, high=240, view=72, workers=None):
    """Draws the scene from each place. see: which pixels aren't see-through, (pictures, high, wide)."""
    if see is not None and (see.ndim != 3 or s.layer.max() >= len(see)):
        raise ValueError("see has to be (pictures, high, wide), with one for each layer")
    workers = workers or max(1, min(6, (os.cpu_count() or 2) // 2))
    _library()                                              # Compiled once, before the others start
    with system.pool(workers, _start, (s, see, wide, high, view)) as pool:
        found = pool.map(_view, places, 2)
    worst = max(found, key=lambda f: f[1])
    blame = sum((f[4] for f in found), collections.Counter())
    usual = lambda k: float(np.mean([f[k] for f in found]))
    return Report(usual(1), worst[1], worst[0], usual(2), usual(3), int(usual(5)), max(f[5] for f in found), usual(6), blame, sum((f[7] for f in found), collections.Counter()), sum(f[8] for f in found))


UNSEEN = lambda eyes: Report(0, 0, (eyes[0].tolist(), 0, 0), 0, 0, 0, 0, 0, None, None, None)      # The report on a draft


def sizes(s, eyes):
    """How large the parts of each surface may be: small where the player can come near."""
    return SIZE * 2.0 ** np.maximum(0, np.floor(np.log2(np.maximum(_distance(s, eyes), 1) / CLOSE)))


def _cut_one(job):
    """One model of a draft, cut and sewn together with what touches it. Kept until one of them changes."""
    fields, size, first, last, at, path = job
    if not os.path.exists(path):
        cut = sew(split(Surfaces(*fields), size))
        mine = cut.pick((cut.origin >= first) & (cut.origin < last))
        mine.place = mine.place - at
        write(path + ".%d" % os.getpid(), mine)
        os.replace(path + ".%d" % os.getpid(), path)
    return path


def draft(s, eyes, starts, places, kept):
    """The files of all models, cut but not looked at. starts: where the surfaces of each model begin in s, and its end. kept: a folder."""
    size, low, high, jobs = sizes(s, eyes), s.place.min(1) - 0.05, s.place.max(1) + 0.05, []
    with open(__file__, "rb") as one, open(__file__[:-2] + "c", "rb") as two:
        code = hashlib.sha1(one.read() + two.read()).digest()
    for first, last, at in zip(starts, starts[1:], places):
        if first == last:
            near = np.zeros(len(s), bool)
        else:                                               # Its own, and all that could share an edge with one of them
            near = ((low <= high[first:last].max(0)) & (high >= low[first:last].min(0))).all(1)
        some = s.pick(near)
        fields = some.place, some.uv, some.colour, some.back, some.origin, some.layer
        mark = hashlib.sha1(code + repr((tuple(at),)).encode())
        for field in (*fields[:4], fields[4] - first, size[near]):
            mark.update(np.ascontiguousarray(field).tobytes())
        jobs.append((fields, size[near], first, last, np.array(at, float), os.path.join(kept, "cut-%s.ply" % mark.hexdigest()[:20])))
    left = [job for job in jobs if not os.path.exists(job[5])]
    _library()                                              # Compiled once, before the others start
    if left:
        left.sort(key=lambda job: -len(job[1]))
        with system.pool(max(1, min(6, (os.cpu_count() or 2) // 2, len(left)))) as pool:
            for _ in pool.imap_unordered(_cut_one, left, 1):
                pass
    return [job[5] for job in jobs], len(left)


def prepare(s, eyes, places=None, see=None, rounds=3, tell=lambda text: None, draft=False, **screen):
    """(surfaces cut into parts, the report on them). draft: without looking at them."""
    places = places or views(eyes)
    size = sizes(s, eyes)

    def look(size):
        cut = sew(split(s, size))
        report = look_around(cut, places, see, **screen)
        tell("%d surfaces cut into %d: wrong in front %.2f %% (worst view %.1f %%), bent %.2f %%, holes %.3f %%, in the same place %.3f %%, %d triangles, at most %d" %
             (len(s), len(cut), report.wrong, report.worst, report.bent, report.holes, report.ties, report.triangles, report.most))
        pairs, tied = collections.Counter(), collections.Counter()
        for (a, b), much in report.blame.items():
            pairs[int(cut.origin[a]), int(cut.origin[b])] += much
        for (a, b), much in report.tied.items():            # In the order in which they were made
            tied[tuple(sorted((int(cut.origin[a]), int(cut.origin[b]))))] += much
        return cut, report, pairs, tied

    if draft:
        tell("a draft: %d surfaces, cut but not looked at" % len(s))
        return sew(split(s, size)), UNSEEN(eyes)
    fine = lambda report: report.wrong < WRONG / 4 and report.worst < WORST / 4
    better = lambda new, old: new.wrong < 0.95 * old.wrong or new.worst < 0.95 * old.worst
    big = np.linalg.norm(s.place.max(1) - s.place.min(1), axis=1)
    cut, report, pairs, tied = look(size)
    up = _way_up(s.place)
    up = up / np.maximum(np.linalg.norm(up, axis=1), 1e-9)[:, None]
    for _ in range(-FRONT):                                 # What lies on something else comes forward; of two in the same place the later one
        front = {b for (a, b), much in tied.items() if a != b and much >= LOOK / 4}
        front |= {b for (a, b), much in pairs.items() if much >= LOOK / 4 and much > 3 * pairs.get((b, a), 0) and up[a] @ up[b] > 0.98}
        front = sorted(b for b in front if s.back[b] > FRONT)
        if not front:
            break
        kept = s.back.copy(), cut, report, pairs, tied
        s.back[front] -= 1
        cut, report, pairs, tied = look(size)
        if report.wrong + report.ties >= kept[2].wrong + kept[2].ties:
            s.back[:], cut, report, pairs, tied = kept
            break
    for _ in range(rounds):                                 # Smaller parts for the surfaces that were wrong
        guilty = [k for k in {k for pair, much in pairs.items() if much >= LOOK for k in pair} if size[k] > SMALLEST]
        if fine(report) or not guilty:
            break
        old = report
        size[guilty] = np.maximum(np.minimum(size[guilty], big[guilty]) / 2, SMALLEST)
        cut, report, pairs, tied = look(size)
        if not better(report, old):
            break
    return tuck(cut, report.seen), report


def complain(report):
    """Raises SceneryError if the scene would show too many faults."""
    faults = [text % (value, limit) for value, limit, text in (
        (report.wrong, WRONG, "surfaces show through others: %.2f %% of the picture, allowed %.2f %%"),
        (report.worst, WORST, "surfaces show through others in one view: %.1f %%, allowed %.1f %%"),
        (report.ties, WRONG, "surfaces lie in exactly the same place: %.2f %% of the picture, allowed %.2f %%"),
        (report.bent, BENT, "pictures bend too much: %.2f %%, allowed %.2f %%"),
        (report.holes, HOLES, "holes between surfaces: %.3f %%, allowed %.3f %%")) if value > limit]
    if faults:
        raise SceneryError("; ".join(faults) + ". The worst view is from (%.0f, %.0f, %.0f), turned %d, tilted %d" % (*report.where[0], *report.where[1:]))

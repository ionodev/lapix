"""Builds models in Crocotile 3D from Python and makes them ready for Lapix. See README.md.

    model = Model("tiles.png", tile=64)                    # tile: pixels along each side of a tile
    model.quad(corners, "brick")                           # or model.box, model.wall, model.floor ...
    model.build("house", "models")                         # models/house.crocotile, house.obj, house.ply and house.solid

Places are as in Lapix: x right, y up, z away. Crocotile's z points the other way, which is handled here.
"""
import contextlib
import json
import math
import os
import struct
import subprocess
import tempfile
import time
from array import array

HERE = os.path.dirname(os.path.abspath(__file__))


def run(code, timeout=600):
    """Runs JavaScript in the open Crocotile 3D, after tiles.js, and gives what it printed."""
    with open(os.path.join(HERE, "tiles.js")) as file:
        code = file.read() + "\n" + code
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as file:
        file.write(code)
    try:
        done = subprocess.run(["node", os.path.join(HERE, "croc.mjs"), file.name], capture_output=True, text=True, timeout=timeout)
    finally:
        os.unlink(file.name)
    if done.returncode:
        raise RuntimeError("Crocotile 3D: " + done.stderr.strip())
    return done.stdout.strip()


def fresh():
    """A new scene, without asking about the one that is open."""
    run("globalThis.old = true; undoRedo.changesSinceSave = 0; setTimeout(keyNew, 50);")
    for _ in range(60):
        time.sleep(0.5)
        try:
            if run("typeof old === 'undefined' && typeof latticeModel !== 'undefined' && material.length > 0 && !!material[0].texture") == "true":
                time.sleep(1)
                return
        except RuntimeError:                                # Still loading
            pass
    raise RuntimeError("Crocotile 3D didn't start a new scene")


def tidy(project, picture):
    """Crocotile writes where the picture is on this computer. The project has the picture in it, so its place from here is enough."""
    with open(project, encoding="utf-8") as file:
        text = file.read()
    with open(project, "w", encoding="utf-8") as file:
        file.write(text.replace(os.path.abspath(picture), os.path.relpath(picture, os.path.dirname(os.path.abspath(project)))))


def normal(corners):
    """Which way the front looks. Corners go bottom left, top left, top right, bottom right, seen from the front."""
    (ax, ay, az), (bx, by, bz), (cx, cy, cz), (dx, dy, dz) = corners
    ux, uy, uz, vx, vy, vz = cx - ax, cy - ay, cz - az, dx - bx, dy - by, dz - bz
    n = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    size = math.sqrt(sum(v * v for v in n)) or 1
    return tuple(v / size for v in n)


def _near(p, corners, gap):
    """Whether a point is at most gap away from a surface."""
    if any(p[k] < min(c[k] for c in corners) - gap or p[k] > max(c[k] for c in corners) + gap for k in range(3)):
        return False
    a, b, c, d = corners
    wide = max(1, math.ceil(max(math.dist(a, d), math.dist(b, c)) / gap * 2))
    high = max(1, math.ceil(max(math.dist(a, b), math.dist(d, c)) / gap * 2))
    for i in range(high + 1):
        for j in range(wide + 1):
            s, t = i / high, j / wide
            if math.dist(p, [(a[k] * (1 - s) + b[k] * s) * (1 - t) + (d[k] * (1 - s) + c[k] * s) * t for k in range(3)]) <= gap * 1.1:
                return True
    return False


class Model:
    """Tiles in the air. picture: the tileset. names: {name: (column, row)} of its tiles, from the top left."""

    def __init__(self, picture, names, tile=64, size=(1024, 1024)):
        self.picture, self.names, self.tile, self.size = os.path.abspath(picture), names, tile, size
        self.tiles = []                                     # corners, name, uv, colours, solid
        self.blocks = []                                    # Corners of solid surfaces that aren't seen
        self.things, self.held = [], []                     # For faults()

    def uv(self, name, part=(0, 0, 1, 1), flip=False, turn=0):
        """The corners of a tile in the tileset. part: only this much of it, from its bottom left, 0 to 1."""
        column, row, *more = self.names[name]
        wide, high = more or (1, 1)
        x0, y0, x1, y1 = part
        small = 0.02                                        # Keeps the neighbouring tile out of the edges
        x0, x1 = (min(max(x, small / wide), 1 - small / wide) for x in (x0, x1))
        y0, y1 = (min(max(y, small / high), 1 - small / high) for y in (y0, y1))
        if flip:
            x0, x1 = x1, x0
        across, down = self.tile / self.size[0], self.tile / self.size[1]
        corners = [((column + x * wide) * across, 1 - (row + (1 - y) * high) * down) for x, y in ((x0, y0), (x0, y1), (x1, y1), (x1, y0))]
        return corners[turn % 4:] + corners[:turn % 4]

    def quad(self, corners, name, colour=(1, 1, 1), solid=True, glow=False, **uv):
        """One tile. Corners: bottom left, top left, top right, bottom right from the front. glow: not darkened by light()."""
        colours = [colour] * 4 if isinstance(colour[0], (int, float)) else list(colour)
        self.tiles.append(dict(corners=[tuple(map(float, c)) for c in corners], name=name, uv=self.uv(name, **uv), colours=colours,
                               solid=solid, glow=glow))

    @contextlib.contextmanager
    def thing(self, name):
        """with model.thing("lamp"): what is added inside is one thing. Things must not stand inside each other, see faults()."""
        first = len(self.tiles)
        yield
        if not self._inside(first) and len(self.tiles) > first:
            self.things = [t for t in self.things if t[1] < first] + [(name, first, len(self.tiles))]

    def _inside(self, first):
        return any(a <= first < b for _, a, b in self.things)

    def ends(self, first, *points):
        """Points that have to touch something, such as both ends of a cable. first: len(model.tiles) before the cable was added."""
        self.held += [(tuple(p), first, len(self.tiles)) for p in points]

    def faults(self, gap=0.8, deep=0.3):
        """What is wrong with how things are placed, as a list of sentences. gap: how far an end may be from what it touches.
        deep: how far things may reach into each other."""
        out, boxes = [], []
        for name, a, b in self.things:
            corners = [c for t in self.tiles[a:b] for c in t["corners"]]
            boxes.append((name, [min(c[k] for c in corners) for k in range(3)], [max(c[k] for c in corners) for k in range(3)]))
        for n, (name, low, high) in enumerate(boxes):
            for other, low2, high2 in boxes[:n]:
                if all(min(high[k], high2[k]) - max(low[k], low2[k]) > deep for k in range(3)):
                    out.append("%s and %s are in the same place, at (%.0f, %.0f, %.0f)" % (other, name, *((max(low[k], low2[k]) + min(high[k], high2[k])) / 2 for k in range(3))))
        for p, a, b in self.held:
            if not any(_near(p, t["corners"], gap) for n, t in enumerate(self.tiles) if not a <= n < b):
                out.append("an end at (%.1f, %.1f, %.1f) touches nothing" % p)
        return out

    def block(self, at, radius, high, sides=6):
        """Something solid that isn't seen: a simple shape around a round thing with many tiles, such as a basket or a post."""
        x, y, z = at
        ring = [(x + radius * math.sin(2 * math.pi * n / sides), z - radius * math.cos(2 * math.pi * n / sides)) for n in range(sides)]
        for (xa, za), (xb, zb) in zip(ring, ring[1:] + ring[:1]):
            self.blocks.append([(xa, y, za), (xa, y + high, za), (xb, y + high, zb), (xb, y, zb)])
            self.blocks.append([(x, y + high, z), (xb, y + high, zb), (xa, y + high, za), (xa, y + high, za)])

    def solids(self):
        """Everything that is solid, for write_solid()."""
        return [t["corners"] for t in self.tiles if t["solid"]] + self.blocks

    def build(self, name, folder, solid=True):
        """Makes the model in Crocotile 3D, saves it there and turns its export into files for Lapix."""
        os.makedirs(folder, exist_ok=True)
        base = os.path.abspath(os.path.join(folder, name))
        if self.faults():
            raise ValueError("; ".join(self.faults()))
        tiles = [[[(x, y, -z) for x, y, z in t["corners"]], t["uv"], [[round(min(max(v, 0), 1), 3) for v in c] for c in t["colours"]]]
                 for t in self.tiles]
        fresh()
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as file:
            json.dump(tiles, file)
        try:
            run("""const set = await croc.tileset(%s);
            croc.build(JSON.parse(require("fs").readFileSync(%s)).map((tile) => [set, ...tile]));
            await croc.save(%s); await croc.exportObj(%s);""" % tuple(map(json.dumps, (self.picture, file.name, base + ".crocotile", base + ".obj"))))
        finally:
            os.unlink(file.name)
        tidy(base + ".crocotile", self.picture)
        vertices, triangles = read_obj(base + ".obj")
        if len(triangles) != 2 * len(self.tiles):
            raise RuntimeError("Crocotile 3D exported %d triangles for %d tiles" % (len(triangles), len(self.tiles)))
        write_ply(base + ".ply", vertices, triangles)
        if solid:
            write_solid(base + ".solid", self.solids())
        return base


def read_obj(path):
    """What Crocotile 3D exported, with z turned around: [(place, normal, colour, uv)] and triangles of them."""
    places, colours, pictures, normals, vertices, triangles, known = [], [], [], [], [], [], {}
    with open(path) as file:
        for line in file:
            kind, *rest = line.split() or [""]
            if kind == "v":
                x, y, z, *colour = map(float, rest)
                places.append((x, y, -z))
                colours.append(tuple(colour[:3]) if len(colour) >= 3 else (1.0, 1.0, 1.0))
            elif kind == "vt":
                pictures.append((float(rest[0]), 1 - float(rest[1])))
            elif kind == "vn":
                x, y, z = map(float, rest)
                normals.append((x, y, -z))
            elif kind == "f":
                corners = []
                for part in rest:
                    p, t, n = (int(v) - 1 for v in part.split("/"))
                    key = places[p], normals[n], colours[p], pictures[t]
                    if key not in known:
                        known[key] = len(vertices)
                        vertices.append(key)
                    corners.append(known[key])
                triangles += [(corners[0], corners[n], corners[n + 1]) for n in range(1, len(corners) - 1)]
    return vertices, triangles


def write_ply(path, vertices, triangles, picture=None):
    """picture: its file, for the editor. Colours can have an alpha.
    The format that keeps the colours of corners, which .obj doesn't have. In .ply files z goes up."""
    head = ["ply", "format binary_little_endian 1.0", *(["comment TextureFile " + picture] if picture else []), "element vertex %d" % len(vertices)]
    head += ["property float " + name for name in ("x", "y", "z", "nx", "ny", "nz", "u", "v")]
    head += ["property uchar " + name for name in ("red", "green", "blue", "alpha")[:len(vertices[0][2]) if vertices else 3]]
    head += ["element face %d" % len(triangles), "property list uchar int vertex_indices", "end_header", ""]
    with open(path, "wb") as file:
        file.write("\n".join(head).encode())
        for (x, y, z), (nx, ny, nz), colour, (u, v) in vertices:
            file.write(struct.pack("<8f%dB" % len(colour), x, z, y, nx, nz, ny, u, v, *(min(255, max(0, round(c * 255))) for c in colour)))
        for a, b, c in triangles:
            file.write(struct.pack("<B3i", 3, a, b, c))


def write_solid(path, quads):
    """What lapix.player walks on and bumps into: 10 numbers for each triangle, the kind (floor, wall, ceiling) and 3 corners."""
    numbers = array("f")
    for corners in quads:
        up = normal(corners)[1]
        kind = 0 if up > 0.5 else 2 if up < -0.5 else 1
        for triangle in ((0, 1, 2), (0, 2, 3)):
            points = [corners[n] for n in triangle]
            if len(set(points)) == 3:
                numbers.append(kind)
                for point in points:
                    numbers.extend(point)
    with open(path, "wb") as file:
        numbers.tofile(file)

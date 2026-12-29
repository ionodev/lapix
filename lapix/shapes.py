"""The shapes that the library makes itself, as .ply files, and .obj files turned into them. The game and the editor draw the same ones."""
import math
import struct


def ply(corners, triangles):
    """corners: (place, normal, (u, v)), with y upwards. In the file z goes up."""
    head = ["ply", "format binary_little_endian 1.0", "element vertex %d" % len(corners)] + ["property float " + n for n in ("x", "y", "z", "nx", "ny", "nz", "u", "v")]
    head += ["element face %d" % len(triangles), "property list uchar int vertex_indices", "end_header", ""]
    data = "\n".join(head).encode() + b"".join(struct.pack("<8f", x, z, y, a, c, b, *uv) for (x, y, z), (a, b, c), uv in corners)
    return data + b"".join(struct.pack("<B3i", 3, *t) for t in triangles)


def sheet(rows, columns, at):
    """A surface from a grid of corners. at(row, column) gives (place, normal, uv); its front is where rows go up and columns to the right."""
    corners = [at(r, c) for r in range(rows + 1) for c in range(columns + 1)]
    n = lambda r, c: r * (columns + 1) + c
    return corners, [t for r in range(rows) for c in range(columns) for t in ((n(r, c), n(r + 1, c + 1), n(r + 1, c)), (n(r, c), n(r, c + 1), n(r + 1, c + 1)))]


def join(*parts):
    corners, triangles = [], []
    for more, faces in parts:
        triangles += [tuple(i + len(corners) for i in t) for t in faces]
        corners += more
    return ply(corners, triangles)


def turned(profile, detail):
    """A turned shape. profile: (height, half as wide, (outwards, upwards)) from the bottom up."""
    def at(r, c):
        t = 2 * math.pi * c / detail
        y, wide, (out, up) = profile[r]
        x, z = math.sin(t), -math.cos(t)
        return (x * wide, y, z * wide), (x * out, up, z * out), (c / detail, 1 - r / (len(profile) - 1))
    return sheet(len(profile) - 1, detail, at)


def box():
    """10 on each side: its size stretches it."""
    out = []
    for n, across, up in (((0, 0, -1), (1, 0, 0), (0, 1, 0)), ((0, 0, 1), (-1, 0, 0), (0, 1, 0)), ((1, 0, 0), (0, 0, 1), (0, 1, 0)), ((-1, 0, 0), (0, 0, -1), (0, 1, 0)), ((0, 1, 0), (1, 0, 0), (0, 0, 1)), ((0, -1, 0), (1, 0, 0), (0, 0, -1))):
        out.append(sheet(1, 1, lambda r, c: (tuple(5 * (a + (2 * c - 1) * b + (2 * r - 1) * d) for a, b, d in zip(n, across, up)), n, (c, 1 - r))))
    return join(*out)


def obj(text):
    """A plain .obj file. Its x is mirrored."""
    places, turns, spots, corners, known, triangles = [], [], [], [], {}, []
    for line in text.splitlines():
        word, *rest = line.split() or [""]
        if word == "v": places.append((-float(rest[0]), float(rest[1]), float(rest[2])))
        elif word == "vn": turns.append((-float(rest[0]), float(rest[1]), float(rest[2])))
        elif word == "vt": spots.append((float(rest[0]), 1 - float(rest[1])))
        elif word == "f":
            face = []
            for one in rest:
                if one not in known:
                    v, t, n = (one.split("/") + ["", ""])[:3]
                    pick = lambda all_, k, usual: all_[int(k) - 1 if int(k) > 0 else int(k)] if k else usual
                    known[one] = len(corners)
                    corners.append((pick(places, v, None), pick(turns, n, (0, 1, 0)), pick(spots, t, (0, 0))))
                face.append(known[one])
            triangles += [(face[0], face[k], face[k + 1]) for k in range(1, len(face) - 1)]
    return ply(corners, triangles)


def sphere(radius, detail=24):
    half = max(4, detail // 2)
    ring = [math.pi * r / half for r in range(half + 1)]
    return join(turned([(-math.cos(t) * radius, math.sin(t) * radius, (math.sin(t), -math.cos(t))) for t in ring], detail))


def cylinder(width, height, detail=24):
    w = width / 2
    return join(turned([(0, 0, (0, -1)), (0, w, (0, -1))], detail), turned([(0, w, (1, 0)), (height, w, (1, 0))], detail), turned([(height, w, (0, 1)), (height, 0, (0, 1))], detail))


def cone(width, height, detail=24):
    w, long = width / 2, math.hypot(width / 2, height)
    return join(turned([(0, 0, (0, -1)), (0, w, (0, -1))], detail), turned([(0, w, (height / long, w / long)), (height, 0, (height / long, w / long))], detail))


def plane(width, depth, tiles=20, repeat=1):
    return join(sheet(tiles, tiles, lambda r, c: (((c / tiles - 0.5) * width, 0, (r / tiles - 0.5) * depth), (0, 1, 0), (c / tiles * repeat, (1 - r / tiles) * repeat))))

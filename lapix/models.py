"""3D models and shapes as triangles, for the editor and for what the player bumps into. It reads what the engine reads: .ply, .obj and .b3d."""
import hashlib
import json
import os
import struct

import numpy as np

from . import assets, build, shapes

_FOLDER = os.path.join(build.CACHE, "models")
_VERSION = "3"                                              # Goes up when the files from triangles() change
CORNER = np.dtype([("place", "<3f4"), ("normal", "<3f4"), ("uv", "<2f4"), ("colour", "4u1")])
KINDS = {"char": "i1", "uchar": "u1", "int8": "i1", "uint8": "u1", "short": "<i2", "ushort": "<u2", "int16": "<i2", "uint16": "<u2", "int": "<i4", "uint": "<u4", "int32": "<i4", "uint32": "<u4",
         "float": "<f4", "float32": "<f4", "double": "<f8", "float64": "<f8"}


def _ply(data):
    """(corners, triangles as rows of three numbers). In the file z goes up, so the triangles go round the other way there."""
    end = data.find(b"end_header\n")
    head = data[:end].decode("ascii", "replace").splitlines()
    if end < 0 or "format binary_little_endian 1.0" not in head:
        raise ValueError("only binary .ply files can be read")
    fields, count, faces, part = [], 0, 0, ""
    for line in head:
        words = line.split()
        if words[:1] == ["element"]:
            part = words[1]
            if part == "vertex": count = int(words[2])
            elif part == "face": faces = int(words[2])
        elif words[:1] == ["property"] and part == "vertex":
            fields.append((words[2], KINDS[words[1]]))
    rows = np.frombuffer(data, np.dtype(fields), count, end + 11)
    of = lambda name, usual: rows[name] if name in rows.dtype.names else np.full(count, usual)
    corners = np.zeros(count, CORNER)
    corners["place"] = np.stack([of(n, 0) for n in ("x", "z", "y")], 1)
    corners["normal"] = np.stack([of("nx", 0), of("nz", 1), of("ny", 0)], 1)
    corners["uv"] = np.stack([of("u", 0), of("v", 0)], 1)
    corners["colour"] = np.stack([of(n, 255) for n in ("red", "green", "blue", "alpha")], 1)
    at = end + 11 + count * rows.dtype.itemsize
    if len(data) - at == faces * 13:                        # Only triangles, as nearly always
        return corners, np.frombuffer(data, np.dtype([("n", "u1"), ("i", "<3i4")]), faces, at)["i"][:, [0, 2, 1]]
    made = []
    for _ in range(faces):
        many = data[at]
        face = struct.unpack_from("<%di" % many, data, at + 1)
        made += [(face[0], face[k], face[k - 1]) for k in range(2, many)]
        at += 1 + 4 * many
    return corners, np.array(made, int).reshape(-1, 3)


def _turn(q):
    """The matrix of a turn (w, x, y, z). A .b3d file has them the other way round."""
    w, x, y, z = q / (np.linalg.norm(q) or 1) * (1, -1, -1, -1)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def _whole(at, turn):
    made = np.eye(4)
    made[:3, :3], made[:3, 3] = _turn(np.asarray(turn, float)), at
    return made


def _between(keys, frame, rest):
    """Where a bone is at a frame."""
    before, after = max((n for n in keys if n <= frame), default=None), min((n for n in keys if n > frame), default=None)
    if before is None or after is None:
        known = after if before is None else before
        return _whole(*(rest if known is None else keys[known]))
    part = (frame - before) / (after - before)
    (a, p), (b, q) = keys[before], keys[after]
    p, q = np.array(p), np.array(q)
    return _whole(np.array(a) * (1 - part) + np.array(b) * part, p * (1 - part) + (q if p @ q >= 0 else -q) * part)


def _b3d(data, frame=0):
    """(corners, triangles, how many frames, its first picture or None): a person or animal as it stands in a frame."""
    if data[:4] != b"BB3D":
        raise ValueError("not a .b3d file")
    bones, corners, triangles, bends, about = [], [], [], [], {"frames": 1, "picture": None}

    def read(at, end, me):
        while at + 8 <= end:
            kind, long = data[at:at + 4], struct.unpack_from("<i", data, at + 4)[0]
            a, b = at + 8, at + 8 + long
            if kind == b"NODE":
                a = data.index(b"\0", a) + 1
                numbers = struct.unpack_from("<10f", data, a)
                bones.append({"parent": me, "rest": (numbers[:3], numbers[6:]), "keys": {}})
                read(a + 40, b, len(bones) - 1)
            elif kind == b"MESH":
                read(a + 4, b, me)
            elif kind == b"VRTS":
                flags, sets, wide = struct.unpack_from("<3i", data, a)
                step = 3 + 3 * bool(flags & 1) + 4 * bool(flags & 2) + sets * wide
                rows = np.frombuffer(data[a + 12:b], "<f4").reshape(-1, step)
                made = np.zeros(len(rows), CORNER)
                made["place"], made["colour"], k = rows[:, :3], 255, 3
                if flags & 1:
                    made["normal"], k = rows[:, k:k + 3], k + 3
                if flags & 2:
                    made["colour"][:, :3], k = np.clip(np.round(rows[:, k:k + 3] * 255), 0, 255), k + 4
                if sets and wide >= 2:
                    made["uv"] = rows[:, k:k + 2]
                corners.append(made)
            elif kind == b"TRIS":
                triangles.append(np.frombuffer(data[a + 4:b], "<i4").reshape(-1, 3))
            elif kind == b"BONE":
                bends.append((me, np.frombuffer(data[a:b], np.dtype([("corner", "<i4"), ("much", "<f4")]))))
            elif kind == b"KEYS":
                if struct.unpack_from("<i", data, a)[0] == 5:                              # Places and turns, as figure.py writes them
                    for k in range(a + 4, b, 32):
                        numbers = struct.unpack_from("<i7f", data, k)
                        bones[me]["keys"][numbers[0] - 1] = numbers[1:4], numbers[4:]
            elif kind == b"ANIM":
                about["frames"] = max(1, struct.unpack_from("<2i", data, a)[1])
            elif kind == b"TEXS" and not about["picture"]:
                about["picture"] = data[a:data.index(b"\0", a)].decode("utf-8", "replace") or None
            at = b
    read(12, len(data), None)
    corners = np.concatenate(corners) if corners else np.zeros(0, CORNER)
    triangles = np.concatenate(triangles) if triangles else np.zeros((0, 3), int)
    if bends:
        rest, now = [], []
        for bone in bones:
            own, moved = _whole(*bone["rest"]), _between(bone["keys"], frame, bone["rest"])
            rest.append(own if bone["parent"] is None else rest[bone["parent"]] @ own)
            now.append(moved if bone["parent"] is None else now[bone["parent"]] @ moved)
        place, normal, much = np.zeros((len(corners), 3)), np.zeros((len(corners), 3)), np.zeros(len(corners))
        for bone, pairs in bends:
            move, on, part = now[bone] @ np.linalg.inv(rest[bone]), pairs["corner"], pairs["much"][:, None]
            np.add.at(place, on, (corners["place"][on] @ move[:3, :3].T + move[:3, 3]) * part)
            np.add.at(normal, on, corners["normal"][on] @ move[:3, :3].T * part)
            np.add.at(much, on, pairs["much"])
        held = much > 0
        corners["place"][held], corners["normal"][held] = place[held] / much[held, None], normal[held]
    return corners, triangles, about["frames"], about["picture"]


def read(path, frame=0):
    """The same as _b3d(), for every kind of model."""
    end = os.path.splitext(path)[1].lower()
    with open(path, "rb") as file:
        data = file.read()
    try:
        if end == ".b3d":
            corners, faces, frames, picture = _b3d(data, frame)
            return corners, faces, frames, picture and os.path.join(os.path.dirname(path), picture.replace("\\", "/"))
        if end in (".ply", ".obj"):
            return *_ply(data if end == ".ply" else shapes.obj(data.decode("ascii", "replace"))), 1, None
    except (ValueError, IndexError, KeyError, struct.error) as problem:
        raise ValueError("%s: %s" % (path, problem)) from None
    raise ValueError("%s: Lapix reads .ply, .obj and .b3d models" % path)


def _keep(key, make):
    """The file with the triangles: one line of JSON, then for every corner its place, normal, place in the picture (8 floats) and colour (4 bytes)."""
    made = os.path.join(_FOLDER, hashlib.sha1((_VERSION + key).encode()).hexdigest() + ".bin")
    if not os.path.exists(made):
        corners, faces, frames, picture = make()
        if not len(faces):
            raise ValueError("%s has no surfaces" % key.split("\n")[0])
        out = corners[faces.reshape(-1)]
        long = np.linalg.norm(out["normal"], axis=1, keepdims=True)
        out["normal"] /= np.where(long > 0, long, 1)
        low, high = (v.round(5).tolist() for v in (out["place"].min(0), out["place"].max(0)))
        head = {"parts": [{"count": len(out), "colour": [255, 255, 255], "picture": picture}], "box": low + high, "frames": frames}
        os.makedirs(_FOLDER, exist_ok=True)
        new = "%s.%d" % (made, os.getpid())
        with open(new, "wb") as file:
            file.write(json.dumps(head).encode() + b"\n" + out.tobytes())
        os.replace(new, made)
    return made


def triangles(path, frame=0):
    """The file with the triangles of a model, as it stands in a frame of its animation."""
    about = os.stat(path)
    return _keep("%s\n%s\n%d %d" % (path, frame, about.st_mtime_ns, about.st_size), lambda: read(path, frame))


def shape(kind, *numbers):
    """The same for one of the shapes in shapes.py."""
    return _keep("%s\n%s" % (kind, numbers), lambda: (*_ply(getattr(shapes, kind)(*numbers)), 1, None))


def landscape(picture, width, depth, height, repeat, detail):
    """The same for a landscape from a picture of heights."""
    text = assets.landscape(assets.landscape_grid(picture, detail), width, depth, height, repeat)
    return _keep("landscape\n" + hashlib.sha1(text.encode()).hexdigest(), lambda: (*_ply(shapes.obj(text)), 1, None))


def about(path):
    """{"parts": [...], "box": [low x, y, z, high x, y, z], "frames": n} of a file from triangles()."""
    with open(path, "rb") as file:
        return json.loads(file.readline())

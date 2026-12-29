"""People and animals that move, made from Python or by hand in Crocotile 3D, as .b3d files.

    man = Figure("man.png")
    hip = man.bone("hip", at=(0, 6, 0))
    leg = man.bone("leg", hip, at=(0.6, 6, 0))
    man.quad(corners, uv, bends=[{leg: 1}, {hip: 0.5, leg: 0.5}, {hip: 0.5, leg: 0.5}, {leg: 1}])
    man.action("walk", 1, {leg: {"turn": [(0, (30, 0, 0)), (0.5, (-30, 0, 0)), (1, (30, 0, 0))]}})
    man.save("man", "models")                              # models/man.b3d, and man.json with the frames of each action

    man.build("man", "models")                             # The same, and models/man.crocotile
    b3d("models/man.crocotile")                            # After changing that by hand in Crocotile 3D

Places are as in Crocotile 3D here: x right, y up, z towards you, which is where a figure should look. "turn" is in degrees around x, y
and z, "move" how far from the bone's usual place. A corner follows up to four bones.
"""
import json
import math
import os
import struct
import tempfile

import numpy as np

from crocotile import fresh, run, tidy

FPS = 15                                                    # Pictures per second in the .b3d file. The engine fills in the rest


class Figure:
    def __init__(self, picture):
        self.picture = os.path.abspath(picture)
        self.bones, self.tiles, self.actions = [], [], []

    def bone(self, name, parent=None, at=(0, 0, 0)):
        """at: where it turns, as a place in the whole figure."""
        self.bones.append(dict(name=name, parent=-1 if parent is None else parent, place=tuple(map(float, at))))
        return len(self.bones) - 1

    def quad(self, corners, uv, bends, colour=(1, 1, 1)):
        """Corners: bottom left, top left, top right, bottom right, seen from the front. uv: the same in the picture, 0 to 1 from the
        bottom left. bends: {bone: how much} for all corners, or one for each."""
        bends = [bends] * 4 if isinstance(bends, dict) else bends
        colours = [colour] * 4 if isinstance(colour[0], (int, float)) else colour
        self.tiles.append(([list(map(float, c)) for c in corners], [list(map(float, c)) for c in uv],
                           [[round(min(max(v, 0), 1), 3) for v in c] for c in colours],
                           [sorted(b.items(), key=lambda item: -item[1])[:4] for b in bends]))

    def action(self, name, seconds, bones):
        """bones: {bone: {"turn": [(seconds, (x, y, z)), ...], "move": [...]}}. The last picture should be like the first if it repeats."""
        tracks = {}
        for number, what in bones.items():
            parent = self.bones[number]["parent"]
            home = np.subtract(self.bones[number]["place"], self.bones[parent]["place"] if parent >= 0 else (0, 0, 0))
            tracks[number] = found = []
            for kind, keys in what.items():
                for axis in range(3):
                    value = (lambda v: math.radians(v)) if kind == "turn" else (lambda v, axis=axis: float(home[axis] + v))
                    found.append(("rotation" if kind == "turn" else "position", "xyz"[axis], [(round(t, 4), value(v[axis])) for t, v in keys]))
        self.actions.append(dict(name=name, seconds=seconds, bones=tracks))

    def save(self, name, folder):
        """Writes name.b3d and name.json right away, without Crocotile 3D."""
        bones, corners = [], []
        for number, b in enumerate(self.bones):
            home = np.subtract(b["place"], self.bones[b["parent"]]["place"]) if b["parent"] >= 0 else b["place"]
            actions = []
            for action in self.actions:
                kinds = {}
                for kind, axis, keys in action["bones"].get(number, ()):
                    kinds.setdefault(kind, []).append(dict(component=axis, keys=[dict(time=t, value=v, interpolation="linear") for t, v in keys]))
                if kinds:
                    actions.append(dict(name=action["name"], properties=[dict(type=kind, tracks=tracks) for kind, tracks in kinds.items()]))
            bones.append(dict(name=b["name"], parent=b["parent"], at=list(map(float, home)), turned=[0.0, 0.0, 0.0], actions=actions))
        for places, uvs, colours, bends in self.tiles:
            for n in (0, 3, 2, 0, 2, 1):
                total = sum(much for _, much in bends[n]) or 1
                corners.append((tuple(places[n]), tuple(uvs[n]), tuple(colours[n]), tuple((bone, much / total) for bone, much in bends[n])))
        os.makedirs(folder, exist_ok=True)
        return _write(bones, corners, os.path.join(folder, name))

    def build(self, name, folder):
        """The same through Crocotile 3D, which also leaves name.crocotile for changes by hand."""
        os.makedirs(folder, exist_ok=True)
        base = os.path.abspath(os.path.join(folder, name))
        bones = [dict(name=b["name"], parent=b["parent"], at=list(np.subtract(b["place"], self.bones[b["parent"]]["place"]) if b["parent"] >= 0
                      else b["place"])) for b in self.bones]
        fresh()
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as file:
            json.dump(dict(bones=bones, tiles=self.tiles, actions=self.actions), file)
        try:
            run("""globalThis.answer = await (async () => { const set = await croc.tileset(%s);
            const all = JSON.parse(require("fs").readFileSync(%s));
            croc.figure(%s, all.bones, all.tiles.map((tile) => [set, ...tile]), all.actions);
            return await croc.save(%s); })(); answer""" % tuple(map(json.dumps, (self.picture, file.name, name, base + ".crocotile"))))
        finally:
            os.unlink(file.name)
        tidy(base + ".crocotile", self.picture)
        return b3d(base + ".crocotile")


def _turned(x, y, z):
    """The rotation matrix of Crocotile's angles, in radians: around x first, then y and z of the turned axes."""
    (a, b), (c, d), (e, f) = ((math.cos(v), math.sin(v)) for v in (x, y, z))
    return np.array([[c * e, -c * f, d], [a * f + b * e * d, a * e - b * f * d, -b * c], [b * f - a * e * d, b * e + a * f * d, a * c]])


def _quaternion(m):
    """x, y, z, w"""
    w = math.sqrt(max(0, 1 + m[0][0] + m[1][1] + m[2][2])) / 2
    x = math.copysign(math.sqrt(max(0, 1 + m[0][0] - m[1][1] - m[2][2])) / 2, m[2][1] - m[1][2])
    y = math.copysign(math.sqrt(max(0, 1 - m[0][0] + m[1][1] - m[2][2])) / 2, m[0][2] - m[2][0])
    z = math.copysign(math.sqrt(max(0, 1 - m[0][0] - m[1][1] + m[2][2])) / 2, m[1][0] - m[0][1])
    return x, y, z, w


def _value(keys, time, usual):
    """What a track says at a time."""
    if not keys:
        return usual
    before = keys[0]
    for key in keys:
        if key["time"] >= time:
            if key is before or before["interpolation"] == "discrete" and key["time"] > time:
                return (key if key["time"] == time else before)["value"]
            part = (time - before["time"]) / (key["time"] - before["time"])
            return before["value"] + (key["value"] - before["value"]) * part
        before = key
    return before["value"]


def read(path):
    """The bones, triangles and actions of the first object with bones in a .crocotile file."""
    with open(path) as file:
        project = json.load(file)
    objects, bones, order = {}, [], {}

    def visit(entries, parent):
        for entry in entries:
            here = parent
            if entry["type"] == "object":
                objects[entry["name"]] = entry
            elif entry["type"] == "bone":
                here = order[int(entry["num"])] = len(bones)
                bones.append(dict(name=entry["name"], parent=parent, at=entry["position"], turned=entry["rotation"][:3],
                                  actions=(entry.get("animation") or {}).get("actions", [])))
            visit(entry.get("content") or [], here)

    visit(project["prefabs"], -1)
    skinned = [o for o in objects.values() if o["properties"]["skin"]["enabled"]]
    if not skinned or not bones:
        raise ValueError("there is no object with bones in " + path)
    corners = []                                            # place, uv, colour, bends; three for each triangle
    for tile in skinned[0]["object"]:
        middle = tile["position"]
        for face, uvs in zip(tile["faces"], tile["uvs"]):
            for corner, uv in zip(face[:3], uvs):
                v, c, bend = tile["vertices"][corner], tile["colors"][corner], tile["vertexBone"][corner]
                bends = [(order[i], w) for i, w in zip(bend["id"], bend["weight"]) if w > 0 and i in order]
                total = sum(w for _, w in bends) or 1
                corners.append(((v["x"] + middle["x"], v["y"] + middle["y"], v["z"] + middle["z"]), (uv["x"], uv["y"]), (c["r"], c["g"], c["b"]),
                                tuple((i, w / total) for i, w in bends) or ((0, 1.0),)))
    return bones, corners


def posed(path, action, time):
    """The triangles of a figure in the middle of an action, as numbers (triangles, 3, 3). For drawing its shadow, for example."""
    bones, corners = read(path)
    rest, now = [], []
    for bone in bones:
        for whole, moves in ((rest, False), (now, True)):
            at, turned = list(bone["at"]), list(bone["turned"])
            for one in bone["actions"] if moves else ():
                for prop in one["properties"] if one["name"] == action else ():
                    target = {"position": at, "rotation": turned}.get(prop["type"])
                    for track in prop["tracks"] if target is not None else ():
                        axis = "xyz".index(track["component"])
                        target[axis] = _value(sorted(track["keys"], key=lambda k: k["time"]), time, target[axis])
            m = np.eye(4)
            m[:3, :3], m[:3, 3] = _turned(*turned), at
            whole.append(whole[bone["parent"]] @ m if bone["parent"] >= 0 else m)
    moved = [a @ np.linalg.inv(b) for a, b in zip(now, rest)]
    out = [sum(w * (moved[i] @ (*place, 1))[:3] for i, w in bends) for place, _, _, bends in corners]
    return np.array(out).reshape(-1, 3, 3)


def b3d(path, sharp=75):
    """Writes the .b3d file of a .crocotile file next to it, and a .json with the frames of its actions. sharp: edges that turn more than
    this many degrees stay sharp, others look round."""
    return _write(*read(path), os.path.splitext(path)[0], sharp)


def _write(bones, corners, base, sharp=75):
    places = np.array([c[0] for c in corners]).reshape(-1, 3, 3)
    keep = np.linalg.norm(np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]), axis=1) > 1e-7
    faces = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
    around, limit = {}, math.cos(math.radians(sharp))
    for n in np.flatnonzero(keep):
        for place in places[n]:
            around.setdefault(tuple(np.round(place, 3)), []).append(faces[n])
    vertices, known, triangles = [], {}, []
    for n in np.flatnonzero(keep):
        own, three = faces[n] / np.linalg.norm(faces[n]), []
        for place, uv, colour, bends in corners[n * 3:n * 3 + 3]:
            normal = sum(f for f in around[tuple(np.round(place, 3))] if f @ own > limit * np.linalg.norm(f))
            normal = normal / (np.linalg.norm(normal) or 1)
            key = tuple(np.round(place, 4)), tuple(np.round(normal, 2)), tuple(np.round(uv, 5)), colour, bends
            if key not in known:
                known[key] = len(vertices)
                vertices.append((place, normal, uv, colour, bends))
            three.append(known[key])
        triangles.append((three[0], three[2], three[1]))    # Turning z around turns the front to the back
    names, lengths = [], {}
    for bone in bones:
        for action in bone["actions"]:
            if action["name"] not in names:
                names.append(action["name"])
            times = [k["time"] for p in action["properties"] for t in p["tracks"] for k in t["keys"]]
            lengths[action["name"]] = max([lengths.get(action["name"], 0), *times])
    frames, first = {}, 0
    for name in names:
        count = max(1, round(lengths[name] * FPS))
        frames[name] = [first, first + count]
        first += count + 1

    chunk = lambda name, data: name + struct.pack("<i", len(data)) + data
    text = lambda s: s.encode() + b"\0"

    def pose(bone, name, time):
        at, turned = list(bone["at"]), list(bone["turned"])
        for action in bone["actions"]:
            for prop in action["properties"] if action["name"] == name else ():
                target = {"position": at, "rotation": turned}.get(prop["type"])
                for track in prop["tracks"] if target is not None else ():
                    axis = "xyz".index(track["component"])
                    target[axis] = _value(sorted(track["keys"], key=lambda k: k["time"]), time, target[axis])
        x, y, z, w = _quaternion(_turned(*turned))
        return struct.pack("<3f", at[0], at[1], -at[2]), struct.pack("<4f", w, x, y, -z)      # Turned around z, and the other way round

    def node(number):
        bone = bones[number]
        at, turned = pose(bone, None, 0)
        data = text(bone["name"]) + at + struct.pack("<3f", 1, 1, 1) + turned
        data += chunk(b"BONE", b"".join(struct.pack("<if", v, w) for v, vertex in enumerate(vertices) for i, w in vertex[4] if i == number))
        if names:
            data += chunk(b"KEYS", struct.pack("<i", 5) + b"".join(
                struct.pack("<i", frames[name][0] + f + 1) + b"".join(pose(bone, name, f / FPS))
                for name in names for f in range(frames[name][1] - frames[name][0] + 1)))
        return chunk(b"NODE", data + b"".join(node(n) for n, b in enumerate(bones) if b["parent"] == number))

    points = b"".join(struct.pack("<12f", x, y, -z, nx, ny, -nz, *colour, 1, u, 1 - v)
                      for (x, y, z), (nx, ny, nz), (u, v), colour, _ in vertices)
    mesh = struct.pack("<i", -1) + chunk(b"VRTS", struct.pack("<3i", 3, 1, 2) + points)
    mesh += chunk(b"TRIS", struct.pack("<i", -1) + b"".join(struct.pack("<3i", *t) for t in triangles))
    whole = text("figure") + struct.pack("<10f", 0, 0, 0, 1, 1, 1, 1, 0, 0, 0) + chunk(b"MESH", mesh)
    whole += chunk(b"ANIM", struct.pack("<iif", 0, max(first, 1), FPS))
    whole += b"".join(node(n) for n, bone in enumerate(bones) if bone["parent"] < 0)
    with open(base + ".b3d", "wb") as file:
        file.write(chunk(b"BB3D", struct.pack("<i", 1) + chunk(b"NODE", whole)))
    with open(base + ".json", "w") as file:
        json.dump(dict(fps=FPS, triangles=len(triangles), vertices=len(vertices), actions=frames), file, indent=1)
    return base


if __name__ == "__main__":
    import sys
    for name in sys.argv[1:]:
        print(b3d(name) + ".b3d")

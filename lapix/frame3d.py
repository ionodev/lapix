"""Levels: the files of the level editor, and how they become a World.

A .frame3d file is JSON: "world" (colours, light, fog), "camera", "player", "materials", "objects" (what there is, by name) and
"things" (where each of them stands; an object can stand in many places).

A script can write such a file too, and people can still move things in it: merge() brings both together. What it needs for that:
"id" of a thing stays the same each time the script runs. "light" of a thing is worked out by the script and never counts as somebody's change.
"fixed" objects, such as houses, can't be chosen in the editor. "made_by" is the script, which the editor runs after saving."""
import json
import math
import os
import re

from . import assets, models, solids

# What every kind of object has, with what a new one starts with. The editor makes its fields from this
KINDS = {
    "box": {"size": [10, 10, 10]},
    "sphere": {"radius": 5},
    "cylinder": {"width": 10, "height": 10},
    "cone": {"width": 10, "height": 10},
    "ground": {"width": 200, "depth": 200, "repeat": 1},
    "model": {"file": "", "animated": False},
    "terrain": {"file": "", "width": 400, "depth": 400, "height": 40, "repeat": 10, "detail": 64},
    "water": {"width": 100, "depth": 100, "waves": 1},
    "billboard": {"width": 10, "height": 10},
    "light": {"colour": [255, 255, 255], "reach": 500, "cone": 0, "sun": False},
    "particles": {"amount": 50, "seconds": [0.5, 1], "speed": 20, "direction": [0, 1, 0], "spread": 15, "size": [2, 4],
                  "colours": [[255, 255, 255], [255, 255, 255]], "area": [0, 0, 0], "gravity": 0, "fade": 0.3},
    "text": {"words": "Text", "size": 20, "colour": [255, 255, 255], "bold": True},
    "marker": {},
}
PAINTED = ("box", "sphere", "cylinder", "cone", "ground", "model", "terrain", "water", "billboard", "particles")
SOLID = ("box", "sphere", "cylinder", "cone", "ground", "model", "terrain")
MATERIAL = {"colour": [255, 255, 255], "picture": "", "shiny": 0, "glow": [0, 0, 0], "lit": True, "blend": "", "repeat": True,
            "pixels": False, "both_sides": False}
WORLD = {"background": [120, 170, 230], "ambient": [110, 110, 110], "fog": None, "smooth_edges": 4, "far": 5000, "sky": "", "gravity": -80}
# What an object can have besides, only written down if it does:
#   "hidden": invisible at the start. "absent": not there at the start, only when events create it. "values": {name: number, text, true or false}
#   "movements": [{"kind": ..., settings of engine/python/movements.py}]. "animations": {name: [first frame, last frame, frames in a second, again and again]}
#   "body": {"kind": "falls", "weight": 1, "bounce": 0, "grip": 0.5, "shape": "box"}. "force": {"kind": "blow", "pull" or "carry", "strength": 100, "reach": 60, "way": "up", "off": True}. "qualifiers": [names]. "events": [event lists of its behaviour]
MOVEMENTS = "static", "ball", "path", "mouse", "eight", "race", "platform", "circle", "vector", "chase"
PLAYER = {"on": True, "figure": "", "distance": 45, "speed": 30, "run": 60, "jump": 60, "gravity": 150, "height": 14, "step": 4, "turning": 0.12}
SOLID_NAME = "Solid shapes"


def new():
    """An empty 3D frame: a floor and a lamp."""
    return complete({
        "materials": {"grey": {"colour": [150, 155, 160]}},
        "objects": {"Floor": {"kind": "ground", "material": "grey", "solid": "still"}, "Lamp": {"kind": "light"}},
        "things": [{"object": "Floor", "at": [0, 0, 0]}, {"object": "Lamp", "at": [40, 80, -40]}]})


def complete(data):
    """Fills in everything that a file leaves out, and complains about what can't be right."""
    fill = lambda usual, given: {**json.loads(json.dumps(usual)), **(given or {})}
    made = {"world": fill(WORLD, data.get("world")), "camera": fill({"at": [0, 14, -80], "turned": [0, 0]}, data.get("camera")),
            "player": fill(PLAYER, data.get("player")), "materials": {}, "objects": {}, "things": []}
    for name, material in data.get("materials", {}).items():
        made["materials"][name] = fill(MATERIAL, material)
    for name, thing in data.get("objects", {}).items():
        if thing.get("kind") not in KINDS:
            raise ValueError("%s: there is no kind %r" % (name, thing.get("kind")))
        if thing.get("material") and thing["material"] not in made["materials"]:
            raise ValueError("%s: there is no material %r" % (name, thing["material"]))
        usual = {"kind": "", **({"material": ""} if thing["kind"] in PAINTED else {}), **({"solid": ""} if thing["kind"] in SOLID else {})}
        made["objects"][name] = fill({**usual, **KINDS[thing["kind"]]}, thing)
        for move in thing.get("movements", ()):
            if move.get("kind") not in MOVEMENTS:
                raise ValueError("%s: there is no movement %r" % (name, move.get("kind")))
    for thing in data.get("things", []):
        if thing.get("object") not in made["objects"]:
            raise ValueError("there is no object %r" % (thing.get("object"),))
        made["things"].append(fill({"object": "", "at": [0, 0, 0], "turned": [0, 0, 0], "scale": [1, 1, 1]}, thing))
    return {**made, **{key: data[key] for key in ("made_by", "replaced") if data.get(key)}}


_GONE = object()


def _merge(base, mine, theirs, note):
    """One value or group of settings. Where both changed the same thing, theirs counts."""
    if all(isinstance(v, dict) for v in (base, mine, theirs)):
        made = {}
        for key in [*theirs, *(k for k in mine if k not in theirs)]:
            if key == "light":
                value = theirs.get(key, mine.get(key))
            else:
                value = _merge(base.get(key, _GONE), mine.get(key, _GONE), theirs.get(key, _GONE), lambda way, a, b, key=key: note([key, *way], a, b))
            if value is not _GONE:
                made[key] = value
        return made
    if mine == theirs or theirs == base:
        return mine
    if mine != base:
        note([], mine, theirs)
    return theirs


def _named(data):
    """Its groups, with things by their id. Things without one count by their object and which of them they are."""
    things, count = {}, {}
    for thing in data["things"]:
        n = count[thing["object"]] = count.get(thing["object"], 0) + 1
        key = thing.get("id") or "%s #%d" % (thing["object"], n)
        while key in things:
            key += "+"
        things[key] = thing
    return {**{key: data[key] for key in ("world", "camera", "player", "materials", "objects")}, "things": things}


def merge(base, mine, theirs):
    """Brings two versions of a frame together that both come from base. Gives the frame, and a list of what of mine theirs replaced:
    [{"what": "things", "name": ..., "setting": ..., "yours": ..., "now": ...}]"""
    base, mine, theirs = complete(base), complete(mine), complete(theirs)
    a, b, c, made, replaced = _named(base), _named(mine), _named(theirs), {}, []
    dark = lambda thing: {k: v for k, v in thing.items() if k != "light"} if isinstance(thing, dict) else thing
    for group in a:
        def note(way, yours, now, name=None):
            replaced.append({"what": group, "name": name or way[0], "setting": " ".join(way if name else way[1:]),
                             "yours": None if yours is _GONE else yours, "now": None if now is _GONE else now})
        if group in ("world", "camera", "player"):
            made[group] = _merge(a[group], b[group], c[group], note)
            continue
        made[group] = {}
        for name in [*c[group], *(k for k in b[group] if k not in c[group])]:
            old, yours, now = (side[group].get(name, _GONE) for side in (a, b, c))
            if now is _GONE:                                                  # They removed it, or you made it
                if old is _GONE:
                    made[group][name] = yours
                elif dark(yours) != dark(old):
                    note([], yours, _GONE, name)
            elif yours is _GONE:                                              # You removed it, or they made it
                if old is _GONE or dark(now) != dark(old):
                    made[group][name] = now
                    if old is not _GONE:
                        note([], _GONE, now, name)
            else:
                made[group][name] = _merge({} if old is _GONE else old, yours, now, lambda way, y, n, name=name: note(way, y, n, name))
    for thing in made["things"].values():                                     # Nothing may stand there without its object
        for side in (b, c):
            if thing["object"] not in made["objects"] and thing["object"] in side["objects"]:
                made["objects"][thing["object"]] = side["objects"][thing["object"]]
    for thing in made["objects"].values():
        for side in (b, c):
            if thing.get("material") and thing["material"] not in made["materials"] and thing["material"] in side["materials"]:
                made["materials"][thing["material"]] = side["materials"][thing["material"]]
    made["things"] = list(made["things"].values())
    return complete({**made, **{key: theirs[key] for key in ("made_by", "replaced") if theirs.get(key)}}), replaced


def load(path):
    with open(path, encoding="utf-8") as file:
        return complete(json.load(file))


def text(data):
    """The file's text: one line for each thing, so that git shows what changed. What is as usual is left out."""
    data = complete(data)
    line = lambda value: json.dumps(value, ensure_ascii=False)
    without = lambda value, usual: {k: v for k, v in value.items() if k not in usual or v != usual[k]}
    rows = lambda values: "{\n" + ",\n".join("  %s: %s" % (line(k), line(v)) for k, v in values.items()) + "\n }" if values else "{}"
    objects = {name: without(o, {**KINDS[o["kind"]], "material": "", "solid": ""}) for name, o in data["objects"].items()}
    things = [without(t, {"turned": [0, 0, 0], "scale": [1, 1, 1]}) for t in data["things"]]
    return "{\n" + ",\n".join([
        ' "format": 1', *(' "%s": %s' % (key, line(data[key])) for key in ("made_by", "replaced") if key in data), ' "world": ' + line(without(data["world"], WORLD)), ' "camera": ' + line(data["camera"]),
        ' "player": ' + line(without(data["player"], PLAYER)),
        ' "materials": ' + rows({name: without(m, MATERIAL) for name, m in data["materials"].items()}),
        ' "objects": ' + rows(objects),
        ' "things": ' + ("[\n" + ",\n".join("  " + line(t) for t in things) + "\n ]" if things else "[]")]) + "\n}\n"


def shape(thing, folder):
    """The triangles of an object, in a file from models.triangles(). None for lamps and such."""
    kind = thing["kind"]
    if kind == "box":
        return models.shape("box")                                        # 10 on each side: its size stretches it
    if kind == "sphere":
        return models.shape("sphere", thing["radius"], 24)
    if kind in ("cylinder", "cone"):
        return models.shape(kind, thing["width"], thing["height"], 24)
    if kind == "ground":
        return models.shape("plane", thing["width"], thing["depth"], 20, thing["repeat"])
    if kind == "water":
        return models.shape("plane", thing["width"], thing["depth"], 30, 1)
    if kind == "model" and thing["file"]:
        return models.triangles(os.path.join(folder, thing["file"]))
    if kind == "terrain" and thing["file"]:
        return models.landscape(os.path.join(folder, thing["file"]), *(thing[k] for k in ("width", "depth", "height", "repeat", "detail")))


def _corners(thing, folder):
    """What the player walks on, with as few triangles as possible."""
    kind = thing["kind"]
    if kind == "box":
        return solids.box(*thing["size"])
    if kind == "ground":
        return solids.ground(thing["width"], thing["depth"])
    if kind == "sphere":
        return solids.sphere(thing["radius"])
    if kind in ("cylinder", "cone"):
        return solids.cylinder(thing["width"], thing["height"], kind == "cylinder")
    made = shape(thing, folder)
    return solids.model(made) if made else []


def _solid(data, folder):
    made, known = [], {}
    for thing in data["things"]:
        name = thing["object"]
        if data["objects"][name].get("solid") != "still":
            continue
        if name not in known:
            known[name] = _corners(data["objects"][name], folder)
        corners = list(solids.placed(known[name], thing["at"], thing["turned"], thing["scale"]))
        if math.prod(thing["scale"]) < 0:                                     # Mirrored: the other way round again
            corners = [corners[n + k] for n in range(0, len(corners), 3) for k in (0, 2, 1)]
        made += corners
    return made


def build(frame, data, folder):
    """Makes the World of a frame."""
    from .game import World
    data = complete(data)
    settings = dict(data["world"])
    sky, _ = settings.pop("sky"), settings.pop("gravity")
    settings["fog"] = tuple(settings["fog"]) if settings["fog"] else None
    world = World(frame, **{k: tuple(v) if isinstance(v, list) else v for k, v in settings.items()})
    in_folder = lambda path: os.path.join(folder, path)
    for material, look in data["materials"].items():
        world.add_material(material, **{**look, "colour": tuple(look["colour"]), "picture": in_folder(look["picture"]) if look["picture"] else None,
                                        "glow": tuple(look["glow"]) if any(look["glow"]) else None, "blend": look["blend"] or None})
    if sky:
        world.add_sky(assets.skybox(in_folder(sky)))
    at, (pitch, yaw) = data["camera"]["at"], (math.radians(a) for a in data["camera"]["turned"])
    world.camera.look(tuple(at), (at[0] + math.sin(yaw) * math.cos(pitch) * 10, at[1] + math.sin(pitch) * 10, at[2] + math.cos(yaw) * math.cos(pitch) * 10))

    solid = []
    for name_, thing in data["objects"].items():
        places = [{"at": t["at"], "turned": t["turned"], "scale": t["scale"]} for t in data["things"] if t["object"] == name_]
        made = _add(world, name_, thing, None if thing.get("absent") else places or None, folder)
        _more(world, name_, thing, made)
        if thing.get("solid") == "moves":
            solid.append(name_)
    if data["world"]["gravity"] != -80:
        world.set_gravity(0, data["world"]["gravity"], 0)
    corners = _solid(data, folder)
    if corners:
        file = _file_name(frame.name) + ".solid"
        frame.project.companions[file] = solids.solid_file(corners)
        shapes = world.add_empty(SOLID_NAME)
        shapes.ground = file
        solid.append(SOLID_NAME)
    world.solid = [world[name_] for name_ in solid]
    player = dict(data["player"])
    if player.pop("on") and world.solid:
        figure, distance = player.pop("figure"), player.pop("distance")
        player["run"] = player["run"] or None
        if figure:
            world.third_person(figure, *(thing for thing in world.solid if thing.name != figure), distance=distance, **player)
        else:
            world.first_person(*world.solid, **player)
    return world


def _more(world, name, thing, made):
    """What an object has besides its shape."""
    game = world.frame.project
    if thing.get("hidden"):
        made.how["hidden"] = True
    if thing.get("movements"):
        game.moves.setdefault("movements", {})[name] = thing["movements"]
    if thing.get("animations"):
        game.moves.setdefault("animations", {})[name] = thing["animations"]
    if thing.get("body"):
        body = dict(thing["body"])
        world.add_body(name, body.get("kind", "falls"), body.get("shape", "box"), body.get("weight", 1), body.get("bounce", 0), body.get("grip", 0.5))
    if thing.get("force"):
        game.moves.setdefault("forces", {})[name] = thing["force"]
    for value, first in (thing.get("values") or {}).items():
        game.start_values[name, value] = first
    for one in thing.get("qualifiers", ()):
        game.qualifiers.setdefault(one, []).append(name)
    game.behaviours += [(world, name, file) for file in thing.get("events", ())]


def _file_name(name): return re.sub(r"[^\w-]+", "_", name)


def _own_look(world, picture, folder):
    """The material of a model that has none: the picture that its file names, and otherwise only the colours in its corners."""
    inside = bool(picture) and os.path.isfile(picture) and not os.path.relpath(picture, folder).startswith("..")
    name = "own look" + (" " + os.path.relpath(picture, folder).replace(os.sep, "/") if inside else "")
    if name not in world.materials:
        world.add_material(name, picture=picture if inside else None, blend="cutout" if inside else None)
    return name


def _add(world, name, thing, at, folder):
    kind, material = thing["kind"], thing.get("material") or None
    if kind == "box":
        return world.add_box(name, tuple(thing["size"]), at, material)
    if kind == "sphere":
        return world.add_sphere(name, thing["radius"], at, material)
    if kind in ("cylinder", "cone"):
        return getattr(world, "add_" + kind)(name, thing["width"], thing["height"], at, material)
    if kind == "ground":
        return world.add_ground(name, thing["width"], thing["depth"], at, material, thing["repeat"])
    if kind == "model":
        if not thing["file"]:
            raise ValueError("%s: choose the model's file" % name)
        about = models.about(shape(thing, folder))
        material = material or _own_look(world, about["parts"][0]["picture"], folder)
        low, high = about["box"][:3], about["box"][3:]
        return world.add_model(name, thing["file"], at, material, box=tuple(b - a for a, b in zip(low, high)), animated=thing["animated"])
    if kind == "terrain":
        if not thing["file"]:
            raise ValueError("%s: choose a picture with its heights" % name)
        return world.add_terrain(name, os.path.join(folder, thing["file"]), thing["width"], thing["depth"], thing["height"], at, material,
                                 thing["repeat"], thing["detail"], _file_name(world.frame.name + "-" + name) + ".obj")
    if kind == "water":
        return world.add_water(name, thing["width"], thing["depth"], at, material, thing["waves"])
    if kind == "billboard":
        return world.add_billboard(name, thing["width"], thing["height"], at, material)
    if kind == "light":
        if not (thing["cone"] or thing["sun"]):
            return world.add_light(name, at, tuple(thing["colour"]), thing["reach"])
        # In the editor it shines down until somebody turns it
        lamp = world.add_light(name, at, tuple(thing["colour"]), thing["reach"], cone=thing["cone"], sun=thing["sun"])
        for place, given in zip(lamp.how["places"], at or ()):
            pitch, yaw, roll = given["turned"]
            place["turned"] = pitch + 90, yaw, roll
        return lamp
    if kind == "particles":
        return world.add_particles(name, at, material, thing["amount"], tuple(thing["seconds"]), thing["speed"], tuple(thing["direction"]),
                                   thing["spread"], tuple(thing["size"]), tuple(tuple(c) for c in thing["colours"]),
                                   tuple(thing["area"]) if any(thing["area"]) else None, thing["gravity"], thing["fade"])
    if kind == "text":
        return world.add_text(name, thing["words"], at, thing["size"], tuple(thing["colour"]), thing["bold"])
    return world.add_empty(name, at)

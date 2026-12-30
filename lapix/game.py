"""What a game is made of: Game, World and everything in it. They fill a project file for the engine in engine/:

    game = Game("Evening", 960, 720, ps1=True)
    world = World(game.frame, background=(74, 60, 66), fog=(120, 620))

game.write(folder) makes game.json and everything beside it. What the engine can't do yet is a NotYet that says so."""
import json
import math
import os
import re
import sys

from . import debug as debugging
from . import assets, bodies, build, frame3d, joins, live, ps1, shapes, system

FORMAT = 1
REPORT_KEYS = {**{"f%d" % n: 0x6F + n for n in range(1, 13)}, "insert": 0x2D, "home": 0x24, "end": 0x23, "page up": 0x21, "page down": 0x22, "left of 1": 0xC0}       # Those that nobody needs for writing
LIBRARY = os.path.dirname(os.path.abspath(__file__)) + os.sep
VIEW = 72                                                    # Degrees from the top of the picture to its bottom


class NotYet(ValueError):
    """Something that Lapix can't do yet."""


def _origin(folder):
    """The line of the game's own code that is running, such as game.py:12."""
    frame = sys._getframe(1)
    while frame and os.path.abspath(frame.f_code.co_filename).startswith(LIBRARY):
        frame = frame.f_back
    if not frame:
        return None
    path = os.path.relpath(os.path.abspath(frame.f_code.co_filename), folder).replace(os.sep, "/")
    return "%s:%d" % (os.path.basename(path) if path.startswith("../") else path, frame.f_lineno)


def _caller():
    """The file of the game's own code that is running."""
    frame = sys._getframe(1)
    while frame and os.path.abspath(frame.f_code.co_filename).startswith(LIBRARY):
        frame = frame.f_back
    return frame and frame.f_code.co_filename


class Thing:
    """Something in the world, as the rules know it by its name."""
    still = False
    made = None                                             # Where it comes from: game.py:12, or a level's file

    def __init__(self, name, **how):
        self.name, self.how = name, how
        self.box = how.get("box", (0, 0, 0))

    def __repr__(self):
        return "<%s>" % self.name

    @property
    def ground(self):
        """The file with its floors and walls, or ""."""
        return self.how.get("solid") or ""

    @ground.setter
    def ground(self, file):
        self.how["solid"] = file or None


class Camera(Thing):
    eye, target, heading = (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0, 0)

    def look(self, from_, at):
        """Where the camera is when the game starts, and the point it looks at."""
        self.eye, self.target = tuple(map(float, from_)), tuple(map(float, at))
        across, up, along = (b - a for a, b in zip(from_, at))
        self.heading = math.degrees(math.atan2(across, along)), math.degrees(math.atan2(up, math.hypot(across, along)))
        return self


class Python:
    """The rules. They reach everything in the world by themselves, so nothing has to be given to them."""

    def __init__(self, name, script, origin=None, where=None):
        """origin: (line, file) where the script begins. where: for a script that something else was made into, line -> (file, line)."""
        self.name, self.script, self.origin, self.where = name, script, origin, where


class Sound:
    def __init__(self, name, file):
        self.name, self.file = name, file


class Frame:
    """A level of the game: World(frame) fills it."""
    level = None                                            # The file of the level that is being loaded

    def __init__(self, game, name, size, prefix=""):
        self.project, self.name, self.size, self.prefix = game, name, size, prefix         # prefix: of its own files. The first level has none
        self.objects, self.scripts, self.full_screen = [], [], ""

    def add_fullscreen(self, key="F11", at_start=True):
        """The game fills the screen. key: what switches between that and a window. at_start: whether it begins that way."""
        self.full_screen = "\nlapix.fill_screen(%d, %d, %r)\n" % (*self.size, key)
        self.project.starts_full = at_start


# Names that WGSL keeps for itself
WGSL_WORDS = set("alias break case const const_assert continue continuing default diagnostic discard else enable false fn for if let loop override requires return struct switch true var while target".split())


class World:
    """The world of a game: a camera, materials and everything that is in it. x goes right, y up, z away; angles are in degrees."""

    def __init__(self, frame, background=(120, 170, 230), ambient=(110, 110, 110), fog=None, smooth_edges=0, far=5000, fog_changes=False):
        """ambient: light that comes from everywhere. fog: (start distance, end distance), in the background's colour.
        smooth_edges: 0, or 4 for smooth ones. far: how far the camera sees. fog_changes: lapix.fog() can change it, in games with ps1=True."""
        self.frame, self.background, self.ambient, self.fog, self.far, self.fog_changes = frame, background, ambient, fog, far, bool(fog and fog_changes)
        self.camera, self.things, self.materials, self.sky = Camera("Camera"), [], {}, None
        self.things.append(self.camera)
        frame.objects.append(self.camera)
        self._walk, self._panels, self._light, self._joints = None, [], set(), []
        self.scenery, self.bodies, self.ghosts, self.unfinished = [], {}, False, False
        self.falling, self.gravity = {}, (0, -80, 0)
        game = frame.project
        self.smooth, self.ps1 = smooth_edges, None
        if game.ps1:
            self.ps1 = ps1.Look(self, strict=game.ps1 != "warn", draft=game.ps1 == "draft")
        game.worlds.append(self)
        game.worlds.sort(key=lambda world: game.frames.index(world.frame))

    def __getitem__(self, name):
        for thing in self.things:
            if thing.name == name:
                return thing
        raise KeyError("there is no %r here, only: %s" % (name, ", ".join(sorted(t.name for t in self.things))))

    def _file(self, path):
        if path[:1] in "/\\" or ":" in path:
            raise ValueError("give the path from the game's own folder, not %s" % path)
        self.frame.project.used_files.append(path)
        return path.replace("\\", "/")

    def _companion(self, name, content):
        self.frame.project.companions.setdefault(name, content)
        return name

    def _index(self, material):
        if material not in self.materials:
            raise ValueError("there is no material %r: use add_material() first" % material)
        return material

    def add_material(self, name, colour=(255, 255, 255), picture=None, shiny=0, glow=None, lit=True, blend=None, repeat=True, pixels=False, both_sides=False, fog=True, flow=None, shader=None, values=None):
        """What a surface looks like. picture: a file, or a picture made with PIL.

        shiny: 0 to 128. glow: a colour it gives by itself. lit: False ignores the lights. blend: "add" for fire and light,
        "picture" to see through the picture's transparent parts, "cutout" for sharp holes like leaves.
        both_sides: also show the back of a surface. fog=False: the fog doesn't hide it, for the lights of a city far away.
        flow: (across, down): how much of its picture runs by in a second, for running water or a belt.
        pixels: with ps1=True, its dots are never averaged at a distance, for pictures that are chosen for each distance, such as faces.
        shader: a piece of WGSL of the game's own, a file or the text itself, with  fn own(here: Here) -> Here  for the colour of each dot, or
        fn own_corner(corner: Corner) -> vec3f  to move its corners. values: {name: a number or 2 to 4 numbers} that it reads as value.name, and
        that rules change with  lapix.materials["Water"].name = 2. Eight numbers at most. See guides/shaders.md."""
        shader, values = self._own_shader(name, shader, values)
        if name in self.materials:
            raise ValueError("there already is a material %r" % name)
        if blend not in (None, "add", "picture", "cutout"):
            raise ValueError("blend can be: add, picture, cutout")
        if blend in ("add", "picture"):
            self._light.add(name)
        self.materials[name] = dict(name=name, colour=colour, picture=picture, lit=lit, blend=blend, repeat=repeat, both_sides=both_sides, fog=fog, kind=None, flat=None, shiny=shiny, glow=glow, pixels=pixels, flow=flow and tuple(flow), shader=shader, values=values or None)
        if self.ps1:
            self.ps1.know(name, colour=colour, picture=picture, lit=lit, blend=blend, repeat=repeat, both_sides=both_sides, fog=fog)
            # A material that is needed twice takes these along
            self.ps1._materials[name].update({key: value for key, value in dict(shader=shader, values=dict(values) if shader else None, flow=flow, pixels=pixels, shiny=shiny, glow=glow).items() if value})
        return name

    def _own_shader(self, material, shader, values):
        """(its file, [(name, [numbers])]) of a game's own shader."""
        if shader is None:
            if values:
                raise ValueError("%s: values are for a shader, and it has none" % material)
            return None, None
        made = []
        for name, value in dict(values or {}).items():
            numbers = [float(v) for v in (value if isinstance(value, (tuple, list)) else [value])]
            if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name in WGSL_WORDS or name.endswith("__"):
                raise ValueError("%s: a value can't be called %r. Use small letters, digits and _, and no word of WGSL" % (material, name))
            if not 1 <= len(numbers) <= 4:
                raise ValueError("%s: the value %s needs 1 to 4 numbers" % (material, name))
            made.append((name, numbers))
        if sum(len(numbers) for _, numbers in made) > 8:
            raise ValueError("%s: a shader can have 8 numbers in its values, not %d" % (material, sum(len(numbers) for _, numbers in made)))
        if shader in self.frame.project.companions:           # The same material once more, for another kind of thing
            return shader, made
        if "\n" in shader or "{" in shader:                  # The text itself
            file = self.frame.prefix + "shader of %s.wgsl" % re.sub(r"[^\w ()-]", "_", material)
            return self._companion(file, shader.encode()), made
        if os.path.isabs(shader):                             # As levels name them
            shader = os.path.relpath(shader, self.frame.project.folder)
        self.frame.project.add_files(shader)
        return shader.replace("\\", "/"), made

    def _add(self, name, shape, at, turned=(0, 0, 0), scale=(1, 1, 1), material=None, box=(0, 0, 0), kind=None, **how):
        if any(t.name == name for t in self.frame.objects) or any(t.name == name and (t.how.get("everywhere") or how.get("everywhere")) for w in self.frame.project.worlds for t in w.things):
            raise ValueError("there already is something called %r" % name)
        if len(name) > 23:
            raise ValueError("%r: Python can only use names of up to 23 characters" % name)
        three = lambda s: (s,) * 3 if isinstance(s, (int, float)) else tuple(s)
        scale = three(scale)
        places = [] if at is None else [at] if not at or isinstance(at, dict) or isinstance(at[0], (int, float)) else list(at)
        made = [dict(at=tuple(p["at"]), turned=tuple(p.get("turned", turned)), scale=tuple(a * b for a, b in zip(scale, three(p.get("scale", (1, 1, 1)))))) if isinstance(p, dict) else
                dict(at=tuple(p), turned=tuple(turned), scale=scale) for p in places]
        if material is not None:
            self._index(material)
            if self.ps1 and kind != "letters" and self.materials[material]["flat"] is None:
                material = self.ps1.dress(material, kind or ("animated" if shape == "figure" else "shape"))
        thing = Thing(name, shape=shape, material=material, places=made, turned=tuple(turned), scale=scale, box=tuple(box), scenery=kind == "scenery", bends=shape == "figure", **how)
        thing.places, thing.size, thing.made = [p["at"] for p in made], scale, self.frame.level or _origin(self.frame.project.folder)
        self.things.append(thing)
        self.frame.objects.append(thing)
        return thing

    def _shape(self, name, key, content, at, material, turned=(0, 0, 0), scale=(1, 1, 1), box=(0, 0, 0)):
        return self._add(name, "model", at, turned, scale, material, box, file=self._companion("shape %s.ply" % key, content))

    def add_box(self, name, size=(10, 10, 10), at=(0, 0, 0), material=None, turned=(0, 0, 0)):
        """size: width, height, depth. at: its middle. Several places make copies: at=[(0, 5, 0), (20, 5, 0)]. That goes for everything here."""
        size = (size,) * 3 if isinstance(size, (int, float)) else size
        return self._shape(name, "box", shapes.box, at, material, turned, [s / 10 for s in size], (10, 10, 10))

    def add_sphere(self, name, radius=5, at=(0, 0, 0), material=None, detail=24):
        """at: its middle. detail: how round it is."""
        return self._shape(name, "sphere %g %d" % (radius, detail), lambda: shapes.sphere(radius, detail), at, material, box=(2 * radius,) * 3)

    def add_cylinder(self, name, width=10, height=10, at=(0, 0, 0), material=None, turned=(0, 0, 0), detail=24):
        """at: the middle of its lower end."""
        return self._shape(name, "cylinder %g %g %d" % (width, height, detail), lambda: shapes.cylinder(width, height, detail), at, material, turned, box=(width, height, width))

    def add_cone(self, name, width=10, height=10, at=(0, 0, 0), material=None, turned=(0, 0, 0), detail=24):
        """at: the middle of its lower end."""
        return self._shape(name, "cone %g %g %d" % (width, height, detail), lambda: shapes.cone(width, height, detail), at, material, turned, box=(width, height, width))

    def add_ground(self, name, width, depth, at=(0, 0, 0), material=None, repeat=1, tiles=20):
        """A flat floor. repeat: how many times the material's picture fits across. For hills there is add_terrain()."""
        return self._shape(name, "ground %g %g %g %d" % (width, depth, repeat, tiles), lambda: shapes.plane(width, depth, tiles, repeat), at, material, box=(width, 0.1, depth))

    def add_model(self, name, path, at=(0, 0, 0), material=None, turned=(0, 0, 0), scale=1, box=(0, 0, 0), animated=False, solid=None, looks=(), still=False, moving=False, swing=None, within=None, shadow=None):
        """A model from a file in the game's folder: .ply or .obj, and .b3d for people and animals that move, with animated=True.

        box: its size, for touches() in the rules. solid: a .solid file, for first_person() to follow its floors and walls exactly (see crocotile/).
        The player can't walk through animated models: they count as round, as big as the file or the box. solid=False allows it.
        looks: other materials that the rules give it with paint(), such as a face with closed eyes. moving: a car, or what the player holds. It
        isn't checked as a part of the scenery, and doesn't stop the player. still: the rules only show and hide it. within: it is only drawn when
        the camera is this near. shadow: how dark its own shadow on the ground is, 0 to 1.
        swing: (degrees around x, degrees around z, seconds): it swings in the wind around its place, such as a lantern on its hook. That is
        drawn by the graphics card and costs the rules nothing. In a model, corners with an alpha below 1 are soft: they bend in the wind by
        themselves, the further the lower it is."""
        # shadow: how dark its own shadow is, 0 to 1: its shape as it stands, laid on the ground away from the nearest lamp
        # within: it is only drawn when the camera is this near to it on the map. A city of many parts needs no rules for that
        if swing is not None and (len(swing) != 3 or swing[2] <= 0):
            raise ValueError("swing is (degrees around x, degrees around z, seconds)")
        if still and (animated or moving):
            raise ValueError("a model that moves can't be still")
        for other in looks:
            self._index(other)
            if self.ps1:
                self.ps1.dress(other, "animated" if animated else "scenery")
        cut = self.ps1.scenery(path, material, solid, None if moving else at, turned, scale) if self.ps1 and not animated else None
        if cut is None and path.lower().endswith(".obj"):
            inside = path + ".ply"
            def read():
                given = self.frame.project.companions.get(path)
                if given is None:
                    with open(os.path.join(self.frame.project.folder, path), "rb") as file:
                        given = file.read()
                return shapes.obj(given.decode("ascii", "replace"))
            file = self._companion(inside, read)
        elif cut is None and not path.lower().endswith(".b3d" if animated else ".ply"):
            raise NotYet("Lapix reads .ply and .obj models, and .b3d for those that move, not %s" % path)
        else:
            file = cut or self._file(path)
        thing = self._add(name, "figure" if animated else "model", at, turned, scale, material, box, "scenery" if cut else None, file=file, solid=self._file(solid) if solid and not animated else None, swing=swing and tuple(swing), within=within, shadow=shadow)
        if animated and solid is not False:
            self.bodies[name] = (max(box[0], box[2]) / 2, box[1]) if box[0] and box[1] else path, scale if isinstance(scale, (int, float)) else max(scale)
        if not animated and not moving and material not in self._light:
            for place in ([at] if at and isinstance(at[0], (int, float)) else [p for p in at or () if not isinstance(p, dict)]):
                if tuple(turned) == (0, 0, 0) and scale in (1, (1, 1, 1)):
                    self.scenery.append((path, solid or None, tuple(place)))
        thing.still, thing.ground = still, solid if solid and not animated else ""
        return thing

    def _sizes(self):
        """{name: (half the width, height)} of the people and animals the player can't walk through."""
        found = {}
        for name, (known, big) in self.bodies.items():
            known = bodies.size(os.path.join(self.frame.project.folder, known)) if isinstance(known, str) else known
            if known:
                found[name] = known[0] * big, known[1] * big
        return found

    def add_terrain(self, name, heights, width, depth, height, at=(0, 0, 0), material=None, repeat=1, detail=64, file=None):
        """A landscape. heights: a picture (black is low, white is high) or a function of x and z, from 0 to 1, giving 0 to 1.

        detail: squares along each side, up to 128. repeat: how many times the material's picture fits across."""
        if not 1 <= detail <= 128:
            raise ValueError("detail goes from 1 to 128")
        file = file or self.frame.prefix + name.replace(" ", "_") + ".obj"
        if file in self.frame.project.companions:
            raise ValueError("there already is a landscape in %s" % file)
        self.frame.project.companions[file] = assets.landscape(assets.landscape_grid(heights, detail), width, depth, height, repeat).encode("ascii")
        thing = self.add_model(name, file, at, material, box=(width, height, depth))
        thing.ground = file
        return thing

    def add_wet_ground(self, lights, kinds, ground, corner, cell, near=90, metal=(), metal_things=("", "")):
        """The ground mirrors lamps: each one near the camera shows as a long streak where a mirror would show it.

        lights: [(x, y, z, kind)]. kinds: {kind: (name of its things, how many lamps at once, how wide, how long)}. Those things are flat models, one
        unit wide and long, three for each lamp. ground: {(column, row): height} of level squares under the open sky; corner: (x, z) where column and
        row 0 begin, going right and towards smaller z; cell: how wide a square is. near: how far away the streaks are seen.
        metal: what stands upright and shines: ("wall", x, y, z, how it is turned, half its width, height) and ("post", x, y, z, radius, height), with
        y at the foot. metal_things: the names of the things that show it, flat ones for walls and small upright ones for posts.
        lapix.wet_ground(0.5) changes how wet it is, from 0 to 1."""
        names = list(kinds)
        self.mirror = dict(corner=list(corner), cell=cell, ground=[(*square, height) for square, height in ground.items()], near=near,
                           kinds=[dict(things=name, count=count, wide=wide, long=long) for name, count, wide, long in kinds.values()], lights=[(x, y, z, names.index(kind)) for x, y, z, kind in lights],
                           walls=[one[1:] for one in metal if one[0] == "wall"], posts=[one[1:] for one in metal if one[0] == "post"], metal=list(metal_things))

    # -- Things that fall and push each other, see engine/src/bodies.rs. A game without any doesn't get that part of the engine
    BODIES, SHAPES = ("still", "moved", "falls", "touch"), {"box": (0, 3), "ball": (0, 1), "capsule": (0, 2), "cylinder": (0, 2), "hull": (0,), "mesh": (0,)}

    def add_body(self, name, kind="falls", shape="box", weight=1, bounce=0, grip=0.5):
        """From now on all things of this name are bodies: they fall, roll, stack and push each other. The solid files of the level's models are
        floors and walls for them by themselves.

        kind: "falls"; "moved" by the rules, such as a lift, which carries and pushes what is there; "still"; or "touch", which stops nothing and only
        knows what is in it, also when it can't be seen. shape: "box", "ball", "cylinder", "capsule", "hull" (what a cloth around it would look
        like), or "mesh" (exactly its model, not for what falls). They are as large as the model; ("ball", radius), ("box", width, height, depth) or
        ("capsule", width, height) say it otherwise. weight: heavier ones push lighter ones. bounce: 0 to 1. grip: 0 is ice, 1 is rubber.

        In the rules: thing.velocity, thing.spin, thing.push(x, y, z), thing.touching, and lapix.gravity(0, -80, 0). What hangs on something else
        with attach_to() doesn't fall, until detach() lets it go."""
        shape, *size = (shape,) if isinstance(shape, str) else shape
        if kind not in self.BODIES:
            raise ValueError("%s: a body can be %s" % (name, ", ".join(self.BODIES)))
        if len(size) not in self.SHAPES.get(shape, ()) or any(s <= 0 for s in size):
            raise ValueError('%s: the shape of a body can be "box", "ball", "cylinder", "capsule", "hull" or "mesh", or ("box", width, height, depth), ("ball", radius), ("cylinder", width, height), ("capsule", width, height)' % name)
        if kind == "falls" and shape == "mesh":
            raise ValueError('%s: what falls can\'t have the shape "mesh", because that has no inside: take "hull"' % name)
        if weight <= 0 or not 0 <= bounce <= 1 or grip < 0:
            raise ValueError("%s: a body weighs more than 0, bounces from 0 to 1 and has a grip of 0 or more" % name)
        thing = self[name]
        if thing.how.get("solid") and kind in ("falls", "touch"):
            raise ValueError("%s has a solid file, so it is a floor or wall already" % name)
        if name in self.falling:
            raise ValueError("%s is a body already" % name)
        self.falling[name] = dict(things=name, kind=kind, shape=shape, size=size, weight=weight, bounce=bounce, grip=grip)
        return thing

    JOINTS = "fixed", "hinge", "ball", "rope", "spring"

    def add_joint(self, kind, thing, other=None, at=None, to=None, axis=(0, 1, 0), limits=None, length=None, stiffness=200, damping=None):
        """Holds a body to another one, or to the world without other. thing and other are names; "Plank#2" is the second plank.

        kind: "fixed"; "hinge", such as a door; "ball", which turns every way, such as the links of a chain; "rope", which only holds when it is
        tight; or "spring". at: the place where it is held, usually the body's own. to: the place on the other one, for a rope or a spring.
        axis: what a hinge turns around. limits: (lowest, highest) in degrees, from how it stands. length: of a rope or spring, usually as
        far as it is. stiffness: of a spring. damping: how much a spring or hinge brakes. lapix.join() does the same in the rules."""
        if kind not in self.JOINTS:
            raise ValueError("a joint can be %s, not %s" % (", ".join(self.JOINTS), kind))
        for name in (thing, other) if other else (thing,):
            plain, _, which = name.partition("#")
            if plain not in self.falling:
                raise ValueError("%s is no body: use add_body() first" % plain)
            if not 1 <= int(which or 1) <= len(self[plain].places):
                raise ValueError("there is no %s" % name)
        if thing == other:
            raise ValueError("%s can't be joined with itself" % thing)
        how = dict(kind=kind, at=at, to=to, axis=tuple(axis), limits=limits, length=length, stiffness=stiffness, damping=damping)
        self._joints.append("lapix._start_joint(%r, %r, %r)" % (thing, other, {k: v for k, v in how.items() if v is not None}))

    def set_gravity(self, x=0, y=-80, z=0):
        """How much faster bodies fall each second. A person is 14 units high, so -80 is about as on earth. lapix.gravity() changes it later."""
        self.gravity = (x, y, z)

    def _physics(self):
        """For game.json, or None. The player pushes what falls, unless it is also given to first_person() as something solid."""
        if not self.falling:
            return None
        height = getattr(self, "walking", (0, 0))[0] if self._walk else 0
        return dict(gravity=self.gravity, bodies=list(self.falling.values()), **({"player": (3, height + 1)} if height else {}))

    def add_light(self, name, at=(0, 100, 0), colour=(255, 255, 255), reach=500, direction=None, cone=0, sun=False, moving=False):
        """A lamp. Eight shine at a time: those that reach nearest to the camera.

        cone: how wide its light opens, in degrees, towards direction (0, -1, 0 is down), such as a torch or a street lamp. 0 shines all around.
        sun: everything gets its light from the same direction, wherever it is. moving: with ps1=True it lights scenery too, whose own light
        is baked in, such as a lantern that somebody carries. Rules can move, turn and hide a lamp, and change its colour, reach and cone."""
        if sun and cone:
            raise ValueError("the sun has no cone")
        if direction is None:
            direction = (0, -1, 0) if sun or cone else (0, 0, 1)
        x, y, z = direction
        if not (x or y or z):
            raise ValueError("a lamp needs a direction such as (0, -1, 0)")
        turned = (-math.degrees(math.atan2(y, math.hypot(x, z))), math.degrees(math.atan2(x, z)), 0)
        return self._add(name, "light", at, turned, light=dict(colour=tuple(colour), reach=reach, cone=cone, sun=sun, moving=moving))

    def add_sun(self, name="Sun", direction=(1, -2, 1), colour=(255, 255, 255)):
        """Light from one direction for the whole world."""
        return self.add_light(name, (0, 0, 0), colour, 1e6, direction, sun=True)

    def add_particles(self, name, at=(0, 0, 0), material=None, amount=50, seconds=(0.5, 1), speed=20, direction=(0, 1, 0), spread=15,
                      size=(2, 4), colours=((255, 255, 255), (255, 255, 255)), area=None, gravity=0, fade=0.3, source=None, grow=1, turn=0, pull=None):
        """Fire, smoke, sparks, rain, snow... amount: new ones per second. seconds and size: between these two. speed: units per second.

        spread: degrees away from the direction. gravity: how much faster they fall each second. fade: seconds of fading out. grow: how large
        they are in the end, 2 is twice as large. turn: degrees per second. pull: (x, y, z, strength), a place beside it that draws them near,
        or pushes them away if the strength is less than 0. They come from one point, or from area=(width, height, depth), or
        source=("ring", radius, width), ("ball", radius), ("cylinder", radius, height) or the file of a model.
        Give them a material with lit=False, and blend="add" for fire and light."""
        if area and source:
            raise ValueError("%s: area and source don't go together" % name)
        if isinstance(source, str):
            made = {"points": self._points(source)}
        elif source:
            kind, *numbers = source
            if (kind, len(numbers)) not in (("ring", 2), ("ball", 1), ("cylinder", 2)):
                raise ValueError('%s: source can be ("ring", radius, width), ("ball", radius), ("cylinder", radius, height) or the file of a model' % name)
            made = {kind: numbers if len(numbers) > 1 else numbers[0]}
        else:
            made = {"box": tuple(area)} if area else "point"
        if not any(direction):
            raise ValueError("%s: particles need a direction such as (0, 1, 0)" % name)
        return self._add(name, "particles", at, material=self._plain(material), particles=dict(
            amount=amount, seconds=tuple(seconds), speed=speed, direction=tuple(direction), spread=spread, size=tuple(size), colours=[tuple(c) for c in colours],
            source=made, gravity=gravity, fade=fade, grow=grow, turn=turn, pull=pull and tuple(pull)))

    def _plain(self, material):
        """The material, or a white one for what was given none."""
        return material or ("plain white" if "plain white" in self.materials else self.add_material("plain white", lit=False))

    def _points(self, file, count=400):
        """Places on the surface of a model, the same ones each time."""
        import random
        corners = frame3d._corners({"kind": "model", "file": file, "animated": False}, self.frame.project.folder)
        triangles = [corners[n:n + 3] for n in range(0, len(corners) - 2, 3)]
        across = lambda a, b, c: math.hypot(*((b[i] - a[i]) * (c[j] - a[j]) - (b[j] - a[j]) * (c[i] - a[i]) for i, j in ((0, 1), (1, 2), (2, 0))))
        dice, made = random.Random(1), []
        for a, b, c in dice.choices(triangles, [across(*t) for t in triangles], k=count):
            u, v = dice.random(), dice.random()
            u, v = (1 - u, 1 - v) if u + v > 1 else (u, v)
            made.append(tuple(round(a[n] + (b[n] - a[n]) * u + (c[n] - a[n]) * v, 3) for n in range(3)))
        return made

    def add_water(self, name, width, depth, at=(0, 0, 0), material=None, waves=1, tiles=30, length=60, seconds=2, repeat=1):
        """Water with moving waves. waves: how high they are. length: from one to the next. seconds: until the next one has come.
        repeat: how often its picture is there in each direction. For clear water use a see-through picture and blend="picture"."""
        return self._add(name, "water", at, material=self._plain(material), box=(width, waves, depth), size=(width, depth),
                         water=dict(waves=waves, length=length, seconds=seconds, tiles=min(int(tiles), 100), repeat=repeat))

    def add_text(self, name, words, at=(0, 0, 0), size=20, colour=(255, 255, 255), bold=True, font=None, letters=""):
        """Text at a place in the world, such as a name above a head. It faces the camera and doesn't get smaller with distance.

        In the rules, thing.text changes it. Its font has Latin letters; for others, such as Chinese, give the file of a font, and in letters
        those that the words don't have yet."""
        from PIL import Image, ImageDraw, ImageFont
        thick = 0
        if font:
            font, thick = ImageFont.truetype(assets.find(font), size), max(1, round(size / 24)) if bold else 0
        else:
            for file in ("DejaVuSans-Bold.ttf", "arialbd.ttf") if bold else ("DejaVuSans.ttf", "arial.ttf"):       # Linux, Windows
                try:
                    font = ImageFont.truetype(file, size)
                    break
                except OSError:
                    pass
            else:
                font = ImageFont.load_default(size)
        look_of = lambda letter: (lambda mask: (mask.size, bytes(mask)))(font.getmask(letter))
        empty, wanted = look_of("\uffff"), set(words + letters) - {"\n"}
        missing = sorted(c for c in wanted if look_of(c) == empty)
        if missing:
            raise ValueError("%s: its font has no %s. Give one that does: font=\"file.ttf\"" % (name, " ".join(missing)))
        needed = sorted({c for c in map(chr, (*range(32, 127), *range(161, 256))) if look_of(c) != empty} | wanted)
        line = sum(font.getmetrics()) + 2 * thick
        wide, x, y, places = max(256, size * 8), 0, 0, {}
        for letter in needed:
            next_one = font.getlength(letter) + thick
            across = math.ceil(max(next_one, font.getbbox(letter, stroke_width=thick)[2] + thick)) + 1
            if x + across > wide:
                x, y = 0, y + line + 1
            places[letter] = (x, y, across, line, next_one)
            x += across + 1
        sheet = Image.new("L", (wide, y + line))
        for letter, (x, y, *_) in places.items():
            ImageDraw.Draw(sheet).text((x + thick, y + thick), letter, 255, font, stroke_width=thick)
        picture = Image.new("RGBA", sheet.size, (255, 255, 255, 0))
        picture.putalpha(sheet)
        material = "letters of " + name
        self.materials[material] = dict(name=material, colour=tuple(colour), picture=picture, lit=False, blend="cutout" if self.ps1 else "picture", repeat=False, both_sides=True, fog=False,
                                        kind=None, flat=None, shiny=0, glow=None, pixels=False)
        return self._add(name, "text", at, material=material, kind="letters", text=dict(words=words, line=line, sheet=sheet.size, letters=places))

    def add_billboard(self, name, width, height, at=(0, 0, 0), material=None):
        """A flat picture that always faces the camera."""
        return self._add(name, "billboard", at, material=material, box=(width, height, width), size=(width, height))

    def add_sky(self, picture):
        """A picture all around: the left and right edges meet behind the player, the middle row is the horizon. Or the six pictures of a skybox,
        as {"front": ..., "right": ..., "back": ..., "left": ..., "up": ..., "down": ...}: the player looks to the front first."""
        from PIL import Image
        opened = lambda one: (one if isinstance(one, Image.Image) else Image.open(assets.find(one))).convert("RGBA")
        whole = (lambda: assets.around({side: opened(one) for side, one in picture.items()})) if isinstance(picture, dict) else lambda: opened(picture)
        self.sky = self._companion(self.frame.prefix + "sky.png", lambda: _png(whole()))
        return self._add("Sky", "sky", (0, 0, 0))

    def add_empty(self, name, at=(0, 0, 0)):
        """Something that is only a place, for the rules to find, or to attach things to."""
        return self._add(name, "empty", at)

    def first_person(self, *solid, speed=30, run=None, jump=60, gravity=150, height=14, step=4, turning=0.12,
                     keys=("w", "s", "a", "d", "space"), ghosts=False, unfinished=False):
        """Look around with the mouse and walk with the keys. Escape lets go of the mouse, and catches it again.

        solid: what to walk on and bump into. Landscapes and models with a solid file are followed exactly, everything else
        counts as a box. speed: units per second, run: with shift held. jump: the speed upwards. height: of the eyes. step: how
        high a step is still walked up. turning: degrees per pixel. keys: forward, back, left, right, jump. In the rules,
        lapix.player knows more, such as on_ground, and moves the player with .position. Use it before add_python().

        Animated models are solid by themselves. The game isn't built if the player could walk through scenery that can be seen;
        ghosts=True allows it. Nor if scenery floats or is open where the player can see it: unfinished=True allows that."""
        self.walking, self.ghosts, self.unfinished = (height, step), ghosts, unfinished
        self._walk = "lapix.first_person(%r, speed=%r, run=%r, jump=%r, gravity=%r, height=%r, step=%r, turning=%r, keys=%r, heading=%r)" % (
            [thing.name for thing in solid], speed, run, jump, gravity, height, step, turning, tuple(keys),
            tuple(round(angle, 2) for angle in self.camera.heading))

    def third_person(self, figure, *solid, distance=45, aside=0, above=4, moves=None, frames_a_second=25, **how):
        """The same as first_person(), seen from behind: the camera follows a figure, and never goes through walls. figure: a model of this world.
        distance, aside, above: where the camera is, from the eyes. moves: which frames an animated model plays, {"stand": (0, 60), "walk": (61, 90),
        "run": (91, 110), "jump": (111, 130)}. A file of the same name that ends in .json, as crocotile/figure.py writes, is read for them.
        how: everything that first_person() knows."""
        self.first_person(*solid, **how)
        thing = figure if isinstance(figure, str) else figure.name
        if moves is None:
            moves = self._moves_of(thing)
        self.bodies.pop(thing, None)                          # It can't be in its own way
        self._walk = "lapix.third_person(%r, distance=%r, aside=%r, above=%r, moves=%r, frames_a_second=%r, solid=%s" % (thing, distance, aside, above, moves, frames_a_second, self._walk[len("lapix.first_person("):])

    def _moves_of(self, name):
        """The frames of an animated model by their names: walk, run, jump, and stand or idle."""
        file = next((thing.how.get("file") for thing in self.things if thing.name == name and thing.how), None)
        path = file and os.path.splitext(assets.find(file))[0] + ".json"
        if not path or not os.path.isfile(path):
            return {}
        with open(path, encoding="utf-8") as opened:
            known = {str(key).lower(): value for key, value in json.load(opened).items() if isinstance(value, list) and len(value) == 2}
        return {move: tuple(next(known[one] for one in names if one in known)) for move, names in (("stand", ("stand", "idle")), ("walk", ("walk",)), ("run", ("run",)), ("jump", ("jump",))) if any(one in known for one in names)}

    def _flat(self, name, kind):
        self.materials["panel " + name] = dict(name="panel " + name, colour=(255, 255, 255), picture=None, lit=False, blend="picture", repeat=False, both_sides=True, fog=False, kind="flat", flat=kind)

    def add_panel(self, name, x, y, width, height, picture=None, _kind="panel"):
        """A picture that stays in front of the camera, for messages, menus and scores. Everything is in parts of the view's height: x and y are
        the middle, from the middle of the view. picture: a file in the game's folder. In the rules, .picture changes it and None hides it."""
        self._flat(name, _kind)
        quad = [(-0.5, -0.5, 0, 1), (-0.5, 0.5, 0, 0), (0.5, 0.5, 1, 0), (0.5, -0.5, 1, 1)]
        file = self._companion("panel.ply", lambda: shapes.ply([((a, b, 0), (0, 0, -1), (u, v)) for a, b, u, v in quad], [(0, 2, 1), (0, 3, 2)]))
        panel = self._add(name, "model", (0, 0, 0), scale=(width, height, 1), material="panel " + name, file=file, hidden=True, everywhere=True)
        if picture:
            self._file(picture)
        self._panels.append("lapix._start_panel(%r, %r, %r, %r)" % (name, x, y, picture))
        return panel

    def add_textbox(self, name, x, y, width, height, box=True, tab=None, _kind="text", _dim=None):
        """Words in pixel letters in front of the camera, as console games had. Everything is in pixels of a picture 240 high:
        x and y are the top left corner, from the picture's own corner. A line needs 15 pixels, and the border 6 more.
        box: a dark, half see-through box behind them; False for none. tab: where the words after a tab start.
        In the rules: lapix.text(name).write("..."), .say("...", "..."), .next() and .hide().

        The font has Latin, Greek, Cyrillic, Chinese and Japanese letters (fonts/OFL.txt is its licence)."""
        wide = 240 * self.frame.size[0] / self.frame.size[1]
        if x < 0 or y < 0 or x + width > wide or y + height > 240:
            raise ValueError("%s doesn't fit into the picture, which is %d x 240" % (name, wide))
        fonts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
        for file, source in (("pixel12.letters", "pixel12.letters"), ("pixel12 licence.txt", "OFL.txt")):
            self._companion(file, os.path.join(fonts, source))
        middle = (x + width / 2 - wide / 2) / 240, (120 - y - height / 2) / 240
        if box:
            file = self._companion("box %dx%d.png" % (width, height), lambda: assets.box(width, height))
            self.add_panel(name + " box", *middle, width / 240, height / 240)
            self._panels[-1] = "lapix._start_panel(%r, %r, %r, %r)" % (name + " box", *middle, file)
        self.add_panel(name, *middle, width / 240, height / 240, _kind="words")
        self._panels[-1] = "lapix._start_text(%r, %r, %r, %r, %r, (6, 3), %r, %r, %r)" % (name, _kind, *middle, (width, height), tab or width // 2, name + " box" if box else None, _dim)

    def set_font(self, name, font="", size=12, bold=False, italic=False):
        """The letters of a text, button, field, list or menu. font: a .ttf or .otf file in the game's folder, "" for the pixel font.
        size: in pixels of a picture 240 high. The pixel font has 12, 24, 36 and so on. What doesn't fit into the box is cut off. In the rules: lapix.text(name).set_font(font, size, bold, italic)"""
        if font:
            self.frame.project.add_files(font)
        self._panels.append("lapix._start_font(%r, %r, %r, %r, %r)" % (name, font, size, bool(bold), bool(italic)))

    def add_tooltip(self, name, words):
        """Words that appear while the mouse rests over a button, field, list or another control. In the rules: lapix.button(name).tooltip"""
        tip = self.frame.name + " tooltip"
        if not any(thing.name == tip for thing in self.things):
            self.add_panel(tip, 0, 0, 0.1, 0.1, _kind="words")
            self._panels.pop()
        self._panels.append("lapix._start_tooltip(%r, %r, %r)" % (name, tip, words))

    def _control(self, name, kind, x, y, width, height, shown, **more):
        self.add_textbox(name, x, y, width, height)
        self._panels[-1] = "lapix._start_control(%r, %r, %r, %r, %r, %r, %r, %r)" % (
            name, kind, (x + width / 2) / 240 - self.frame.size[0] / self.frame.size[1] / 2, (120 - y - height / 2) / 240, (width, height), name + " box", more, shown)

    def add_button(self, name, words, x, y, width, height=24, shown=True):
        """A button, in pixels of a picture 240 high as add_textbox(). It is pressed with the mouse, or chosen with Tab or the arrow keys and pressed with Enter.
        While a button, field or list is shown, the mouse is free and the player stands still. In the rules: lapix.button(name).pressed, .words, .show() and .hide()."""
        self._control(name, "button", x, y, width, height, shown, words=words)

    def add_field(self, name, x, y, width, height=24, value="", hint="", most=40, shown=True):
        """A line to type in. hint: grey words while it is empty. most: how many letters. In the rules: lapix.field(name).value and .entered."""
        self._control(name, "field", x, y, width, height, shown, value=value, hint=hint, most=most)

    def add_list(self, name, x, y, width, height, rows=(), shown=True):
        """Rows to choose from, 15 pixels each and 6 more. It scrolls if there are more. In the rules: lapix.list(name).rows, .chosen, .value, .pressed and .add()."""
        self._control(name, "list", x, y, width, height, shown, rows=list(rows))

    def add_check(self, name, words, x, y, width, height=24, checked=False, shown=True):
        """A box to tick, with words beside it. In the rules: lapix.button(name).checked"""
        self._control(name, "check", x, y, width, height, shown, words=words, checked=checked)

    def add_radio(self, name, x, y, width, height, rows=(), shown=True):
        """Rows of which one is chosen, with a mark before each. In the rules: lapix.button(name).chosen, .value and .pressed"""
        self._control(name, "radio", x, y, width, height, shown, rows=list(rows))

    def add_combo(self, name, x, y, width, height=24, rows=(), shown=True):
        """A button that opens a list, and shows what was chosen. In the rules: lapix.button(name).value, .chosen, .rows and .changed"""
        long = min(len(rows) or 1, 6) * 15 + 6
        self.add_list(name + " list", x, y + height if y + height + long <= 240 else y - long, width, long, rows, shown=False)
        self._control(name, "combo", x, y, width, height, shown, words="", list=name + " list")

    def add_counter(self, name, x, y, width=60, height=24, value=0, low=0, high=999999, look="number", of="", digits=0, places=0, colour=(248, 200, 88), second=None, words="", shown=True, player=1):
        """A number on the screen. look: "number", "bar right", "bar left", "bar up", "bar down" or "hidden". of: "score" or "lives" of a player instead of a value of its own.
        digits: so many at least. places: after the point. colour, second: of the bar, from one to the other. In the rules: lapix.counter(name).value"""
        self._control(name, "counter", x, y, width, height, shown, player=player, value=value, low=low, high=high, look=look, of=of, digits=digits, places=places, colour=tuple(colour), second=second and tuple(second), words=words)

    def add_high_scores(self, name, x, y, width=200, height=126, rows=(), count=8, shown=True):
        """A table of the best scores, which keeps itself. rows: [(score, name), ...] at first. In the rules: lapix.counter(name).add(score, name), .is_high(score), .ask(score, field)"""
        self._control(name, "best", x, y, width, height, shown, rows=[tuple(row) for row in rows], count=count)

    def add_picture(self, name, x, y, width, height, picture, shown=True):
        """A picture on the screen, in pixels of a picture 240 high as add_textbox(). In the rules: lapix.button(name).picture = "art/two.png", .show(), .hide() and .put(x, y)"""
        wide = 240 * self.frame.size[0] / self.frame.size[1]
        self.add_panel(name, (x + width / 2 - wide / 2) / 240, (120 - y - height / 2) / 240, width / 240, height / 240, picture)
        self._panels.append("lapix._start_picture(%r, %r, %r, %r)" % (name, width, height, shown))

    def add_menu(self, name, x, y, width, height, tab=None):
        """A menu, for pauses and settings. Give it one line for the title and one for each row. While it is open, the world is
        darker and the player stands still. In the rules: lapix.menu(name).open(title, rows), .close() and .is_open."""
        wide = self.frame.size[0] / self.frame.size[1]
        self._companion("dim.png", lambda: assets.png([[(0, 0, 0, 128)] * 8] * 8))
        self.add_panel(name + " dim", 0, 0, wide * 1.02, 1.02)
        self._panels[-1] = "lapix._start_panel(%r, 0, 0, 'dim.png')" % (name + " dim")
        self.add_textbox(name, x, y, width, height, tab=tab, _kind="menu", _dim=name + " dim")

    def _beginning(self):
        """What the rules do when the player comes to this level for the first time."""
        lines = [self._walk, "lapix.player.bodies = %r" % self._sizes()] if self._walk else []
        tumbling = sorted(name for name, body in self.falling.items() if body["kind"] == "falls")
        if tumbling and self._walk:
            lines.append("lapix.player.tumbling = %r" % tumbling)
        return "\n".join([*lines, *self._joints])

    def add_python(self, name="Rules", script=""):
        """What happens in the game: a file with the rules, or the rules themselves. Several share their names, as if they were one."""
        frame = self.frame
        if script.endswith(".py") and "\n" not in script:
            with open(assets.find(script), encoding="utf-8") as file:
                origin, script = (1, script.replace("\\", "/")), file.read()
        else:
            origin = assets.origin(script, _caller())
        try:
            compile(script, name, "exec")
        except SyntaxError as problem:                       # Say where in the game's own files
            if origin:
                problem.filename, problem.lineno = os.path.join(frame.project.folder, origin[1]), origin[0] + (problem.lineno or 1) - 1
            raise
        rules = Python(name, script.replace("\r\n", "\n"), origin)
        frame.scripts.append((rules, script, origin))
        frame.objects.append(rules)
        return rules

    def add_events(self, *files):
        """What happens in the game, from event lists: files that end in .events, which the editor makes. Text boxes, sounds and levels that they
        use and the game doesn't have yet are added. Rules in Python can stand beside them: add_python()."""
        from . import events
        return [events.add(self, file) for file in files]


def _png(picture):
    import io
    file = io.BytesIO()
    picture.save(file, "PNG", compress_level=1)
    return file.getvalue()


class Game:
    """A game: its window, its level, its files and sounds. run() plays it, export() makes finished games."""

    def __init__(self, name, width=640, height=480, level="Level 1", folder=None, ps1=False, _depth=1):
        """width, height: of the window. level: the name of the first level, see add_level(). folder: where the game's files are, normally the folder of your script.

        ps1: True gives it the look of the first PlayStation, at 320 x 240 dots whatever the window. "warn" also builds games whose scenery has
        faults. "draft" cuts big scenery without looking at it from all sides: quicker, to try things. See guides/ps1-look.md."""
        script = sys._getframe(_depth).f_globals.get("__file__")
        self.folder = os.path.abspath(folder or (os.path.dirname(script) if script else "."))
        assets.FOLDER = self.folder
        self.script = os.path.abspath(script) if script else self.folder        # Two games in one folder are kept apart
        self.name, self.window, self.ps1, self.size = name, (width, height), ps1, (320, 240) if ps1 else (width, height)
        self.files, self.used_files, self.companions, self.sounds, self.worlds, self.starts_full = [], [], {}, {}, [], False
        self.frames = [Frame(self, level, self.size)]
        self.reporter = REPORT_KEYS["f8"], False
        self.passwords, self.window_is, self.icon, self.start_values, self.moves, self.qualifiers, self.behaviours, self.keys = {}, [], None, {}, {}, {}, [], {}     # Of the application, see project.py
        self.order, self.values = None, {}                                     # The frames in the order of the application, and what events call values

    @property
    def frame(self):
        """The first level: World(game.frame)."""
        return self.frames[0]

    def add_level(self, name):
        """Another level: World(game.add_level("Cellar")). In the rules, lapix.go_to("Cellar") brings the player there. Panels, texts and menus
        of any world are there in all levels. Things in different levels can have the same name."""
        if any(frame.name == name for frame in self.frames):
            raise ValueError("there already is a level %r" % name)
        self.frames.append(Frame(self, name, self.size, re.sub(r"[^\w-]+", "_", name) + "/"))
        return self.frames[-1]

    def open_frame(self, path, name=None):
        """Loads a level that was made in the level editor (lapix edit), from the game's folder. Gives its World."""
        if not path.endswith(".frame3d"):
            raise ValueError("%s isn't a level: they end in .frame3d" % path)
        title = name or os.path.splitext(os.path.basename(path))[0]
        if self.worlds:
            frame = self.add_level(title)
        else:
            frame, self.frame.name = self.frame, title
        frame.level = path
        try:
            return frame3d.build(frame, frame3d.load(os.path.join(self.folder, path)), self.folder)
        finally:
            frame.level = None

    def add_reporter(self, key="F8", finished=False):
        """The bug reporter: this key stops the running game, and marks on its picture and a note are kept in the folder reports/. It is there without
        this line, but not in games that were exported. finished=True gives it to them too. key=None takes it away. See guides/reports.md."""
        if key is not None and key.lower() not in REPORT_KEYS:
            raise ValueError("the key of the bug reporter can be F1 to F12, %s, not %s" % (", ".join(k for k in REPORT_KEYS if k[1:].isalpha() or " " in k), key))
        self.reporter = key and REPORT_KEYS[key.lower()], finished

    def add_files(self, *paths):
        """Files or folders that the running game reads, from the game's folder. Models, pictures and sounds that were added are there by themselves."""
        for path in paths:
            if os.path.isabs(path) or ".." in path.replace("\\", "/").split("/"):
                raise ValueError("%s: give the path from the game's own folder, %s" % (path, self.folder))
            if not os.path.exists(os.path.join(self.folder, path)):
                raise FileNotFoundError("%s isn't in %s" % (path, self.folder))
            if path not in self.files:
                self.files.append(path)

    def add_sound(self, path, name=None):
        """A sound file. The rules play it by its name, normally the file's: lapix.sounds["bell"].play()"""
        name = name or os.path.splitext(os.path.basename(path))[0]
        self.sounds[name] = Sound(name, path)
        self.add_files(path)
        return self.sounds[name]

    def _rules(self):
        """All rules together, or None. A line after each part tells where it comes from, see _parts_of() in engine/python/rules.py."""
        parts = [script[0] for frame in self.frames for script in frame.scripts]
        if not parts and not self.moves:
            return None
        worlds = self.worlds
        ends = [*(["lapix._start_forces(%r)" % self.moves["forces"]] if self.moves.get("forces") else []), *(["lapix._start_movements(%r, %r)" % (self.moves.get("movements", {}), self.keys)] if self.moves.get("movements") or self.keys else []), *(["lapix._start_animations(%r)" % self.moves["animations"]] if self.moves.get("animations") else []),
                *(line for world in worlds for line in world._panels), "lapix._start_levels(%r, %r)" % ([w.frame.name for w in worlds], [world._beginning() for world in worlds])]
        return Python("Rules", "".join("%s\n# lapix: %d %s\n" % (part.script.rstrip("\n"), *(part.origin or (1, "<%s>" % part.name))) for part in parts) + "\n".join(ends) + "\n" + worlds[0].frame.full_screen)

    def pack(self):
        """Looks whether everything is there."""
        return json.dumps(self.describe()).encode()

    def describe(self):
        """What is written into game.json."""
        empty = [frame.name for frame in self.frames if not any(world.frame is frame for world in self.worlds)]
        if empty or len(self.worlds) != len(self.frames):
            raise ValueError("the level %s needs a World" % empty[0] if empty else "each level can have one World: add_level() makes another level")
        first, pictures, materials, things, taken = self.worlds[0], {}, [], [], set()

        def picture(material):
            given = material["picture"]
            if isinstance(given, str) and os.path.isabs(given):         # As levels name them
                given = os.path.relpath(given, self.folder)
            if given is None or isinstance(given, str):
                if given and given not in self.files:
                    self.add_files(given)
                return given and given.replace("\\", "/")
            if id(given) not in pictures:
                pictures[id(given)] = "picture %d.png" % len(pictures)
                self.companions[pictures[id(given)]] = lambda: _png(given)
            return pictures[id(given)]

        def tidy(what, **usual):
            return {k: v for k, v in what.items() if v is not None and v != usual.get(k)}
        plain = dict(turned=(0, 0, 0), scale=(1, 1, 1))
        for number, world in enumerate(self.worlds):
            # The same name in another level is another material
            called = {name: world.frame.name + "/" + name if name in taken else name for name in world.materials}
            taken |= set(world.materials)
            materials += [tidy({k: v for k, v in m.items() if k != "kind"} | {"name": called[m["name"]], "picture": picture(m)}, colour=(255, 255, 255), lit=False, both_sides=False, fog=True, repeat=True, shiny=0, pixels=False) for m in world.materials.values()]
            things += [dict(name=t.name, **tidy({**t.how, "material": called.get(t.how.get("material")), "level": number, "places": [tidy(p, **plain) for p in t.how["places"]]}, **plain, box=(0, 0, 0), scenery=False, bends=False, level=0)) for t in world.things if t.how]

        def about(world):
            return dict(background=world.background, ambient=world.ambient, fog=world.fog and list(world.fog), camera=dict(at=world.camera.eye, target=world.camera.target, view=VIEW, far=world.far),
                        sky=world.sky, mirror=getattr(world, "mirror", None), physics=world._physics())
        return tidy(dict(format=FORMAT, name=self.name, size=self.size, window=self.window, window_is=self.window_is or None, icon=self.icon, look="ps1" if self.ps1 else "plain", smooth=4 if first.smooth and not self.ps1 else 0, level=first.frame.name,
                         levels=[tidy(dict(name=world.frame.name, **about(world))) for world in self.worlds[1:]] or None, **about(first), materials=materials, things=things,
                         sounds=[dict(name=s.name, file=s.file) for s in self.sounds.values()], rules="rules.py" if self._rules() else None))

    def _needed_files(self):
        """{path in the game: file on the disk or its content}"""
        bodies.check(self)
        joins.check(self)
        needed = {}

        def add(path):
            path = path.replace("\\", "/")
            whole = os.path.join(self.folder, path)
            if path in needed or path in self.companions:
                return
            if os.path.isdir(whole):
                for name in sorted(os.listdir(whole)):
                    add(path + "/" + name)
            elif os.path.isfile(whole):
                needed[path] = whole
            else:
                raise FileNotFoundError("the game needs %s, which isn't in %s" % (path, self.folder))
        for path in [*self.used_files, *self.files]:
            add(path)
        needed.update({name: content() if callable(content) else content for name, content in self.companions.items()})
        return needed

    def write(self, folder, copy=False, web=False):
        """The whole game as a folder: game.json, the rules, and all files. Those that are there already stay.
        copy: finished games have files of their own. Others share them with the disk's first ones, which takes no time."""
        self.pack()
        whole = self.describe()
        files = self._needed_files()
        if self._rules():
            files["rules.py"] = self._rules().script.encode()
        whole["files"] = sorted(files)
        key, finished = self.reporter
        if key and (finished or not copy):
            # A game that is tried out keeps its reports with the project, a finished one beside itself
            whole["reporter"] = dict(key=key, **({} if copy or web else {"folder": os.path.join(self.folder, "reports")}))
            made = {(number, t.name): t.made for number, world in enumerate(self.worlds) for t in world.things if t.made}
            whole["things"] = [{**one, "made": made[one.get("level", 0), one["name"]]} if (one.get("level", 0), one["name"]) in made else one for one in whole["things"]]
        files["game.json"] = _shown(whole).encode()
        for path, content in files.items():
            to = os.path.join(folder, *path.split("/"))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            if isinstance(content, bytes):
                build.replace(to, content)
            elif copy:
                with open(content, "rb") as file:
                    build.replace(to, file.read())
            else:
                build.link(content, to)
        for here, folders, names in os.walk(folder):         # What the game had before
            if here == folder:
                folders[:] = [f for f in folders if f not in ("python", "saved", "reports")]
            for name in names:
                path = os.path.relpath(os.path.join(here, name), folder).replace(os.sep, "/")
                if path not in files and path not in build.OURS:
                    os.remove(os.path.join(here, name))
        return whole

    def run(self, wait=True, debug=False):
        """Starts the game. While it runs, files that you save show in it. debug: with a debugger that takes commands in the terminal, see lapix/debug.py. Finished games never have it."""
        if live.is_again():
            live.again(self, debug)
        if debug:
            program, debugger = debugging.start(self)
            return debugging.terminal(program, debugger) if wait else (program, debugger)
        program = live.start(self, build.make(self, system.NAME))
        if not wait:
            return program
        try:
            return program.wait()
        except KeyboardInterrupt:
            program.terminate()
            return program.wait()

    def export(self, *targets, to=None):
        """Finished games for "linux", "windows", "mac" and "web", in the folder `to` (normally "export"). Returns their folders."""
        to = os.path.abspath(to or os.path.join(self.folder, "export"))
        return [build.make(self, target, os.path.join(to, target)) for target in targets or (system.NAME,)]


def _shown(whole):
    """JSON with one thing in a line, so that git shows what changed."""
    lines = []
    for key, value in whole.items():
        if isinstance(value, list) and value and isinstance(value[0], (dict, str)):
            value = "[\n  " + ",\n  ".join(json.dumps(one, ensure_ascii=False) for one in value) + "\n ]"
        else:
            value = json.dumps(value, ensure_ascii=False)
        lines.append(" %s: %s" % (json.dumps(key), value))
    return "{\n" + ",\n".join(lines) + "\n}\n"


def picture(size, colour, round=False):
    """A picture of one colour, to try things before there are real ones: a box, or a circle with round=True."""
    from PIL import Image, ImageDraw
    if not round:
        return Image.new("RGBA", size, tuple(colour))
    made = Image.new("RGBA", (size[0] * 4, size[1] * 4))
    ImageDraw.Draw(made).ellipse((0, 0, made.width - 1, made.height - 1), fill=tuple(colour))
    return made.resize(size)

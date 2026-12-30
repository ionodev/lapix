"""What the rules of a game are written with: the module `lapix`, inside the running game.

The engine calls only the functions in API, with plain numbers and strings. It supplies `_host(iid, kind, text)`, which tells about a mistake,
and `_access(iid, what, ...)`, which reads and changes the world and gives NOTHING when that isn't possible. host.py, saves.py, pads.py and
fast.py are added after this file."""
import builtins
import math
import os
import sys
import textwrap
import threading
import traceback
import types

NOTHING = "\0"
ERROR = 3

_main_thread = threading.get_ident()
_objects = {}
_current = []               # stack of objects running code on the main thread
_next_id = 0


class LapixError(RuntimeError):
    """The engine can't do what the rules asked for."""


class Object:
    """The rules of a game while they run."""

    def __init__(self, iid):
        self.iid = iid
        self.error = self.trace = ""
        self.busy = []          # What the rules are in the middle of
        self.starting, self.every_frame = [], []    # Functions that run at the start and in every tick
        self.ticks = 0
        _panels.clear()
        _texts.clear()
        lapix.player = None
        self.ns = {"__name__": "__main__", "__builtins__": builtins, "lapix": lapix}

    def guard(self, fn, default=None, clear=True):
        """Runs fn. A mistake in it is told, and the game goes on."""
        if clear:
            self.error = self.trace = ""
        began = _notice(fn) if _fired is not None else None
        _current.append(self)
        try:
            return fn()
        except BaseException as exc:    # sys.exit() must not close the game
            self.fail(exc)
            return default
        finally:
            _current.pop()
            if began and _fired is not None:
                began[0][1] += (_clock() - began[1]) * 1000

    def fail(self, exc):
        try:
            text = str(exc)
        except Exception:
            text = "(no message)"
        name = type(exc).__name__
        self.error = f"{name}: {text}" if text else name
        try:
            self.trace = "".join(traceback.format_exception(exc))
        except Exception:
            self.trace = self.error
        _host(self.iid, ERROR, self.error)


def _owner():
    if threading.get_ident() == _main_thread and _current:
        return _current[-1]
    if _objects:
        return next(reversed(_objects.values()))
    raise LapixError("no rules are running")


class _Stream:
    """print() goes to the terminal, if there is one."""
    encoding, errors = "utf-8", "replace"

    def write(self, text):
        if not isinstance(text, str):
            raise TypeError(f"write() argument must be str, not {type(text).__name__}")
        try:
            os.write(1, text.encode("utf-8", "replace"))
        except OSError:
            pass
        return len(text)

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def flush(self):
        pass

    def isatty(self):
        return False

    def writable(self):
        return True

    def readable(self):
        return False


# -- the `lapix` module that rules use -----------------------------------
lapix = types.ModuleType("lapix", "The rules of a game: its objects, its player, its keys and sounds.")


# -- the game's objects ----------------------------------------------------
def _ask(*args):
    if threading.get_ident() != _main_thread:
        raise LapixError("objects can only be used on the main thread")
    return _access(_owner().iid, *args)


class Thing:
    """One object in the game. You can also keep values of your own on it: coin.worth = 5"""

    def __init__(self, fixed):
        self.id = fixed

    def __repr__(self):
        return f"<{self.name} at {', '.join('%g' % n for n in self.position)}>" if self.exists else "<destroyed object>"

    def _do(self, action, *args):
        return _bridge(action, self.name, self.id, *args)

    name = property(lambda self: _ask("get", self.id, "name", 0))
    exists = property(lambda self: self.id not in _destroyed and _ask("exists", self.id) == 1)

    def destroy(self):
        if self.id in _destroyed or _ask("destroy", self.id) == NOTHING:
            raise LapixError("this object can't be destroyed" if self.exists else "this object was already destroyed")
        _destroyed.add(self.id)                     # The engine removes it at the end of this tick


def _axis(place, axis):
    def read(self):
        return self._state()[place][axis]

    def write(self, value):
        changed = list(self._state()[place])
        changed[axis] = value
        self._change(place, changed)
    return property(read, write)


def _triple(place, doc):
    return property(lambda self: self._state()[place], lambda self, values: self._change(place, values), doc=doc)


class Thing3D(Thing):
    """An object in the world: x goes right, y up and z away from the camera. Angles are in degrees."""

    def _state(self):
        """Position, angles, scale and, for a camera, the point it looks at.

        Asked for once per tick, and no more once Python has moved the object: each question takes time."""
        kept = self.__dict__.get("_kept")
        if kept is None or kept[0] not in (_ticks, "mine"):
            numbers = [float(n) for n in self._do("place of").split("|")]
            kept = self.__dict__["_kept"] = (_ticks, [tuple(numbers[n:n + 3]) for n in range(0, len(numbers), 3)])
        return kept[1]

    def _change(self, place, values):
        x, y, z = (float(v) for v in values)
        state = self._state()
        if place >= len(state):
            raise LapixError(f"{self.name} has no {('position', 'rotation', 'scale', 'target')[place]}")
        if state[place] != (x, y, z):
            state[place] = x, y, z
            self.__dict__["_kept"] = _ticks if self._collides() else "mine", state       # Collisions move it too
            _moved.setdefault(self.id, set()).add(place)            # Sent when the script is done

    def _send(self, places):
        for place in sorted(places):
            _bridge(("place", "turn", "resize", "aim")[place], self.name, self.id, *self._state()[place])

    def _collides(self):
        """Whether let_collide() was used for it."""
        if "_colliding" not in self.__dict__:
            self.__dict__["_colliding"] = self._get_field("hit of") is not None
        return self.__dict__["_colliding"]

    def _get_field(self, question):
        """An answer from the events, or None if they don't have it."""
        try:
            return self._do(question)
        except LapixError:
            return None

    @property
    def hit(self):
        """What it touched since the last tick, following real shapes, or None. Needs let_collide()."""
        fixed = int(float(self._do("hit of")))
        return _thing(fixed) if fixed else None

    def glide_to(self, x, y, z, speed):
        """Moves by itself. speed: units per second. It goes on until it arrives, or until halt()."""
        self._glide("glide", x, y, z, speed)

    def follow_path(self, places, speed):
        """Glides past all these (x, y, z) places."""
        *between, last = places
        self._glide("follow", *last, speed, "|".join("%g,%g,%g" % tuple(place) for place in between))

    def _glide(self, how, x, y, z, speed, *between):
        _send_moves()
        self._do(how, float(x), float(y), float(z), speed / 7.5, *between)
        self.__dict__["_glides"] = True
        self.refresh()

    def halt(self):
        """Stops gliding."""
        self._do("halt")
        self.refresh()

    @property
    def gliding(self):
        return float(self._do("speed of")) != 0

    def height_at(self, x, z):
        """How high a landscape is at a place, or None beside it."""
        width, depth, height, last, grid = self._landscape()
        middle = self.position
        a, b = ((x - middle[0]) / width + 0.5) * last, ((z - middle[2]) / depth + 0.5) * last
        if not (0 <= a <= last and 0 <= b <= last):
            return None
        column, row = min(int(a), last - 1), min(int(b), last - 1)
        a, b, at = a - column, b - row, row * (last + 1) + column
        near, far = (grid[at], grid[at + 1]), (grid[at + last + 1], grid[at + last + 2])
        # Each square is two triangles
        rise = (near[1] - near[0]) * a + (far[1] - near[1]) * b if a > b else (far[1] - far[0]) * a + (far[0] - near[0]) * b
        return middle[1] + (near[0] + rise) * height

    def _landscape(self):
        path = self._do("ground of")
        if path not in _landscapes:
            with open(path) as file:
                _, _, width, depth, height, last, heights = file.readline().split()
            _landscapes[path] = (float(width), float(depth), float(height), int(last),
                                 [int(heights[n:n + 4], 16) / 65535 for n in range(0, len(heights), 4)])
        return _landscapes[path]

    @property
    def text(self):
        return self._do("get text of")

    @text.setter
    def text(self, value):
        self._do("set text of", str(value))

    def emit(self, amount):
        """How many particles per second it makes from now on. 0 stops it."""
        self._do("emit", int(amount))

    def refresh(self):
        """Look again where it is. Needed when the engine moves something that the rules have moved too."""
        self.__dict__.pop("_kept", None)

    x, y, z = _axis(0, 0), _axis(0, 1), _axis(0, 2)
    pitch, yaw, roll = _axis(1, 0), _axis(1, 1), _axis(1, 2)
    position = _triple(0, "(x, y, z)")
    rotation = _triple(1, "(pitch, yaw, roll): nodding, turning and tilting")
    scale = _triple(2, "(across, up, deep): 1 is the size it was made with")
    target = _triple(3, "Only for a camera: the point it looks at")

    def move_to(self, x, y, z):
        self.position = x, y, z

    def look_at(self, x, y, z):
        """Points a camera at a place."""
        self.target = x, y, z

    def move_forward(self, distance):
        """Moves over the ground, the way it is turned."""
        x, y, z = self.position
        turned = math.radians(self.yaw)
        self.position = x + math.sin(turned) * distance, y, z + math.cos(turned) * distance

    def face(self, x, z):
        """Turns towards a place on the ground."""
        here = self.position
        pitch, _, roll = self.rotation
        self.rotation = pitch, math.degrees(math.atan2(x - here[0], z - here[2])), roll

    def distance_to(self, other):
        return math.dist(self.position, other.position)

    @property
    def box(self):
        """Its (width, height, depth) in the world, without counting how it is turned."""
        size = self.__dict__.get("_box")
        if size is None:
            size = self.__dict__["_box"] = tuple(float(n) for n in self._do("box of").split("|"))
        state = self._state()
        return tuple(a * b for a, b in zip(size, state[2])) if len(state) > 2 else size

    def touches(self, other):
        if isinstance(other, Things):
            return next((thing for thing in other if thing.id != self.id and self.touches(thing)), None)
        return all(abs(a - b) * 2 < c + d for a, b, c, d in zip(self.position, other.position, self.box, other.box))

    @property
    def visible(self):
        return self.__dict__.get("_visible", True)

    @visible.setter
    def visible(self, on):
        if self.__dict__.get("_visible") != bool(on):
            self._do("show" if on else "hide")
            self.__dict__["_visible"] = bool(on)

    def paint(self, material):
        """material: the name it got when the game was built."""
        self._do("paint", str(material))

    def play_frames(self, first, last, speed=25):
        """Plays a part of an animated model's frames."""
        self._do("play frames of", int(first), int(last), float(speed))


class _Mesh:
    """The floors, walls and ceilings of a model that is solid as it is, from the file add_model(solid=True) made."""
    CELL = 5.0                                  # Small, since every step asks for what is near

    def __init__(self, path):
        import array
        numbers = array.array("f")
        with open(path, "rb") as file:
            numbers.frombytes(file.read())
        self.floors, self.walls, self.ceilings = {}, {}, {}
        across, deep = numbers[1::10] + numbers[4::10] + numbers[7::10], numbers[3::10] + numbers[6::10] + numbers[9::10]
        self.area = (min(across), max(across), min(deep), max(deep)) if len(across) else (0, 0, 0, 0)
        for n in range(0, len(numbers) - 9, 10):
            kind, *points = numbers[n:n + 10]
            x, y, z = points[0::3], points[1::3], points[2::3]
            into = (self.floors, self.walls, self.ceilings)[int(kind)]
            if kind == 1:
                shape = self._wall(x, y, z)
            else:                                   # Its height at a place: a + b * x + c * z
                turn = (x[1] - x[0]) * (z[2] - z[0]) - (x[2] - x[0]) * (z[1] - z[0])
                if abs(turn) < 1e-6:
                    continue
                along = ((y[1] - y[0]) * (z[2] - z[0]) - (y[2] - y[0]) * (z[1] - z[0])) / turn
                deep = ((x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])) / turn
                side = 1 if turn > 0 else -1
                shape = (y[0] - along * x[0] - deep * z[0], along, deep,
                         tuple((x[i], z[i], (x[j] - x[i]) * side, (z[j] - z[i]) * side) for i, j in ((0, 1), (1, 2), (2, 0))), min(y), max(y))
            for column in range(int(min(x) // self.CELL), int(max(x) // self.CELL) + 1):
                for row in range(int(min(z) // self.CELL), int(max(z) // self.CELL) + 1):
                    into.setdefault((column, row), []).append(shape)

    @staticmethod
    def _wall(x, y, z):
        """Seen from above a wall is a line: its longest side."""
        i, j = max(((0, 1), (1, 2), (2, 0)), key=lambda p: (x[p[0]] - x[p[1]]) ** 2 + (z[p[0]] - z[p[1]]) ** 2)
        return x[i], z[i], x[j] - x[i], z[j] - z[i], min(y), max(y), tuple(zip(x, y, z))

    def heights(self, shapes, x, z):
        for base, along, deep, sides, low, high in shapes.get((int(x // self.CELL), int(z // self.CELL)), ()):
            for px, pz, dx, dz in sides:
                if dx * (z - pz) - dz * (x - px) < -1e-3:
                    break
            else:
                yield min(max(base + along * x + deep * z, low), high)

    def near(self, x, z, far):
        found, seen = [], set()
        for column in range(int((x - far) // self.CELL), int((x + far) // self.CELL) + 1):
            for row in range(int((z - far) // self.CELL), int((z + far) // self.CELL) + 1):
                for wall in self.walls.get((column, row), ()):
                    if id(wall) not in seen:
                        seen.add(id(wall))
                        found.append(wall)
        return found


class _Pointer:
    """The mouse for looking around. SDL catches it and tells how far it moved, so there are no edges to run into."""

    @property
    def takes_escape(self):
        """Browsers let go of the mouse by themselves at Escape, and a click catches it again."""
        return "_web_read" in globals()

    _caught = lost = False                      # lost: the browser let go of the mouse in this tick

    def movement(self):
        across, down, *caught = _ask("look", 1).split()
        if caught:
            self.lost, self._caught = self._caught and caught[0] == "0", caught[0] == "1"
        return float(across), float(down), 0, 0

    # The player forgets the last place when it lets go of the pointer
    def _let_go(self, _):
        self._caught = self.lost = False
        _ask("look", 0)

    last = property(lambda self: None, _let_go)


class Player:
    """Walks through the world as the camera. Made by first_person(), and then it is lapix.player."""
    WIDTH = 3                                   # Half of it
    STEEPEST = 1.3                              # The steepest landscape it climbs: height by distance

    def __init__(self, solid, camera, speed, jump, gravity, height, step, keys, turning=0.12, heading=(0, 0), run=None):
        import time
        self.solid, self.camera, self.speed, self.jump, self.gravity = list(solid), camera, speed, jump, gravity
        self.height, self.step, self.keys, self.turning = height, step, keys, turning
        self.run = run                          # The speed with shift, or None
        self.falling, self.standing_on, self._boxes, self._cells = 0, None, {}, {}
        self.bodies, self._round = {}, {}       # People and animals it can't walk through: {name: (half the width, height)}
        self.flying = False                     # True: through walls and up into the air, for looking at a level
        self.frozen = False                     # True stops walking and looking, for a conversation or a menu
        self.escapes = True                     # Escape lets go of the mouse. A menu does that by itself
        self.walked = 0.0                       # How far, for footsteps
        self._turn, self._tilt = map(float, heading)
        self._pointer, self._free, self._escape = _Pointer(), False, False
        self._clock, self._then, self._pace, self._lag = time.perf_counter, None, 0.02, 0.0
        self._feet = None                       # Where it is. The eyes follow a little later on steps
        _every_frame(self._tick)

    on_ground = property(lambda self: self.standing_on is not None)
    pace = property(lambda self: self._pace)    # The seconds between two ticks, evened out

    @property
    def position(self):
        """(x, y, z) of the eyes. Changing it puts the player somewhere else at once."""
        if self._feet is None:
            x, y, z = self.camera.position
            self._feet = x, y - self.height, z
        x, y, z = self._feet
        return x, y + self.height, z

    @position.setter
    def position(self, place):
        x, y, z = map(float, place)
        self._feet, self.falling, self.standing_on, self._lag = (x, y - self.height, z), 0, None, 0.0
        self._show()

    @property
    def heading(self):
        """(turn, tilt) in degrees: 0, 0 looks along z, 90, 0 along x."""
        return self._turn, self._tilt

    @heading.setter
    def heading(self, value):
        self._turn, self._tilt = float(value[0]), max(-85.0, min(85.0, float(value[1])))

    @property
    def ahead(self):
        """(x, y, z): one step in the direction it looks."""
        turn, tilt = math.radians(self._turn), math.radians(self._tilt)
        return math.sin(turn) * math.cos(tilt), math.sin(tilt), math.cos(turn) * math.cos(tilt)

    def looks_at(self, thing, far=20, angle=25):
        """Whether something is close and in the middle of the view. thing: an object or a place."""
        there = thing if isinstance(thing, (tuple, list)) else thing.position
        x, y, z = (a - b for a, b in zip(there, self.position))
        distance = math.sqrt(x * x + y * y + z * z)
        if distance > far:
            return False
        ahead = self.ahead
        return distance < 1 or (x * ahead[0] + y * ahead[1] + z * ahead[2]) / distance > math.cos(math.radians(angle))

    # -- what is around it
    def _look_again(self):
        """Where everything solid is. What stands still is only asked for a few times a second, because asking takes time."""
        full = _ticks % 20 == 0 or not self._boxes
        if full:
            things = [thing for name in self.solid for thing in Things(name)]
            self._boxes, self._cells = {thing.id: self._boxes.get(thing.id) for thing in things}, {}
        for fixed, known in list(self._boxes.items()):
            if not full and known and known[1]:     # Stands still
                continue
            thing = _thing(fixed)
            if fixed in _destroyed:
                del self._boxes[fixed]
            elif full and not (known and known[1]) or known and known[1] is None and (
                    thing.__dict__.get("_glides") or thing.__dict__.get("_kept", (0,))[0] == "mine"):
                x, y, z = thing.position
                ground = known[1] if known else thing._get_field("ground of")
                if ground and ground.endswith(".solid"):
                    if ground not in _meshes:
                        _meshes[ground] = _Mesh(ground)
                    self._boxes[fixed] = thing, _meshes[ground], True, (x, y, z)
                    continue
                wide, high, deep = thing.box
                turned = math.radians(thing.yaw)
                self._boxes[fixed] = thing, ground, thing.visible, (
                    x, y, z, wide / 2, high / 2, deep / 2, math.sin(turned), math.cos(turned))

        if full and self.bodies:
            self._round = {thing.id: (thing, size, None) for name, size in self.bodies.items() for thing in Things(name)}
        for fixed, (thing, size, place) in list(self._round.items()):
            if fixed in _destroyed:
                del self._round[fixed]
            elif place is None or thing.__dict__.get("_glides") or thing.__dict__.get("_kept", (0,))[0] == "mine":
                self._round[fixed] = thing, size, thing.position

    def _around(self, x, z):
        """What is solid near a place, as in _boxes. A world of many models has most of them far away."""
        cell = int(x // 64), int(z // 64)
        if cell not in self._cells:
            low, left = cell[0] * 64 - 16, cell[1] * 64 - 16
            self._cells[cell] = [fixed for fixed, (_, kind, _, box) in self._boxes.items() if not isinstance(kind, _Mesh) or (
                kind.area[0] + box[0] <= low + 96 and kind.area[1] + box[0] >= low and kind.area[2] + box[2] <= left + 96 and kind.area[3] + box[2] >= left)]
        return [self._boxes[fixed] for fixed in self._cells[cell] if fixed in self._boxes]

    def _floors(self, x, z):
        """(height, thing) of everything that can be stood on at a place, at any height."""
        for thing, kind, there, box in self._around(x, z):
            if isinstance(kind, _Mesh):
                for height in kind.heights(kind.floors, x - box[0], z - box[2]):
                    yield height + box[1], thing
            elif kind:
                height = thing.height_at(x, z)
                if height is not None:
                    yield height, thing
            elif there and self._beside(box, x, z, 0):
                yield box[1] + box[4], thing

    @staticmethod
    def _beside(box, x, z, far):
        bx, _, bz, wide, _, deep, sine, cosine = box
        x1, z1 = x - bx, z - bz
        return abs(x1 * cosine - z1 * sine) < wide + far and abs(x1 * sine + z1 * cosine) < deep + far

    def _floor(self, x, z, feet):
        """The highest one it can stand on or step up to, as (height, thing)."""
        best = None, None
        for height, thing in self._floors(x, z):
            if height <= feet + self.step and (best[0] is None or height > best[0]):
                best = height, thing
        return best

    def ground_below(self):
        """How high the ground is under the feet, or None if there is none. Looks from as high as the eyes."""
        x, y, z = self.position
        return max((height for height, _ in self._floors(x, z) if height <= y), default=None)

    def inside(self):
        """The name of a box the eyes are in, which should never happen."""
        x, y, z = self.position
        for thing, kind, there, box in self._boxes.values():
            if there and not kind and self._beside(box, x, z, 0) and abs(y - box[1]) < box[4]:
                return thing.name

    def _pushed_out(self, x, z, feet):
        """The nearest place that isn't in a wall, and whether that worked."""
        low, high, far = feet + self.step, feet + self.height + 1, self.WIDTH
        for _ in range(4):
            deepest, way = 1e-3, None
            for thing, kind, there, box in self._around(x, z):
                if isinstance(kind, _Mesh):
                    bx, by, bz = box
                    for px, pz, dx, dz, bottom, top, corners in kind.near(x - bx, z - bz, far):
                        if bottom + by >= high or top + by <= low:
                            continue
                        long = dx * dx + dz * dz
                        along = max(0.0, min(1.0, ((x - bx - px) * dx + (z - bz - pz) * dz) / long)) if long else 0.0
                        ox, oz = x - bx - px - along * dx, z - bz - pz - along * dz
                        distance = math.hypot(ox, oz)
                        if far - distance > deepest and self._wall_is_there(corners, along, px, pz, dx, dz, low - by, high - by):
                            deepest = far - distance
                            way = (ox / distance, oz / distance) if distance > 1e-6 else (dz / math.sqrt(long), -dx / math.sqrt(long))
                elif not kind and there and box[1] + box[4] > low and box[1] - box[4] < high and self._beside(box, x, z, far):
                    bx, _, bz, wide, _, deep, sine, cosine = box
                    x1, z1 = (x - bx) * cosine - (z - bz) * sine, (x - bx) * sine + (z - bz) * cosine
                    ox, oz = x1 - max(-wide, min(wide, x1)), z1 - max(-deep, min(deep, z1))
                    distance = math.hypot(ox, oz)
                    if distance > 1e-6:
                        out, ox, oz = far - distance, ox / distance, oz / distance
                    elif wide - abs(x1) < deep - abs(z1):
                        out, ox, oz = far + wide - abs(x1), math.copysign(1, x1), 0
                    else:
                        out, ox, oz = far + deep - abs(z1), 0, math.copysign(1, z1)
                    if out > deepest:
                        deepest, way = out, (ox * cosine + oz * sine, oz * cosine - ox * sine)
            for thing, (wide, tall), (bx, by, bz) in self._round.values():
                distance = math.hypot(x - bx, z - bz)
                if far + wide - distance > deepest and by < high and by + tall > low and thing.visible:
                    deepest, way = far + wide - distance, ((x - bx) / distance, (z - bz) / distance) if distance > 1e-6 else (1.0, 0.0)
            if way is None:
                return x, z, True
            x, z = x + way[0] * (deepest + 1e-3), z + way[1] * (deepest + 1e-3)
        return x, z, False

    @staticmethod
    def _wall_is_there(corners, along, px, pz, dx, dz, low, high):
        """Whether a triangle has anything between two heights at this part of the wall."""
        long = math.sqrt(dx * dx + dz * dz) or 1.0
        at, ways = along * long, []
        spots = [(((x - px) * dx + (z - pz) * dz) / long, y) for x, y, z in corners]
        for (a, ya), (b, yb) in ((spots[0], spots[1]), (spots[1], spots[2]), (spots[2], spots[0])):
            if min(a, b) - 0.01 <= at <= max(a, b) + 0.01:
                ways += (ya, yb) if abs(a - b) < 0.01 else (ya + (yb - ya) * (at - a) / (b - a),)
        return bool(ways) and min(ways) < high and max(ways) > low

    def _allowed(self, x, z, feet, x0, z0):
        """No walking off the end of the world or up a cliff."""
        lowest, distance = None, math.hypot(x - x0, z - z0)
        for height, thing in self._floors(x, z):
            lowest = height if lowest is None else min(lowest, height)
            kind = self._boxes[thing.id][1]
            if isinstance(kind, str) and height > feet:
                rise = height - max(feet, thing.height_at(x0, z0) or feet)
                if height - feet > self.step or rise > distance * self.STEEPEST:
                    return False
        return lowest is not None

    # -- every tick
    def _tick(self):
        now = self._clock()
        passed = 0.02 if self._then is None else now - self._then
        self._then = now
        self._pace += (max(0.008, min(0.05, passed)) - self._pace) * 0.1        # Even, although Windows' clock isn't
        self._look_again()
        self._look()
        self._walk(self._pace)
        self._show()

    def _look(self):
        """The mouse. Escape lets go of the pointer, and catches it again."""
        escape = self.escapes and _key_down("escape")
        if escape and not self._escape and not getattr(self._pointer, "takes_escape", False):
            self._free = not self._free
            self.camera._get_field("show pointer" if self._free else "hide pointer")
        self._escape = escape
        if self._free or not _ask("front"):
            self._pointer.last = None
            return
        across, down, right, lower = self._pointer.movement()
        if not self.frozen:
            self._turn += across * self.turning + right * 100 * self._pace
            self._tilt = max(-85.0, min(85.0, self._tilt - down * self.turning - lower * 60 * self._pace))

    def free_pointer(self, free=True):
        """Lets go of the mouse, for a menu, or catches it again."""
        if self._free != free:
            self._free = free
            self.camera._get_field("show pointer" if free else "hide pointer")

    def _wishes(self):
        """Where the player wants to go: ahead and to the right, from -1 to 1, and whether to jump."""
        forward, back, left, right, jump = (bool(_key_down(key)) for key in self.keys)
        return forward - back, right - left, jump

    def _runs(self):
        return bool(self.run and _key_down("shift"))

    def _rises(self, jump):
        """While flying: 1 is up, -1 down."""
        return (jump or _key_down("space")) - _key_down("ctrl")

    def _walk(self, time):
        x, eyes, z = self.position
        feet = eyes - self.height
        ahead, aside, jump = (0, 0, False) if self.frozen else self._wishes()
        if self.flying:
            pace = (self.run if self._runs() else self.speed) * time / max(1, math.hypot(ahead, aside))
            turn, way = math.radians(self._turn), self.ahead
            rise = 0 if self.frozen else self._rises(jump)
            self._feet = (x + (way[0] * ahead + math.cos(turn) * aside) * pace, feet + way[1] * ahead * pace + rise * self.speed * time,
                          z + (way[2] * ahead - math.sin(turn) * aside) * pace)
            self.falling, self.standing_on, self._lag = 0, None, 0.0
            return
        x0, z0 = x, z
        if ahead or aside:
            turn = math.radians(self._turn)
            speed = self.run if self._runs() else self.speed
            pace = speed * time / max(1, math.hypot(ahead, aside))              # A stick that is only pushed halfway walks slowly
            dx = (math.sin(turn) * ahead + math.cos(turn) * aside) * pace
            dz = (math.cos(turn) * ahead - math.sin(turn) * aside) * pace
            for tx, tz in ((x + dx, z + dz), (x + dx, z), (x, z + dz)):       # Slides along what it can't enter
                tx, tz, clear = self._pushed_out(tx, tz, feet)
                if clear and math.hypot(tx - x, tz - z) <= pace * 2 + 0.01 and self._allowed(tx, tz, feet, x, z):
                    x, z = tx, tz
                    break
        else:                                                               # Something may have come to it
            tx, tz, clear = self._pushed_out(x, z, feet)
            if clear and self._allowed(tx, tz, feet, x, z):
                x, z = tx, tz
        top, thing = self._floor(x, z, feet)
        for height, other in self._floors(x, z):                              # A landscape has no underside
            if isinstance(self._boxes[other.id][1], str) and height > feet and (top is None or height > top):
                top, thing = height, other
                feet = max(feet, height) if self.falling < 0 else feet        # Jumping into a slope
        before = feet
        if self.on_ground and jump:
            self.falling, self.standing_on = -self.jump, None
        if self.falling >= 0 and top is not None and (feet <= top or self.on_ground and feet - top <= self.step):
            feet, self.falling, self.standing_on = top, 0, thing              # Also stays on the ground going downhill
            self._lag = max(-self.height / 2, min(self.height / 2, self._lag + before - feet))
        else:
            self.standing_on = None
            self.falling = min(self.falling + self.gravity * time, 200)
            feet -= self.falling * time
            if self.falling < 0:
                for _, kind, _, box in self._around(x, z):                    # The head against a ceiling
                    if isinstance(kind, _Mesh):
                        for height in kind.heights(kind.ceilings, x - box[0], z - box[2]):
                            if before + self.height - 1 <= height + box[1] < feet + self.height + 1:
                                feet, self.falling = min(before, feet), 0
            elif top is not None and feet <= top:
                feet, self.falling, self.standing_on = top, 0, thing
        if self.on_ground:
            self.walked += math.hypot(x - x0, z - z0)
        self._lag *= math.exp(-12 * time)
        self._feet = x, feet, z

    def solid_lines(self, far=80):
        """The edges of everything it can stand on or bump into nearby, for lapix.lines(): floors green, walls red, bodies yellow."""
        x, _, z = self.position
        out = []
        def ring(points, colour):
            out.extend((a, b, colour) for a, b in zip(points, points[1:] + points[:1]))
        for thing, kind, there, box in self._boxes.values():
            if isinstance(kind, _Mesh):
                bx, by, bz = box
                for *_, corners in kind.near(x - bx, z - bz, far):
                    ring([(a + bx, b + by + 0.05, c + bz) for a, b, c in corners], (255, 80, 64))
                cells, seen = int(far // kind.CELL), set()
                column, row = int((x - bx) // kind.CELL), int((z - bz) // kind.CELL)
                for i in range(column - cells, column + cells + 1):
                    for j in range(row - cells, row + cells + 1):
                        for shape in kind.floors.get((i, j), ()):
                            if id(shape) not in seen:
                                seen.add(id(shape))
                                base, along, deep, sides, _, _ = shape
                                spots = [(px, pz) for px, pz, _, _ in sides]
                                ring([(px + bx, base + along * px + deep * pz + by + 0.1, pz + bz) for px, pz in spots], (96, 224, 96))
            elif there and not kind:
                ring_ = self._corners(box[:3], box[3], box[5], box[6], box[7])
                self._cage(ring, ring_, box[1] - box[4], box[1] + box[4], (255, 80, 64))
        for thing, (wide, tall), place in self._round.values():
            if thing.visible and place and math.hypot(place[0] - x, place[2] - z) < far * 3:
                self._cage(ring, self._corners(place, wide, wide, 0, 1), place[1], place[1] + tall, (248, 216, 64))
        return out

    @staticmethod
    def _corners(place, wide, deep, sine, cosine):
        return [(place[0] + a * wide * cosine + b * deep * sine, place[2] - a * wide * sine + b * deep * cosine) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    @staticmethod
    def _cage(ring, corners, low, high, colour):
        for y in (low, high):
            ring([(x, y, z) for x, z in corners], colour)
        for x, z in corners:
            ring([(x, low, z), (x, high, z)], colour)

    def _show(self):
        x, y, z = self.position
        ahead = self.ahead
        y += self._lag if abs(self._lag) > 0.01 else 0
        self.camera.position = x, y, z
        self.camera.look_at(x + ahead[0] * 1000, y + ahead[1] * 1000, z + ahead[2] * 1000)


def _first_person(solid, camera="Camera", speed=30, jump=60, gravity=150, height=14, step=4,
                  keys=("w", "s", "a", "d", "space"), turning=0.12, heading=(0, 0), run=None):
    """Walk with the keys and look with the mouse, on and into the things with these names."""
    lapix.player = Player(solid, Things(camera)[0], speed, jump, gravity, height, step, keys, turning, heading, run)
    return lapix.player


class Panel(Thing3D):
    """A picture that stays in front of the camera. Made by add_panel()."""
    DISTANCE = 2
    VIEW = 2 * math.tan(math.radians(36))       # The height of the view at distance 1

    x_on_view = y_on_view = 0
    _picture = _loaded = None
    _chosen = _hidden = False                   # Whether the rules chose the picture

    @property
    def picture(self):
        """The file it shows. None hides it."""
        return self._picture

    @picture.setter
    def picture(self, path):
        self._picture, self._chosen = path, True

    @property
    def visible(self):
        return bool(self._picture) and not self._hidden

    @visible.setter
    def visible(self, on):
        self._hidden = not on

    def draw(self, wide, high, dots):
        """Shows a picture that the game made itself: 4 bytes for each dot, blue, green, red and how solid it is, from the top left.
        Drawing again changes the picture, so this can happen as often as needed."""
        if len(dots) != 4 * wide * high:
            raise ValueError("a picture of %d x %d needs %d bytes, not %d" % (wide, high, 4 * wide * high, len(dots)))
        data = bytes([0, 0, 2]) + bytes(9) + bytes([wide & 255, wide >> 8, high & 255, high >> 8, 32, 0x28]) + dots
        self.__dict__["_drawings"] = n = self.__dict__.get("_drawings", 0) + 1
        self.picture = Text._store("live-%s.tga" % self.id, data)
        self._loaded = None

    def follow(self, place, ahead):
        if self._picture and self._picture != self._loaded:
            _bridge("load picture", "Camera", Things("Camera")[0].id, "panel " + self.name, str(self._picture).replace("/", "\\"))
            self._loaded = self._picture
            self.paint("panel " + self.name)    # A thing keeps a copy of the material as it was
        Thing3D.visible.fset(self, self.visible)
        if not self.visible:
            return
        turn, tilt = math.atan2(ahead[0], ahead[2]), math.asin(max(-1, min(1, ahead[1])))
        right = math.cos(turn), 0, -math.sin(turn)
        up = -math.sin(tilt) * math.sin(turn), math.cos(tilt), -math.sin(tilt) * math.cos(turn)
        far, view = self.DISTANCE, self.VIEW * self.DISTANCE
        self.position = [p + a * far + r * self.x_on_view * view + u * self.y_on_view * view
                         for p, a, r, u in zip(place, ahead, right, up)]
        self.rotation = -math.degrees(tilt), math.degrees(turn), 0
        if not self.__dict__.get("_sized"):
            self.__dict__["_sized"] = True
            wide, high, _ = self.scale
            self.scale = wide * view, high * view, 1


_panels = []


_python_open = open                         # Its own, also where games open their files in another way


def _panel(name, x=None, y=None, picture=None):
    """A panel of the frame. x, y: moves it, in parts of the view's height from the middle."""
    thing = Things(name)[0]
    if not isinstance(thing, Panel):
        thing.__class__ = Panel
        thing.__dict__["_visible"] = False      # The game hides it when it starts
        _panels.append(thing)
    if x is not None:
        thing.x_on_view = x
    if y is not None:
        thing.y_on_view = y
    if picture is not None:
        thing.picture = picture
    return thing


def _start_panel(name, x, y, picture):
    """After the rules were read, which may have changed it already."""
    thing = _panel(name)
    thing.x_on_view, thing.y_on_view = thing.__dict__.get("x_on_view", x), thing.__dict__.get("y_on_view", y)
    if not thing._chosen:
        thing._picture = picture


class _Letters:
    """The pixel font, from the file that tools/pack_font.py makes. All letters have 14 rows of dots."""
    ROWS = 14

    def __init__(self, path):
        import array
        with open(path, "rb") as file:
            data = file.read()
        count = int.from_bytes(data[4:8], "little")
        self.codes = array.array("H", data[8:8 + 2 * count])
        self.widths, self.dots = data[8 + 2 * count:8 + 3 * count], data[8 + 3 * count:]
        self.known, self.dotted = {}, {}

    def __getitem__(self, letter):
        """(width, 14 numbers whose highest of 16 bits is the left dot). Unknown letters are a box."""
        if letter not in self.known:
            import bisect
            import struct
            code = ord(letter)
            n = bisect.bisect_left(self.codes, code) if code < 65536 else len(self.codes)
            if n < len(self.codes) and self.codes[n] == code:
                self.known[letter] = self.widths[n], struct.unpack_from("<14H", self.dots, 28 * n)
            else:
                self.known[letter] = 8, (0, 0, 0xFC00) + (0x8400,) * 7 + (0xFC00, 0, 0, 0)
        return self.known[letter]

    def ink(self, letter):
        """The dots of a letter: [(row, column)]."""
        if letter not in self.dotted:
            self.dotted[letter] = [(r, n) for r, bits in enumerate(self[letter][1]) for n in range(16) if bits & 0x8000 >> n]
        return self.dotted[letter]


class _Font:
    """One font at one size: the pixel font larger, bolder or leaning, or the letters of a font file."""

    def __init__(self, file, size, bold, italic):
        if Text._letters is None:
            Text._letters = _Letters("pixel12.letters")
        self.file, self.size, self.bold, self.italic, self.known = file, float(size), bold, italic, {}
        if file:
            if "_web_write" in globals():       # There the page has the file, and the engine doesn't
                with open(file, "rb") as source:
                    globals()["_web_write"](file, source.read())
            answer = _ask("letter", file, self.size, " ")
            if answer == NOTHING:
                raise LapixError("%s is no font. Fonts end in .ttf or .otf" % file)
            self.ROWS = int(answer.split(" ")[0])
            self.times = max(1, round(self.ROWS / 16))
        else:
            self.times = max(1, round(self.size / 12))
            self.ROWS = _Letters.ROWS * self.times

    def __getitem__(self, letter):
        return self._look(letter)[0],

    def ink(self, letter):
        return self._look(letter)[1]

    def _look(self, letter):
        """(width, [(row, column)])"""
        if letter not in self.known:
            told = _ask("letter", self.file, self.size, letter).split(" ") if self.file else ()
            if len(told) > 2:
                wide, dots, thick = int(told[1]), [(r, n) for r, row in enumerate(told[2:]) for n, dot in enumerate(row) if dot == "1"], max(1, round(self.size / 24))
            else:                               # Of the pixel font, also where a font file hasn't got a letter
                many, thick, down = self.times, self.times, (self.ROWS - _Letters.ROWS * self.times) // 2 if self.file else 0
                wide, dots = Text._letters[letter][0] * many, [(r * many + a + down, n * many + b) for r, n in Text._letters.ink(letter) for a in range(many) for b in range(many)]
                dots = [dot for dot in dots if 0 <= dot[0] < self.ROWS]
            if self.bold and dots:
                wide, dots = wide + thick, sorted({(r, n + more) for r, n in dots for more in range(thick + 1)})
            if self.italic:
                dots = [(r, n + (self.ROWS - r) // 5) for r, n in dots]
            self.known[letter] = wide, dots
        return self.known[letter]


class Text(Panel):
    """Words in pixel letters in front of the camera. Made by add_textbox(). Parts in another colour: "{gold}Mira{}: Hello!"

    One picture holds the whole page. How early a letter comes is written into the picture's transparency, so that showing
    one letter more is a single number for the graphics card."""
    COLOURS = {"white": (248, 240, 224), "gold": (248, 200, 88), "grey": (152, 152, 168), "red": (248, 96, 72), "green": (120, 224, 120),
               "blue": (120, 184, 248), "selected": (32, 24, 40, 248, 200, 88)}                 # With three more numbers: what is behind the letters
    font, font_size, bold, italic, _fonts = "", 12, False, False, {}
    LINE = property(lambda self: self._type().ROWS + 1, doc="Pixels from one line to the next.")
    FOLDER, _letters, _made = None, None, {}
    size, inside, tab = (100, 20), (6, 3), 90   # In pixels: the panel, the empty border, and where text after a tab starts
    box = sound = None
    _pages, _shown, _steps, _pace, _arrow, _drawn = (), 0.0, 1, 0.0, False, 0

    def _type(self):
        """The letters it is written with."""
        key = self.font, self.font_size, bool(self.bold), bool(self.italic)
        if key == ("", 12, False, False):
            if Text._letters is None:
                Text._letters = _Letters("pixel12.letters")
            return Text._letters
        if key not in Text._fonts:
            Text._fonts[key] = _Font(*key)
        return Text._fonts[key]

    def set_font(self, font=None, size=None, bold=None, italic=None):
        """Other letters: the file of a font, "" for the pixel font, and how high they are in pixels of a picture 240 high. The pixel font has 12, 24, 36 and so on."""
        for name, value in ("font", font), ("font_size", size), ("bold", bold), ("italic", italic):
            if value is not None:
                self.__dict__[name] = value
        self._redraw()

    def _redraw(self):
        """Draws the same words once more, because something about them changed."""
        last = self.__dict__.get("_last_page")
        if last is not None and self.picture is not None:
            all_ = self._shown >= self._steps
            self._page(*last)
            if all_:
                self._shown = self._steps

    def write(self, text):
        """Shows the text at once. Nothing hides it."""
        self._pages = ()
        self._page(text, False)
        self._shown = self._steps

    def say(self, *pages, speed=30, sound=None, wait=True):
        """The text comes letter by letter. speed: letters in a second. sound: one to play with the letters.
        wait: an arrow at the end shows that next() goes on."""
        self._pages, self._pace, self.sound, self._waits = pages[1:], speed / 60, sound, wait
        self._page(pages[0], wait)

    def next(self):
        """For the talk key: first the rest of the page, then the next page, then it closes. True while something is shown."""
        if not self.visible:
            return False
        if self.busy:
            self._shown = self._steps
        elif self._pages:
            page, *self._pages = self._pages
            self._page(page, self._waits)
        else:
            self.hide()
        return self.visible

    def hide(self):
        self._pages, self.picture = (), None

    @property
    def busy(self):
        """Whether letters are still coming."""
        return self.visible and self._shown < self._steps

    def _page(self, text, arrow):
        self.__dict__["_last_page"] = text, arrow
        if text:
            self.picture, self._steps = self._draw(str(text), arrow)
            self._shown, self._arrow, self._hidden = 0.0, arrow, False
        else:
            self.picture = None

    def follow(self, place, ahead):
        if self.box and self.box._hidden == self.visible:            # In the same picture as the words
            self.box._hidden = not self.visible
            self.box.follow(place, ahead)
        if self.visible:
            before = int(self._shown)
            self._shown = min(self._steps, self._shown + self._pace)
            if self.sound and int(self._shown) // 3 > before // 3:
                lapix.sounds[self.sound].play(channel=32)
            step = min(int(self._shown), 253)
            if self._arrow and not self.busy and _ticks // 20 % 2:
                step = 255
            if step != self._drawn or not self.__dict__.get("_sized"):
                self.__dict__["_sized"], self._drawn = True, step
                view = self.VIEW * self.DISTANCE / 240
                self.scale = self.size[0] * view, self.size[1] * view, 1 + step / 255
        Panel.follow(self, place, ahead)

    # -- drawing
    @classmethod
    def _split(cls, text):
        """[[(letter, colour), ...], ...]: pieces that stay together at the end of a line."""
        colour, words, n = cls.COLOURS["white"], [[]], 0
        while n < len(text):
            c = text[n]
            if c == "{" and "}" in text[n:]:
                name, n = text[n + 1:text.index("}", n)], text.index("}", n) + 1
                if name and name not in cls.COLOURS:
                    raise ValueError("unknown colour %r in a text: use one of %s, or {} for white" % (name, ", ".join(cls.COLOURS)))
                colour = cls.COLOURS[name or "white"]
                continue
            n += 1
            if c in "\n\t ":
                words += [[(c, colour)], []]
            elif ord(c) >= 0x2E80 and c not in "\uff0c\u3002\uff01\uff1f\u3001\uff1a\uff1b\uff09\u300d\u300f\u201d\u2026":            # Chinese and Japanese break anywhere, but not before these
                words += [[(c, colour)]]
            else:
                if words[-1] and ord(words[-1][-1][0]) >= 0x2E80 and ord(c) < 0x2000:
                    words += [[]]
                words[-1].append((c, colour))
        return [word for word in words if word]

    def _draw(self, text, arrow):
        wide, high = self.size
        letters = self._type()
        key = text, arrow, wide, high, self.tab, self.inside, letters
        if key not in Text._made:
            picture, count = self._paint(text, arrow, letters)
            Text._made[key] = None              # So that it counts for the name of the file
            Text._made[key] = self._save(bytes([0, 0, 2]) + bytes(9) + bytes([wide & 255, wide >> 8, high & 255, high >> 8, 32, 0x28]) + picture), count
        return Text._made[key]

    def _paint(self, text, arrow, letters):
        """(the dots, how many steps the words come in)"""
        (wide, high), (left, top), placed, line = self.size, self.inside, [], letters.ROWS + 1
        x, y = left, top
        for word in self._split(text):
            size = sum(letters[c][0] for c, _ in word if c not in "\n\t")
            if word[0][0] == "\n" or word[0][0] not in "\t " and x > left and x + size > wide - left:
                x, y = left, y + line
            if word[0][0] == "\t":
                x = left + self.tab
            elif word[0][0] != "\n":
                for c, colour in word:
                    placed.append((c, colour, x, y))
                    x += letters[c][0]
        if y + letters.ROWS > high and isinstance(letters, _Letters):                # Another font is cut off: it can change while the game runs
            raise ValueError("%s has %d lines, but only %d fit: %r" % (self.name, (y - top) // line + 1, (high - top - letters.ROWS) // line + 1, text))
        picture, count = bytearray(4 * wide * high), max(1, min(253, len(placed)))
        def dots(letter, colour, x, y, when):
            if len(colour) > 3:
                back = bytes(colour[:2:-1]) + bytes([when])
                for r in range(max(0, y - 1), min(high, y + letters.ROWS)):
                    picture[4 * (wide * r + x):4 * (wide * r + min(wide, x + letters[letter][0]))] = back * (min(wide, x + letters[letter][0]) - x)
            full, low = (bytes(max(0, int(part * n)) & 0xF8 for n in colour[2::-1]) + bytes([when]) for part in (1, 0.78))      # Shaded downwards
            dark, ink = bytes([24, 8, 8, when]), letters.ink(letter)
            for r, n in ink:                    # The shadow, one pixel to the right and down
                if y + r + 1 < high and x + n + 1 < wide:
                    at = 4 * (wide * (y + r + 1) + x + n + 1)
                    if not picture[at + 3]:
                        picture[at:at + 4] = dark
            for r, n in ink:
                if x + n < wide and y + r < high:
                    at = 4 * (wide * (y + r) + x + n)
                    picture[at:at + 4] = full if 2 * r < letters.ROWS else low
        for n, (letter, colour, x, y) in enumerate(placed):
            dots(letter, colour, x, y, 1 + n * count // max(len(placed), 1))
        if arrow:
            dots("\u25bc", self.COLOURS["gold"], wide - 16, high - 16, 255)
        return picture, count

    @classmethod
    def _save(cls, data):
        """Writes a picture where the 3D engine can open it."""
        return cls._store("%d.tga" % len(cls._made), data)

    @classmethod
    def _store(cls, name, data):
        if "_web_write" in globals():
            globals()["_web_write"]("/text%s" % name, data)
            return "/text%s" % name
        if cls.FOLDER is None:
            import atexit
            import shutil
            import tempfile
            cls.FOLDER = tempfile.mkdtemp(prefix="lapix")
            atexit.register(shutil.rmtree, cls.FOLDER, True)
        path = os.path.join(cls.FOLDER, name)
        with _python_open(path, "wb") as file:
            file.write(data)
        return path


class Menu(Text):
    """A menu like those of console games: up and down choose, left and right change, enter or space confirm. Made by add_menu().

    Rows are (words, function) or (words, settings, name, choices). choices: a range, shown as a bar, or {value: words}."""
    keys = {"up": ("up", "w"), "down": ("down", "s"), "left": ("left", "a"), "right": ("right", "d"), "choose": ("enter", "space", "e")}
    toggle = "escape", "enter"                  # What opens it. The first one also closes it
    title, rows, chosen, is_open = "", (), 0, False
    changed = None                              # A function that gets (name, value) after a setting changed
    sounds = None, None                         # For moving and for confirming
    dim = None
    _held, _again = frozenset(), 0

    def open(self, title=None, rows=None):
        self.title, self.rows = self.title if title is None else title, self.rows if rows is None else rows
        self.chosen, self.is_open = 0, True
        self._show()
        if lapix.player:
            self._was, lapix.player.frozen = lapix.player.frozen, True
            lapix.player.free_pointer(True)

    def close(self):
        if self.is_open:
            self.is_open = False
            self.hide()
            if lapix.player:
                lapix.player.frozen = self._was
                lapix.player.free_pointer(False)

    def _show(self):
        lines = ["{gold}%s{}" % self.title]
        for n, (words, *what) in enumerate(self.rows):
            line = "\u25b6" if n == self.chosen else "\u3000"
            if len(what) == 3:
                value, choices = what[0][what[1]], what[2]
                if isinstance(choices, range):
                    shown = "\ue000" * (value - choices[0]) + "{grey}" + "\ue001" * (choices[-1] - value)
                else:
                    shown = str(choices.get(value, value))
                words += "\t" + shown
            lines.append(("{gold}" if n == self.chosen else "") + line + words + "{}")
        self.write("\n".join(lines))
        if self.dim:
            self.dim.visible = True

    def hide(self):
        Text.hide(self)
        if self.dim:
            self.dim.visible = False

    def _adjust(self, way):
        words, *what = self.rows[self.chosen]
        if len(what) != 3:
            return False
        settings, name, choices = what
        values = list(choices)
        at = values.index(settings[name]) if settings[name] in values else 0
        at = max(0, min(len(values) - 1, at + way)) if isinstance(choices, range) else (at + way) % len(values)
        if values[at] != settings[name]:
            settings[name] = values[at]
            if self.changed:
                self.changed(name, values[at])
        return True

    def _down(self):
        """What the player holds: names of keys, and "key escape" for what opens the menu."""
        return {name for name, keys in self.keys.items() if any(_key_down(key) for key in keys)} | {"key " + key for key in self.toggle if _key_down(key)}

    def _tick(self):
        if lapix.player:
            lapix.player.escapes = False       # Escape is for the menu
        down = self._down()
        new, self._held = down - self._held, frozenset(down)
        if not self.is_open:
            let_go = lapix.player and getattr(lapix.player._pointer, "lost", False)      # Escape in a browser
            if self.rows and (let_go or any(name.startswith("key ") for name in new)):
                self._sound(1)
                self.open()
            return
        if down & {"up", "down", "left", "right"}:      # Held down, it goes on
            self._again += 1
            if self._again > 24 and self._again % 6 == 0:
                new = new | down & {"up", "down", "left", "right"}
        else:
            self._again = 0
        if "key " + (self.toggle or ("",))[0] in new:
            self._sound(1)
            self.close()
        elif "up" in new or "down" in new:
            self.chosen = (self.chosen + ("down" in new) - ("up" in new)) % len(self.rows)
            self._sound(0)
            self._show()
        elif "left" in new or "right" in new:
            if self._adjust(1 if "right" in new else -1):
                self._sound(0)
                self._show()
        elif "choose" in new:
            self._sound(1)
            if not self._adjust(1):
                self.rows[self.chosen][1]()
            if self.is_open:
                self._show()

    def _sound(self, which):
        if self.sounds[which]:
            lapix.sounds[self.sounds[which]].play(channel=31)


_texts = {}


def _start_text(name, kind, x, y, size, inside, tab, box, dim):
    thing = _panel(name)
    if not isinstance(thing, Text):
        thing.__class__ = {"text": Text, "menu": Menu}[kind]
        if kind == "menu":
            _every_frame(thing._tick)
    thing.size, thing.inside, thing.tab = size, inside, tab
    thing.x_on_view, thing.y_on_view = x, y
    thing.box, thing.__dict__["dim"] = _panel(box) if box else None, _panel(dim) if dim else None
    near = 1.5 if kind == "menu" else 1.8       # What is nearer is drawn later: other panels, words, and menus over everything
    thing.DISTANCE = near
    if dim:
        thing.dim.DISTANCE = near + 0.2
    if box:
        thing.box._hidden, thing.box.DISTANCE = True, near + 0.1
    if dim and not thing.__dict__.get("is_open"):
        thing.dim._hidden = True
    _texts[name] = thing


def _words(name):
    """Words from add_textbox(): .write() shows them, .say() letter by letter, .next() goes on, .hide()."""
    if name not in _texts:
        if _owner().busy:
            raise LapixError("texts and menus are there from at_start on. Ask for %r in a function with  at_start  above it, not at the top of the rules" % name)
        raise LapixError("there is no text or menu called %r. This frame has: %s" % (name, ", ".join(_texts) or "none"))
    return _texts[name]


class _Settings(dict):
    """What the player chose, kept until the next time. In a playtest nothing is read or kept."""

    def __init__(self, game, start):
        import json
        super().__init__(start)
        self._json, self._place = json, "".join(c if c.isalnum() else "-" for c in game.lower())
        try:
            kept = json.loads(self._read()) if not _tester else {}
        except Exception:                       # The first time, or the file is broken
            kept = {}
        self.update({name: value for name, value in kept.items() if name in start and type(value) is type(start[name])})

    def _file(self):
        home = os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        return os.path.join(home, self._place, "settings.json")

    def _read(self):
        if "_web_write" in globals():
            from js import localStorage
            return localStorage.getItem(self._place)
        with _python_open(self._file(), encoding="utf-8") as file:
            return file.read()

    def __setitem__(self, name, value):
        super().__setitem__(name, value)
        if _tester:
            return
        try:
            text = self._json.dumps(self)
            if "_web_write" in globals():
                from js import localStorage
                localStorage.setItem(self._place, text)
            else:
                os.makedirs(os.path.dirname(self._file()), exist_ok=True)
                with _python_open(self._file(), "w", encoding="utf-8") as file:
                    file.write(text)
        except Exception as problem:            # A full disk or a private window: the game goes on
            print("settings not kept: %s" % problem)


def _settings(game, **start):
    """lapix.settings("My game", music=5): what the player chose the last time, or these values. Changes are kept."""
    return _Settings(game, start)


def _panels_follow():
    camera = Things("Camera")[0]
    place = camera.position
    ahead = [a - b for a, b in zip(camera.target, place)]
    size = math.sqrt(sum(a * a for a in ahead)) or 1
    for panel in _panels:
        panel.follow(place, [a / size for a in ahead])


_full_screen = None


class _GameScreen:
    """lapix.fill_screen(), which add_fullscreen() uses: the exported game can fill the screen by itself."""

    def __init__(self, key):
        self.key, self.held, self.on = key, False, True
        _ask("fullscreen", 1)

    def _tick(self):
        held = bool(self.key and _key_down(self.key))
        if held and not self.held:
            self.on = not self.on
            _ask("fullscreen", int(self.on))
        self.held = held


def _fill_screen(wide, high, key=None):
    """Added by add_fullscreen(). wide, high: as a window. key: what switches."""
    global _full_screen
    _full_screen = _GameScreen(key)


_ticks = 0
_landscapes, _meshes = {}, {}
_moved = {}                     # fixed value: which of position, rotation, scale and target have changed


def _send_moves():
    """All moves of a tick at once, without an event for each: a hundred things take less than a millisecond."""
    orders = []
    while _moved:
        fixed, places = _moved.popitem()
        thing = _things.get(fixed)
        if thing is None or fixed in _destroyed:
            continue
        state = thing._state()
        for place in sorted(places):
            if place < 3:
                orders.append("%d %d %r %r %r" % (fixed, place, *state[place]))
            elif thing.exists:
                _bridge("aim", thing.name, fixed, *state[place])
    if orders:
        _ask("move", " ".join(orders))


_destroyed = set()
_asked = []                                     # Who is still to be asked whether they exist
_things = {}                    # fixed value: Thing, so that your own values stay on it


def _thing(fixed):
    thing = _things.get(fixed)
    if thing is None:
        thing = _things[fixed] = Thing3D(fixed)
    return thing


class Things:
    """Every object of one name. Used as if it were one object, it means the first."""

    def __init__(self, name):
        self.__dict__["_name"] = name

    def _all(self):
        found = _ask("find", self._name[:23]).split()
        if not found and self._name[:23] not in objects:
            raise LapixError(f"there is no object called {self._name!r}. This frame has: {', '.join(objects)}")
        return [_thing(int(fixed)) for fixed in found if int(fixed) not in _destroyed]

    def __iter__(self):
        return iter(self._all())

    def __len__(self):
        return len(self._all())

    def __bool__(self):
        return True

    def __getitem__(self, index):
        return self._all()[index]

    def _first(self):
        everything = self._all()
        if not everything:
            raise LapixError(f"no {self._name!r} exists right now")
        return everything[0]

    def __getattr__(self, attribute):
        if attribute.startswith("__"):
            raise AttributeError(attribute)
        return getattr(self._first(), attribute)

    def __setattr__(self, attribute, value):
        setattr(self._first(), attribute, value)

    def __repr__(self):
        return f"<{len(self)} x {self._name}>"

    def create(self, *place):
        """place: x, y, or x, y, z in a 3D world."""
        before = {thing.id for thing in self}
        _bridge("create", self._name)
        new = next((thing for thing in self if thing.id not in before), None)
        if new is None:
            raise LapixError(f"the engine didn't create {self._name!r}")
        new.move_to(*place)
        return new


class _Objects:
    """lapix.objects["Player"]"""

    def __getitem__(self, name):
        return Things(name)

    def __iter__(self):
        return iter(_ask("names").split("\n")[:-1])

    def __contains__(self, name):
        return name in list(self)


class _Sound:
    def __init__(self, name):
        self.name = name

    def play(self, channel=None, times=1):
        """channel: 1 to 48, for a sound whose volume changes. times: 0 plays it again and again."""
        if channel is None:
            _bridge("play", self.name)
        else:
            _bridge("play on", self.name, int(channel), int(times))
            if channel in _volumes:
                _bridge("volume", "channel", int(channel), _volumes[channel])

    def stop(self):
        _bridge("silence", self.name)


_volumes = {}                                               # Of each channel, as set


class _Sounds:
    def __getitem__(self, name):
        return _Sound(name)

    def set_volume(self, channel, volume):
        """volume: 0 to 100."""
        _volumes[int(channel)] = int(volume)
        _bridge("volume", "channel", int(channel), int(volume))


def _view(angle=72):
    """How many degrees the camera sees from top to bottom: 72 at first, less is like a telescope."""
    if not 5 <= angle <= 150:
        raise ValueError("the view can be 5 to 150 degrees, not %s" % angle)
    before, Panel.VIEW = Panel.VIEW, 2 * math.tan(math.radians(angle / 2))
    Things("Camera")[0]._do("see", float(angle))
    for panel in _panels:                       # They keep their size on the screen
        if panel.__dict__.get("_sized"):
            if isinstance(panel, Text):
                panel.__dict__["_sized"] = False
            else:
                wide, high, deep = panel.scale
                panel.scale = wide * Panel.VIEW / before, high * Panel.VIEW / before, deep


def _see_far(distance):
    """How far the camera sees. World(far=...) is what it starts with."""
    Things("Camera")[0]._do("see far", float(distance))


def _fog(much=1.0):
    """0: no fog. 1: as World(fog=...) says. 2: twice as near. Only in a world with fog_changes=True."""
    _ask("set", Things("Camera")[0].id, "value", 22, float(much))


def _only_exported(what, *args):
    answer = _ask(what, *args)
    if answer == NOTHING:
        raise LapixError(f"the engine has no {what!r} here")
    return answer


def _typed(on=True):
    """What was typed since the last time, with the player's own keyboard: ["H", "i", "enter"]. Letters and signs come as they are;
    the others are ctrl a, ctrl c, ctrl v, ctrl x, backspace, delete, enter, tab, escape, left, right, up, down, home, end, page up, page down, wheel up and wheel down.
    The first time starts to listen, and typed(False) stops."""
    out = []
    for item in _only_exported("typed", int(on)).split("\n")[:-1]:
        out.extend(item[1:] if item[0] == "=" else [item])
    return out


def _lines(lines):
    """Lines in the world, until the next call: [((x, y, z), (x, y, z), (red, green, blue)), ...]. For finding faults."""
    _only_exported("lines", " ".join("%.2f %.2f %.2f %.2f %.2f %.2f %d" % (*a, *b, (r << 16) + (g << 8) + b_) for a, b, (r, g, b_) in lines))


def _screenshot(path):
    """Keeps the next picture as a PNG file."""
    raw = os.path.abspath(path) + ".part"
    _only_exported("screenshot", raw)
    def ready():
        if not os.path.exists(raw):
            return
        import struct
        import zlib
        _owner().every_frame.remove(ready)
        with _python_open(raw, "rb") as file:   # Width, height, then the dots from the bottom up
            wide, high = struct.unpack("<2i", file.read(8))
            dots = file.read()
        os.remove(raw)
        rows = b"".join(b"\0" + dots[y * wide * 3:(y + 1) * wide * 3] for y in range(high - 1, -1, -1))
        piece = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        with _python_open(path, "wb") as file:
            file.write(b"\x89PNG\r\n\x1a\n" + piece(b"IHDR", struct.pack(">2I5B", wide, high, 8, 2, 0, 0, 0)) + piece(b"IDAT", zlib.compress(rows, 6)) + piece(b"IEND", b""))
    _every_frame(ready)


def _quit():
    """Ends the game."""
    _only_exported("quit")


def _letters_of_the_font():
    """The pixel font of add_textbox(), for rules that draw words themselves: letters()["A"] is (width, 14 rows of bits), the highest of 16 bits on the left."""
    if Text._letters is None:
        Text._letters = _Letters("pixel12.letters")
    return Text._letters


def _arguments():
    """What was written after the game's name when it was started: ./play.sh -console gives ["-console"]."""
    try:
        with _python_open("/proc/self/cmdline", "rb") as file:
            return [part.decode("utf-8", "replace") for part in file.read().split(b"\0")[1:-1]]
    except OSError:
        return []


class _Mouse:
    x = property(lambda self: _ask("mouse_x"))
    y = property(lambda self: _ask("mouse_y"))
    left = property(lambda self: _ask("key", 1) == 1)
    right = property(lambda self: _ask("key", 2) == 1)


_KEYS = {"left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "space": 0x20, "enter": 0x0D, "escape": 0x1B,
         "tab": 0x09, "backspace": 0x08, "shift": 0x10, "ctrl": 0x11, "alt": 0x12, "delete": 0x2E, "insert": 0x2D,
         "left of 1": 0xC0,                     # ` or ~ in America, | in Norway, \u00a7, ^ or \u00b2 elsewhere
         "home": 0x24, "end": 0x23, "page up": 0x21, "page down": 0x22,
         **{f"f{n}": 0x6F + n for n in range(1, 13)}}


_fake_keys = None                           # What a tester holds down instead of the real keys


def _key_down(key):
    if _fake_keys is not None:
        return key.lower() in _fake_keys
    code = _KEYS.get(key.lower()) or (ord(key.upper()) if len(key) == 1 and key.isascii() and key.isalnum() else None)
    if code is None:
        raise ValueError(f"unknown key {key!r}: use a letter, a digit or one of {', '.join(_KEYS)}")
    return _ask("key", code) == 1


def _at_start(function):
    """Runs a function once, when all of the frame's objects exist."""
    _owner().starting.append(function)
    return function


def _every_frame(function):
    """Runs a function on every tick of the game, usually 60 times a second."""
    _owner().every_frame.append(function)
    return function


objects = _Objects()
lapix.objects, lapix.sounds, lapix.mouse = objects, _Sounds(), _Mouse()
lapix.key_down, lapix.at_start, lapix.every_frame = _key_down, _at_start, _every_frame
lapix.time = lambda: _ask("time") / 1000
lapix.Thing3D, lapix.Panel = Thing3D, Panel        # For rules that make kinds of their own
lapix.first_person, lapix.player, lapix.panel, lapix._start_panel = _first_person, None, _panel, _start_panel
lapix.text, lapix.menu, lapix.settings, lapix._start_text = _words, _words, _settings, _start_text
lapix.fill_screen = _fill_screen
lapix.typed, lapix.view, lapix.see_far, lapix.fog, lapix.lines = _typed, _view, _see_far, _fog, _lines
lapix.screenshot, lapix.arguments, lapix.quit, lapix.letters = _screenshot, _arguments, _quit, _letters_of_the_font
lapix.frame_size = lambda: (_ask("width"), _ask("height"))
lapix.shared = {}
lapix.LapixError = LapixError
sys.modules["lapix"] = lapix


# -- conversions -----------------------------------------------------------
def _text(value):
    if value is None:
        return ""
    # Lone surrogates cannot be UTF-8
    return str(value).replace("\0", "").encode("utf-8", "replace").decode("utf-8")


def _clean(code):
    return textwrap.dedent(code.replace("\r\n", "\n").replace("\r", "\n"))


# -- called by the engine -------------------------------------------------------
API = {}


def api(fn):
    API[fn.__name__] = fn
    return fn


@api
def new():
    global _next_id
    _next_id += 1
    _objects[_next_id] = Object(_next_id)
    return _next_id


@api
def delete(iid):
    _objects.pop(iid, None)
    if not _objects:                            # The frame ends. The next one may use the same numbers for its objects
        for known in _things, _destroyed, _moved:
            known.clear()


def _parts_of(code):
    """[(text, name of its file)]: rules can come from several files. A line  # lapix: 12 rules.py  ends each part, so that errors tell the right line."""
    found, part = [], []
    for line in _clean(code).split("\n"):
        if line.startswith("# lapix: "):
            first, _, name = line[9:].partition(" ")
            found.append(("\n" * (int(first) - 1) + "\n".join(part) + "\n", name))
            part = []
        else:
            part.append(line)
    return [*found, ("\n".join(part), "<rules>")]


@api
def start(iid, code):
    """Runs the rules once, before the first tick."""
    obj = _objects[iid]
    obj.busy.append("reading the rules")
    try:
        for part, name in _parts_of(code):
            obj.guard(lambda: exec(compile(part, name, "exec"), obj.ns), clear=False)
    finally:
        obj.busy.pop()


@api
def trace_text(iid):
    return _text(_objects[iid].trace).replace("\n", "\r\n")


@api
def tick(iid):
    """One step of the game, usually a 60th of a second."""
    obj = _objects[iid]
    global _ticks
    _ticks += 1
    if not obj.ticks:                           # The world is there from the second one on
        obj.ticks = 1
        return
    starting, obj.starting = obj.starting, []
    for function in starting + obj.every_frame:
        if iid in _objects:
            obj.guard(function, clear=False)
    if _panels:
        _panels_follow()
    if _full_screen:
        _full_screen._tick()
    _send_moves()
    if _tester:
        _test(obj)
    obj.ticks += 1
    if obj.ticks % 300 == 0:                    # Forget destroyed objects now and then: all are asked once, a few in each step
        _asked[:] = {*_things, *_destroyed}     # In one step it would be felt as a hitch in a game with thousands
    for _ in range(min(len(_asked), 1 + len(_things) // 250)):
        fixed = _asked.pop()
        if _access(iid, "exists", fixed) == NOTHING:
            _destroyed.discard(fixed)
            _things.pop(fixed, None)


class _Tester:
    """Lets playtest.py follow a game and ask it things. Only used when the game is started with LAPIX_PLAYTEST=port."""

    def __init__(self, port):
        import json
        import socket
        import time
        self.json, self.clock, self.waiting = json, time.perf_counter, b""
        self.line = socket.create_connection(("127.0.0.1", port), 5)
        self.line.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def tell(self, **message):
        self.line.sendall(self.json.dumps(message, default=repr).encode() + b"\n")

    def answer(self, obj):
        """Does what the tester asked since the last tick."""
        import select
        global _fake_keys
        while select.select([self.line], [], [], 0)[0]:
            data = self.line.recv(65536)
            if not data:
                raise ConnectionError("the tester left")
            self.waiting += data
        *lines, self.waiting = self.waiting.split(b"\n")
        for line in lines:
            asked = self.json.loads(line)
            if "keys" in asked:
                _fake_keys = None if asked["keys"] is None else set(asked["keys"])
                continue
            try:
                try:
                    value = eval(compile(asked["code"], "<playtest>", "eval"), obj.ns)
                except SyntaxError:
                    exec(compile(asked["code"], "<playtest>", "exec"), obj.ns)
                    value = None
                self.tell(id=asked["id"], value=value)
            except Exception as problem:
                self.tell(id=asked["id"], error=f"{type(problem).__name__}: {problem}")

    def report(self, obj):
        state = {"tick": _ticks, "time": self.clock(), "error": obj.trace or None}
        player = lapix.player
        if player:
            state.update(place=player.position, heading=player.heading, on=player.standing_on and player.standing_on.name,
                         falling=player.falling, ground=player.ground_below(), height=player.height,
                         inside=player.inside(), keys=[k for k in player.keys if _key_down(k)])
        self.tell(**state)


_tester = os.environ.get("LAPIX_PLAYTEST") or None


def _test(obj):
    global _tester
    try:
        if isinstance(_tester, str):
            _tester = _Tester(int(_tester))
        _tester.answer(obj)
        _tester.report(obj)
    except (OSError, ValueError):                   # The tester is gone
        _tester = None


# -- for "lapix run --debug" ----------------------------------------------
_clock = __import__("time").perf_counter
_fired = None                                   # {(function, file, line): how often}, while somebody looks


def _notice(function):
    code = getattr(getattr(function, "__func__", function), "__code__", None)
    if code and code.co_filename != _notice.__code__.co_filename:
        what = code.co_name, code.co_filename, code.co_firstlineno
        about = _fired.setdefault(what, [0, 0.0])           # How often, and the milliseconds it took
        about[0] += 1
        return about, _clock()
    return None


@api
def debug_report(iid, objects, logging):
    import json
    global _fired
    made, fired = {"places": {}}, _fired
    _fired = {} if logging else None
    made["fired"] = [[*what, *about] for what, about in (fired or {}).items()]
    _current.append(_objects[iid])
    try:
        for fixed in map(int, objects.split()):
            try:
                made["places"][fixed] = [round(n, 3) for n in _thing(fixed).position]
            except Exception:                   # It has no place, like a material
                pass
    finally:
        _current.pop()
    return json.dumps(made)


@api
def debug_ask(iid, code):
    """The value of a piece of Python as text."""
    import json
    obj = _objects[iid]
    _current.append(obj)
    try:
        try:
            value = repr(eval(compile(code, "<debugger>", "eval"), obj.ns))
        except SyntaxError:
            exec(compile(code, "<debugger>", "exec"), obj.ns)
            value = ""
        return json.dumps({"value": value[:20000]})
    except BaseException as problem:
        return json.dumps({"problem": f"{type(problem).__name__}: {problem}"})
    finally:
        _current.pop()


def _dispatch(name, *args):
    return API[name](*args)


sys.stdout = sys.stderr = _Stream()
if not getattr(sys, "argv", None):
    sys.argv = [""]


_open = open


def open(path, mode="r", **how):
    """Files of the game. In a browser they aren't in Python's own disk."""
    if isinstance(path, str) and "w" not in mode and "a" not in mode:
        path = path.replace("\\", "/")
        if "_web_read" in globals():
            import io
            path = "/" + path.removeprefix("/disk").lstrip("/")
            data = io.BytesIO(_web_read(path).to_bytes())
            return data if "b" in mode else io.TextIOWrapper(data, encoding=how.get("encoding") or "utf-8")
    return _open(path, mode, **how)

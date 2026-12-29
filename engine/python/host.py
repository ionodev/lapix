

# -- Lapix: added after rules.py ---------------------------------------
_found = {}                                           # {name: its things}, until one is created or destroyed


def _bridge(action, name, *args):
    """Has the engine do something with an object or a sound."""
    if _moved and action not in ("place", "turn", "resize", "aim"):
        _send_moves()
    if action == "create":
        _found.clear()
    result = _access(_owner().iid, "do", action, name, *args)
    if result == NOTHING:
        raise LapixError(f"the engine can't {action} {name!r}")
    return result


def _ask(*args, _ask=_ask):
    if args[0] == "destroy":
        _found.clear()
    return _ask(*args)


def _all(self, _all=Things._all):
    """Only the rules create and destroy things, so what was found stays true until then."""
    name = self._name
    found = _found.get(name)
    if found is None:
        found = _found[name] = _all(self)
    return found


Things._all = _all


def _more(cls):
    """What a class of rules.py can also do in Lapix. The code editor reads it here, too."""
    base = cls.__bases__[0]
    for name, value in vars(cls).items():
        if not name.startswith("__"):
            setattr(base, name, value)
    return base


@_more
class _Sound(_Sound):
    def play(self, channel=None, times=1, volume=None, pan=0, speed=1.0, start=0.0, at=None, reach=200):
        """channel: 1 or more, for a sound that changes later. times: 0 plays it again and again. volume: 0 to 100.

        pan: -100 for the left side, 100 for the right one. speed: 2 is twice as fast and an octave higher. start: seconds after its beginning.
        at: a place (x, y, z) or an object that it comes from, and follows. It gets quieter with distance, until nobody hears it at reach."""
        channel = int(channel or 0)
        values = [channel, int(times), float(_volumes.get(channel, 100) if volume is None else volume), float(pan), float(speed), float(start)]
        if at is not None:
            thing = at._first() if isinstance(at, Things) else at if isinstance(at, Thing) else None
            values += [*map(float, thing.position if thing else at), thing.id if thing else 0, float(reach)]
        _bridge("play", self.name, *values)


@_more
class _Sounds(_Sounds):
    def set_pan(self, channel, pan):
        """-100 for the left side, 0 for the middle, 100 for the right side."""
        _bridge("pan", "channel", int(channel), float(pan))

    def set_speed(self, channel, speed):
        """2 is twice as fast and an octave higher, 0.5 half as fast and an octave lower."""
        _bridge("pitch", "channel", int(channel), float(speed))

    def pause(self, channel=None):
        """One channel, or everything that plays now."""
        _bridge("pause sound", "channel", int(channel or 0), 1)

    def resume(self, channel=None):
        _bridge("pause sound", "channel", int(channel or 0), 0)

    def stop(self, channel=None):
        """One channel, or everything."""
        _bridge("silence channel", "channel", int(channel or 0))

    def position(self, channel):
        """How many seconds of its sound were played, or None if the channel is silent."""
        seconds = _bridge("sound at", "channel", int(channel))
        return None if seconds < 0 else seconds

    def go_to(self, channel, seconds):
        """Plays on from there."""
        _bridge("seek", "channel", int(channel), float(seconds))

    def is_playing(self, channel):
        return self.position(channel) is not None


def _light(n, doc):
    def get(self):
        numbers = [float(v) for v in self._do("get the light of").split("|")]
        return tuple(numbers[:3]) if n == 0 else numbers[n]

    def put(self, value):
        numbers = [float(v) for v in self._do("get the light of").split("|")]
        numbers[n:n + 3 if n == 0 else n + 1] = map(float, value) if n == 0 else [float(value)]
        self._do("set the light of", *numbers)
    return property(get, put, doc=doc)


@_more
class Thing3D(Thing3D):
    colour, reach, cone = (_light(0, "The light of a lamp: (red, green, blue), 0 to 255"), _light(3, "How far a lamp shines"),
                           _light(4, "How wide the light of a lamp opens, in degrees. 0 shines all around"))

    def burst(self, count):
        """So many particles at once, such as an explosion. emit() makes them all the time."""
        self._do("make a burst of", int(count))


@_more
class Player(Player):
    def _tick(self):
        """Every tick is the same time, whenever the computer gets around to it. A clock would make walking uneven."""
        self._pace = 1 / 60
        self._look_again()
        self._look()
        self._walk(self._pace)
        self._show()


def _wet_ground(wet):
    """How wet the ground is that World.add_wet_ground() made, from 0 to 1."""
    _access(_owner().iid, "wet", float(wet))


def _draw_reach(much):
    """How much further than usual models with within= are drawn. 1 is usual."""
    _access(_owner().iid, "reach", float(much))


class _Material:
    """The values of a material's own shader, by the names that add_material(..., values=...) gave them: a number, or as many as it had there."""
    __slots__ = "_name", "_kept"

    def __init__(self, name):
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_kept", {})

    def _ask(self, value, *numbers):
        told = _access(_owner().iid, "shader", self._name, value, *numbers)
        if told == NOTHING:
            raise LapixError("the material %r has no value %r%s in a shader of its own" % (self._name, value, " with %d numbers" % len(numbers) if numbers else ""))
        numbers = tuple(map(float, told.split("|")))
        self._kept[value] = numbers[0] if len(numbers) == 1 else numbers
        return self._kept[value]

    def __getattr__(self, value):
        if value.startswith("__"):
            raise AttributeError(value)
        return self._kept[value] if value in self._kept else self._ask(value)

    def __setattr__(self, value, new):
        new = tuple(map(float, new)) if isinstance(new, (tuple, list)) else float(new)
        if self._kept.get(value) != new:                  # The engine is only told what is new
            self._ask(value, *(new if isinstance(new, tuple) else (new,)))


class _Materials(dict):
    """lapix.materials["Water"].speed = 2: changes a value of the shader that the game gave a material."""

    def __missing__(self, name):
        found = self[name] = _Material(name)
        return found


lapix.materials = _Materials()
def _crt(much=1.0):
    """The picture looks like an old television's: bulging glass, lines, glow. From 0, which is off and costs nothing, to 1. For a setting of the
    player's: not everybody likes it. Screenshots stay without it."""
    _access(_owner().iid, "crt", float(much))


lapix.wet_ground, lapix.draw_reach, lapix.crt = _wet_ground, _draw_reach, _crt


# -- Attaching, rays and the mouse. See engine/src/attach.rs and rays.rs
def _one(thing):
    """One object: of several with a name, the first."""
    return thing._first() if isinstance(thing, Things) else thing


def _without(ignore):
    if ignore is None:
        return ""
    return " ".join(str(thing.id) for one in (ignore if isinstance(ignore, (list, tuple, set)) else [ignore]) for thing in (one if isinstance(one, Things) else [one]))


@_more
class Thing3D(Thing3D):
    def attach_to(self, other, bone=None, at=(0, 0, 0), turned=(0, 0, 0)):
        """From now on it goes where the other object goes, turned like it, until detach(). The engine does that for each picture.

        bone: the name of a bone of an animated model, such as a hand. at: its place beside the other one, or beside the bone, in the directions
        of the model as it was made. other can also be lapix.objects["Camera"]: then at is (to the right, up, ahead)."""
        _send_moves()
        told = self._do("attach", _one(other).id, str(bone or ""), *map(float, at), *map(float, turned))
        if told != 1:
            raise LapixError(f"{self.name} can't be attached: {told}")
        self.__dict__["_colliding"] = self.__dict__["_glides"] = True                 # Its place is asked for in every tick
        self.refresh()

    def detach(self):
        """It stays where it is now."""
        self._do("detach", 0)
        self.__dict__.pop("_colliding", None)
        self.refresh()

    @property
    def attached_to(self):
        """What it is attached to, or None."""
        fixed = self._do("attached to")
        return _thing(int(fixed)) if fixed else None


class Hit:
    """What a ray met. thing: the object, or None for the solid scenery of the level. place: (x, y, z). facing: the direction away from the
    surface, one long. far: how far it was."""
    __slots__ = ("thing", "place", "facing", "far", "name")

    def __init__(self, told):
        fixed, scenery, *numbers = told.split("|")
        numbers = [float(n) for n in numbers]
        met = _thing(int(fixed))
        self.name = met.name                                # Also of scenery
        self.thing = None if scenery == "1" else met
        self.place, self.facing, self.far = tuple(numbers[:3]), tuple(numbers[3:6]), numbers[6]

    def __repr__(self):
        return f"<hit {self.name}, {self.far:.1f} away>"


def _ray(start, direction, far=1000, ignore=None):
    """What is in a straight line from a place, as a Hit, or None: hit.thing (None for scenery), hit.place, hit.facing and hit.far.

    ignore: an object, or several, that it goes through, such as the one that shoots."""
    _send_moves()
    told = _access(_owner().iid, "ray", *map(float, start), *map(float, direction), float(far), _without(ignore))
    return Hit(told) if told else None


def _under_mouse(far=100000, ignore=None):
    """What the mouse points at, as from ray(), or None. While the mouse turns the view, that is the middle of the picture."""
    _send_moves()
    told = _access(_owner().iid, "under", float(far), _without(ignore))
    return Hit(told) if told else None


lapix.ray, lapix.under_mouse = _ray, _under_mouse


# -- Bodies that World.add_body() made. See engine/src/bodies.rs
@_more
class Thing3D(Thing3D):
    def _body(self, what, *numbers):
        _send_moves()
        try:
            return self._do("body " + what, *map(float, numbers))
        except LapixError:
            raise LapixError(f"{self.name} can't do that: " + ("only bodies that fall can, and while nothing holds them" if what in ("speed", "spin", "push") else "it is no body, see World.add_body()")) from None

    @property
    def velocity(self):
        """How fast a body goes: (x, y, z) units per second. Setting it throws one that falls."""
        return tuple(map(float, self._body("speed of").split("|")))

    @velocity.setter
    def velocity(self, value):
        self._body("speed", *value)

    @property
    def spin(self):
        """How fast a body turns around x, y and z, in degrees per second."""
        return tuple(map(float, self._body("spin of").split("|")))

    @spin.setter
    def spin(self, value):
        self._body("spin", *value)

    def push(self, x, y, z, at=None):
        """A knock for a body that falls. One that weighs 1 gets faster by (x, y, z) units per second, one that weighs 10 by a tenth of that.

        at: the place that is hit. Beside its middle, that also turns it."""
        self._body("push", x, y, z, *(at or ()))

    @property
    def touching(self):
        """Everything that a body touches now, or that is in a "touch" zone: a list of objects."""
        return [_thing(int(fixed)) for fixed in self._body("touching").split()]


def _gravity(x=0, y=-80, z=0):
    """How much faster bodies fall each second, and where to. (0, 0, 0) lets them float."""
    if _access(_owner().iid, "gravity", float(x), float(y), float(z)) == NOTHING:
        raise LapixError("this game has no bodies, see World.add_body()")


lapix.gravity = _gravity


class Joint:
    """What holds two bodies together, from join()."""
    __slots__ = ("_number",)

    def __init__(self, number):
        self._number = number

    @property
    def exists(self):
        """Whether it still holds. It ends with release(), or when one of its bodies is destroyed or gets another size."""
        return _access(_owner().iid, "joined", self._number, 0) == 1

    def release(self):
        """Lets the bodies go."""
        _access(_owner().iid, "joined", self._number, 1)


def _join(thing, other=None, kind="fixed", at=None, to=None, axis=(0, 1, 0), limits=None, length=None, stiffness=200, damping=None):
    """Holds a body to another one, or to the world with None: kind is "fixed", "hinge", "ball", "rope" or "spring". Gives a Joint: joint.release() lets go.

    at: the place where it is held, usually the body's own. to: the place on the other one, for a rope or a spring. axis: what a hinge turns around. limits:
    (lowest, highest) in degrees, from how it stands now. length: of a rope or spring, usually as far as it is now. stiffness: of a spring. damping:
    how much a spring or hinge brakes."""
    _send_moves()
    thing, other = _one(thing), None if other is None else _one(other)
    at = tuple(thing.position) if at is None else at
    to = (tuple(other.position) if other and kind in ("rope", "spring") else at) if to is None else to
    low, high = (1, 0) if limits is None else limits
    length = math.dist(at, to) if length is None else length
    told = _access(_owner().iid, "join", str(kind), thing.id, other.id if other else 0, *map(float, (*at, *to, *axis, low, high, length, stiffness, 5 if damping is None else damping)))
    if not isinstance(told, int):
        raise LapixError(f"{thing.name}: {told}" if told != NOTHING else "this game has no bodies, see World.add_body()")
    return Joint(told)


def _numbered(name):
    """The thing that "Plank#2" stands for, or None for None."""
    name, _, which = (name or "").partition("#")
    return Things(name)[int(which or 1) - 1] if name else None


def _start_joint(thing, other, how):
    _join(_numbered(thing), _numbered(other), **how)


def _when_touching(one, other, ended=False):
    """@lapix.when_touching("Ball", "Goal") above a function: it runs once each time when they begin to touch, with the two as its arguments.
    ended=True: when they stop. The first one is a body, or a "touch" zone."""
    def keep(function):
        seen = {}

        def look():
            now = {(a.id, b.id): (a, b) for a in Things(one) for b in a.touching if b.name == other}
            news = [pair for key, pair in (seen if ended else now).items() if key not in (now if ended else seen)]
            seen.clear()
            seen.update(now)
            for pair in news:
                if all(thing.exists for thing in pair):
                    function(*pair)
        look.__name__ = function.__name__
        _owner().every_frame.append(look)
        return function
    return keep


lapix.join, lapix.when_touching, lapix._start_joint = _join, _when_touching, _start_joint


@_more
class Player(Player):
    tumbling = ()                                           # Names of bodies that fall: their places change without the rules

    def _look_again(self, _before=Player._look_again):
        for name in self.tumbling:
            if name in self.solid:
                for thing in Things(name):
                    if not thing.__dict__.get("_glides"):
                        thing.__dict__["_glides"] = thing.__dict__["_colliding"] = True
                        thing.refresh()
        _before(self)


def _sending(function):
    """What the rules moved is sent before the next tick begins. Otherwise the engine's own places would count, for things that it moves too."""
    def call(iid, *args):
        result = function(iid, *args)
        if _moved and iid in _objects:
            _current.append(_objects[iid])
            try:
                _send_moves()
            finally:
                _current.pop()
        return result
    return call


for _name in "start", "debug_ask":
    API[_name] = _sending(API[_name])


@_more
class Menu(Menu):
    """The mouse, too: pointing at a row chooses it, and a click confirms it or sets its bar."""
    _pointed, _clicked = None, True

    def _under_mouse(self):
        """(row, how many of the menu's pixels from its left side), or None."""
        wide, high = lapix.frame_size()
        x = (lapix.mouse.x - wide / 2) / high * 240 - self.x_on_view * 240 + self.size[0] / 2
        y = lapix.mouse.y / high * 240 - 120 + self.y_on_view * 240 + self.size[1] / 2
        row = int((y - self.inside[1]) // self.LINE) - 1                                     # The title is the first line
        return (row, x) if 0 <= x < self.size[0] and 0 <= row < len(self.rows) else None

    def _tick(self, _before=Menu._tick):
        if not self.is_open:
            self._clicked = True                # The click that opened it doesn't count
            return _before(self)
        at, left, found = (lapix.mouse.x, lapix.mouse.y), lapix.mouse.left, self._under_mouse()
        if found and at != self._pointed and self._pointed and found[0] != self.chosen:
            self.chosen = found[0]
            self._sound(0)
            self._show()
        click, self._pointed, self._clicked = left and not self._clicked, at, left
        if click and found:
            self.chosen, x = found
            what = self.rows[self.chosen][1:]
            self._sound(1)
            if len(what) == 3 and isinstance(what[2], range):
                part = int((x - self.inside[0] - self.tab) // lapix.letters()["\ue000"][0]) + 1
                if part >= 0:
                    self._adjust(max(0, min(len(what[2]) - 1, part)) - (list(what[2]).index(what[0][what[1]]) if what[0][what[1]] in what[2] else 0))
            elif not self._adjust(1):
                what[0]()
            if self.is_open:
                self._show()
            return
        _before(self)


@_more
class Text(Text):
    said = ""                                   # What was last asked for, before lapix.translate

    def _page(self, text, arrow, _before=Text._page):
        """lapix.translate = a function: gets every text just before it is drawn and returns what is drawn. For games in several languages."""
        self.said = text
        _before(self, lapix.translate(str(text)) if text and lapix.translate else text, arrow)


lapix.translate = None

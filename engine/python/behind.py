# -- The player seen from behind, and fades. After controls.py ------------------------------------------
@_more
class Player(Player):
    """With .figure the camera stays behind it. Everything else is as in first person: .position is still where the eyes are."""
    figure = None                               # The thing that is seen
    distance, aside, above = 45, 0, 4           # The camera: how far behind, to the right, and above the eyes
    moves, frames_a_second = {}, 25             # {"stand": (first, last), "walk": ..., "run": ..., "jump": ...} of an animated figure
    facing = 0.0                                # Which way the figure looks, in degrees
    _doing = _last_feet = None
    _far = 0.0

    def _show(self, _before=Player._show):
        if self.figure is None:
            return _before(self)
        x, y, z = self.position
        lag = self._lag if abs(self._lag) > 0.01 else 0
        ahead, turn = self.ahead, math.radians(self._turn)
        eye = x + math.cos(turn) * self.aside, y + lag + self.above, z - math.sin(turn) * self.aside
        # No wall comes between the player and the camera. It goes near at once, and back slowly
        hit = lapix.ray(eye, [-part for part in ahead], self.distance + 2, ignore=self.figure)
        free = max(3.0, min(self.distance, hit.far - 2)) if hit else self.distance
        self._far = free if free < self._far or not self._last_feet else min(free, self._far + (free - self._far) * 0.08 + 0.05)
        place = [a - b * self._far for a, b in zip(eye, ahead)]
        self.camera.position = place
        self.camera.look_at(*(a + b * 1000 for a, b in zip(place, ahead)))
        _access(_owner().iid, "stands", x, y, z)
        feet = x, y + lag - self.height, z
        last = self._last_feet or feet
        dx, dz = feet[0] - last[0], feet[2] - last[2]
        self._last_feet = feet
        far = math.hypot(dx, dz) / max(self._pace, 0.001)
        if 1 < far < 1000:
            off = (math.degrees(math.atan2(dx, dz)) - self.facing + 180) % 360 - 180
            self.facing += off * min(1, 12 * self._pace)
        self.figure.position, self.figure.yaw = feet, self.facing
        doing = "jump" if not self.on_ground and "jump" in self.moves else "stand" if far < 1 else "run" if self.run and far > (self.speed + self.run) / 2 and "run" in self.moves else "walk"
        if doing != self._doing:
            self._doing = doing
            if doing in self.moves:
                self.figure.play_frames(*self.moves[doing], self.frames_a_second)

    def looks_at(self, thing, far=20, angle=25, _before=Player.looks_at):
        """Whether something is close and in the middle of the view. From behind: close, and in front of the figure."""
        if self.figure is None:
            return _before(self, thing, far, angle)
        there = thing if isinstance(thing, (tuple, list)) else thing.position
        x, y, z = (a - b for a, b in zip(there, self.position))
        if math.sqrt(x * x + y * y + z * z) > far:
            return False
        off = (math.degrees(math.atan2(x, z)) - self.facing + 180) % 360 - 180
        return math.hypot(x, z) < 6 or abs(off) < 2 * angle


def _third_person(figure, solid, distance=45, aside=0, above=4, moves=None, frames_a_second=25, **how):
    """As first_person(), with the camera behind a figure."""
    player = _first_person(solid, **how)
    player.figure, player.distance, player.aside, player.above = Things(figure)[0], distance, aside, above
    player.moves, player.frames_a_second, player.facing = dict(moves or {}), frames_a_second, player._turn
    player._far = distance
    return player


_fades = None                                   # From, to, how many ticks, ticks passed, the colour, and what happens then


def _fade(much=1.0, seconds=0.5, colour=(0, 0, 0), then=None):
    """Lets the picture disappear behind a colour, 1 is all of it, and 0 brings it back. then: a function that runs when it is done."""
    global _fades
    now = _faded()
    _fades = now, float(much), max(1, round(seconds * 60)), 0, tuple(colour), then


def _faded():
    if _fades is None:
        return 0.0
    before, to, long, passed, _, _ = _fades
    return before + (to - before) * min(1.0, passed / long)


def _tick_with_fades(iid, _tick=API["tick"]):
    global _fades
    if _fades and iid in _objects and _fades[3] < _fades[2]:
        *rest, passed, colour, then = _fades
        _fades = (*rest, passed + 1, colour, then)
        _access(iid, "fade", *(float(part) for part in colour), _faded())
        if passed + 1 == _fades[2] and then:
            _objects[iid].guard(then, clear=False)
    return _tick(iid)


API["tick"] = _tick_with_fades


def _go_to(level, at=None, looking=None, fade=0, _before=_go_to):
    """To another level, before the next tick. Everything there is as it was left, and what the player carries with attach_to() comes along.

    at: where the player's eyes are then. Without it the player is where they were the last time, or at the level's start. looking: (turn, tilt).
    fade: so many seconds the picture gets dark before, and light again after."""
    if not fade:
        return _before(level, at, looking)
    if level not in _firsts:
        raise LapixError(f"there is no level {level!r}. There are: {', '.join(_firsts)}")

    def there():
        _before(level, at, looking)
        _fade(0, fade, _fades[4])
    if _fades is None or _fades[1] != 1:        # Asking again and again begins it only once
        _fade(1, fade, then=there)


def _arrive(_before=_arrive):
    _before()
    if not (lapix.player and lapix.player.figure):
        _access(_owner().iid, "stands")


lapix.go_to, lapix.fade, lapix.third_person = _go_to, _fade, _third_person

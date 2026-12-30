# -- What games made of events need besides: players, counters, arrays, the clock of a frame, sounds on channels. The last part of the library ------
_frame_began, _idle_since, _pointer_was = 0.0, 0.0, None
_fire_next, _fired_now, _clicked_at, _twice = set(), set(), {}, set()
_activated, _group_states = {}, {}


# -- The clock
def _frame_time():
    """Seconds since this level began, or the player came to it."""
    return lapix.time() - _frame_began


def _set_frame_time(seconds):
    """Sets the clock of frame_time()."""
    global _frame_began
    _frame_began = lapix.time() - float(seconds)


def _arrive(_before=_arrive):
    global _frame_began
    for function in (*_leavers.get(lapix.level, ()), *_leavers.get(None, ())):
        _owner().guard(function, clear=False)
    _before()
    _frame_began = lapix.time()
    _group_states.clear()


_leavers, _enders = {}, []


def _on_leave(level=None):
    """@lapix.on_leave("Cellar") above a function: it runs just before the player goes to another level. Without a name: from any."""
    def keep(function):
        _leavers.setdefault(level, []).append(function)
        return function
    return keep


def _on_end(function):
    """@lapix.on_end above a function: it runs when the rules end the game."""
    _enders.append(function)
    return function


def _quit(_before=_quit):
    """Ends the game."""
    for function in _enders:
        _owner().guard(function, clear=False)
    _before()


def _idle():
    """For how many seconds the player has touched nothing."""
    return lapix.time() - _idle_since


def _fire(name, delay=0, times=1, between=0):
    """Lets lapix.fired(name) be true for one tick, after delay seconds, and so many times."""
    for number in range(int(times)):
        _after(max(1 / 60, float(delay) + number * float(between)), _fire_next.add, str(name))


def _was_fired(name):
    """Only in the tick for which fire() asked."""
    return str(name) in _fired_now


# -- Keys and the mouse
def _any_key_pressed():
    """Only in the moment when any key goes down."""
    if _fake_keys is not None:
        return bool(_fake_keys) and not _any_key_pressed.__dict__.get("held")
    return any(int(key) > 7 for key in _keys_now - _keys_before)


def _double_clicked(button="left"):
    """Only in the moment when a button of the mouse goes down for the second time quickly."""
    return button in _twice


def _pointer_at():
    """(x, y): where the mouse is, in pixels of a picture 240 high, as for add_textbox()."""
    high = lapix.frame_size()[1]
    return lapix.mouse.x / high * 240, lapix.mouse.y / high * 240


def _pointer_in(x, y, width, height):
    """Whether the mouse is in this part of the picture, which is 240 high."""
    a, b = _pointer_at()
    return x <= a < x + width and y <= b < y + height


_wheel_seen, _wheel_now = False, 0


def _wheel():
    """How far the wheel of the mouse was turned in this tick: 1 is one step up, -1 one down."""
    global _wheel_seen, _wheel_now
    if not _wheel_seen:
        _wheel_seen, _wheel_now = True, 0
        if not isinstance(_focus, (Field, List)):
            _wheel_now = sum({"wheel up": 1, "wheel down": -1}.get(one, 0) for one in _typed())
    return _wheel_now


def _show_pointer(on=True):
    """Shows or hides the pointer of the mouse."""
    global _pointer_on
    _pointer_on = bool(on)
    _ask("show pointer", int(on))


_pointer_on = True


def _tell_pointer_shown():
    """Whether the pointer of the mouse can be seen."""
    return _pointer_on and not (lapix.player and not lapix.player.frozen)


lapix.pointer_shown = _tell_pointer_shown


# -- Players: scores and lives
class _One:
    """lapix.players[1]: .score, .lives and .name. .ignored: the keys of movements do nothing."""

    def __init__(self):
        self.score, self.lives, self.name, self.ignored = 0, 3, "", False


class _Players(dict):
    def __missing__(self, number):
        self[number] = made = _One()
        return made


lapix.players = _Players()


# -- Pausing
_paused = None                                  # (the functions that wait, what goes on with: a key, "" for any)


def _pause_game(key=""):
    """Everything stands still until this key is pressed, or any."""
    global _paused
    if _paused is None:
        obj = _owner()
        _paused = list(obj.every_frame), key
        _ask("hold", 1)
        _shared_channel(0, "pause sound", 1)
        obj.every_frame[:] = [_wait_for_key]


def _wait_for_key():
    if _key_pressed(_paused[1]) if _paused[1] else bool(_keys_now - _keys_before) or _any_key_pressed():
        _go_on()


def _go_on():
    """Ends pause_game()."""
    global _paused, _pause_ended
    if _paused:
        _owner().every_frame[:], _paused, _pause_ended = _paused[0], None, _ticks
        _ask("hold", 0)
        _shared_channel(0, "pause sound", 0)


_pause_ended = -9


def _tell_pause_ended():
    """Only in the moment when pause_game() is over."""
    return _pause_ended in (_ticks, _ticks - 1) and _begins("lapix pause %d" % _pause_ended)


lapix.pause_ended = _tell_pause_ended


def _restart_game():
    """The whole game from its beginning, as if it was started again."""
    if "_web_write" in globals():
        import js
        js.location.reload()
        return
    import subprocess
    if sys.platform.startswith("linux"):
        with _python_open("/proc/self/cmdline", "rb") as file:
            words = [part.decode() for part in file.read().split(b"\0")[:-1]]
        os.execv("/proc/self/exe", words)
    subprocess.Popen([sys.executable, *_arguments()])
    lapix.quit()


# -- A frame as it is now, to come back to
def _state_of(thing):
    own = {name: value for name, value in vars(thing).items() if not name.startswith("_") and name != "id" and isinstance(value, (int, float, str, bool))}
    if thing.transparency:
        own["transparency"] = thing.transparency
    return [list(thing.position), list(thing.rotation), list(thing.scale), bool(thing.visible), own]


def _save_frame(name, values=None):
    """Keeps where everything in this level is, under a name, together with values: {"score": 3}."""
    things = {}
    for one in lapix.objects:
        if one != "Camera" and one not in things:
            all_ = [thing for thing in Things(one) if not isinstance(thing, Panel)]
            things[one] = [_state_of(thing) for thing in all_]
    player = lapix.player
    _save("frame " + str(name), {"level": lapix.level, "time": _frame_time(), "things": things, "values": values or {}, "player": [list(player.position), list(player.heading)] if player else None,
                                 "players": {str(n): [one.score, one.lives, one.name] for n, one in lapix.players.items()}})


def _load_frame(name):
    """Brings back what save_frame() kept. Gives its values, or None if there is none."""
    kept = _load("frame " + str(name))
    if not kept:
        return None

    def bring():
        global _frame_loaded
        for one, states in kept["things"].items():
            here = [thing for thing in Things(one) if not isinstance(thing, Panel)]
            for thing in here[len(states):]:
                thing.destroy()
            here = here[:len(states)] + [Things(one).create(*state[0]) for state in states[len(here):]]
            for thing, (at, turned, scale, shown, own) in zip(here, states):
                thing.position, thing.rotation, thing.scale, thing.visible = at, turned, scale, shown
                for key, value in own.items():
                    setattr(thing, key, value)
        if kept["player"] and lapix.player:
            lapix.player.position, lapix.player.heading = kept["player"]
        for number, (score, lives, called) in kept["players"].items():
            one = lapix.players[int(number)]
            one.score, one.lives, one.name = score, lives, called
        _set_frame_time(kept["time"])
        _frame_loaded = _ticks
    if kept["level"] != lapix.level:
        lapix.go_to(kept["level"])
        _after(2 / 60, bring)
    else:
        bring()
    return kept["values"]


_frame_loaded = -9


def _tell_frame_loaded():
    """Only in the moment when load_frame() has brought everything back."""
    return _frame_loaded in (_ticks, _ticks - 1) and _begins("lapix loaded %d" % _frame_loaded)


lapix.frame_loaded = _tell_frame_loaded


# -- Recording what the player does, and playing it again
_demo, _demo_at = None, None
_REPLAYED = "senses", "look", "mouse_x", "mouse_y", "typed"


def _record_demo(name):
    """Writes down every key and movement of the mouse until stop_demo(), under a name."""
    _begin_demo({"ticks": []}, True, str(name))


def _play_demo(name):
    """Plays what record_demo() wrote down, instead of the player's own keys and mouse. False if there is none."""
    kept = _load("demo " + str(name))
    if kept:
        _begin_demo(kept, False, str(name))
    return bool(kept)


def _begin_demo(kept, records, name):
    global _demo, _demo_at, _access
    import random
    _stop_demo()
    random.seed(1)
    _demo, _demo_at, plain, last = (kept, records, name, _access), -1, _access, {}
    held = set(_keys_now)                       # What began it isn't part of it

    def through(iid, what, *more):
        if what not in _REPLAYED or _demo is None:
            return plain(iid, what, *more)
        if records:
            told = plain(iid, what, *more)
            if what == "senses" and held:
                keys, line, pad = told.partition("/")
                held.intersection_update(keys.split())
                kept["ticks"][-1].setdefault(what, " ".join(key for key in keys.split() if key not in held) + line + pad) if kept["ticks"] else None
                return told
            kept["ticks"][-1].setdefault(what, told) if kept["ticks"] else None
            return told
        now = kept["ticks"][_demo_at] if 0 <= _demo_at < len(kept["ticks"]) else {}
        last.update({key: value for key, value in now.items() if key in ("mouse_x", "mouse_y")})
        return now.get(what, last.get(what, "" if what in ("typed", "senses") else "0 0 1" if what == "look" else 0))
    _access = through


def _stop_demo():
    """Ends recording or playing."""
    global _demo, _access
    if _demo:
        kept, records, name, plain = _demo
        _demo, _access = None, plain
        if records:
            kept["ticks"] = kept["ticks"][:-1]      # Without the key that stopped it
            _save("demo " + name, kept)


def _tell_demo_plays():
    """Whether play_demo() plays now."""
    return bool(_demo) and not _demo[1]


lapix.demo_plays = _tell_demo_plays


# -- Sounds on 32 channels. A sound that events play has one, so that it can be changed while it plays
_on_channel, _locked, _main_volume, _main_pan, _channel_volume = {}, set(), 100.0, 0.0, {}


def _channel_plays(channel):
    return _access(_owner().iid, "do", "sound at", "", int(channel)) >= 0


def _play_sample(name, channel=None, times=1):
    """Plays a sound on a channel from 1 to 32, or on one that is free and not locked. times: 0 is again and again. Gives the channel."""
    if channel is None:
        channel = next((n for n in range(1, 33) if n not in _locked and not _channel_plays(n)), next((n for n in range(1, 33) if n not in _locked), 32))
    channel = int(channel)
    lapix.sounds[name].play(channel, int(times), _channel_volume.get(channel, 100.0) * _main_volume / 100, _main_pan)
    _on_channel[channel] = name
    return channel


def _shared_channel(channel, what, *numbers):
    _access(_owner().iid, "do", what, "", int(channel), *map(float, numbers))


def _channels_of(sound):
    """The channels where a sound plays now. A number: this channel, 0: all."""
    if isinstance(sound, (int, float)):
        return [int(sound)]
    return [channel for channel, name in _on_channel.items() if name == sound and _channel_plays(channel)]


def _change_sound(sound, what, number=0):
    """Changes a sound while it plays, by its name or its channel, 0 for all: "volume" 0 to 100, "pan" -100 to 100, "position" in seconds, "frequency" 1 is as recorded, "pause", "resume", "stop"."""
    global _main_volume, _main_pan
    number = float(number)
    if sound == 0 and what == "volume":
        _main_volume = max(0.0, min(100.0, number))
        for channel in _on_channel:
            _shared_channel(channel, "volume", _channel_volume.get(channel, 100.0) * _main_volume / 100)
        return
    if sound == 0 and what == "pan":
        _main_pan = number
    for channel in _channels_of(sound):
        if what == "volume":
            _channel_volume[channel] = number
            number = number * _main_volume / 100
        order = {"volume": "volume", "pan": "pan", "position": "seek", "frequency": "pitch", "pause": "pause sound", "resume": "pause sound", "stop": "silence channel"}[what]
        _shared_channel(channel, order, *([1] if what == "pause" else [0] if what == "resume" else [] if what == "stop" else [number]))
        if what in ("pause", "resume"):
            _sound_paused[channel] = what == "pause"


_sound_paused = {}


def _lock_channel(channel, on=True):
    """A locked channel is left out when play_sample() looks for a free one."""
    _locked.add(int(channel)) if on else _locked.discard(int(channel))


def _is_playing(sound=None):
    """Whether this sound plays, by its name or channel. Without one: any."""
    return any(_channel_plays(n) for n in (_on_channel if sound is None else _channels_of(sound)))


def _sound_is_paused(sound):
    """Whether this sound waits, by its name or channel."""
    return any(_sound_paused.get(channel) for channel in _channels_of(sound))


def _sound_position(sound):
    """Where a sound is, in seconds, or 0."""
    return max([0.0, *(_access(_owner().iid, "do", "sound at", "", n) for n in _channels_of(sound))])


# -- Objects
@_more
class Thing3D(Thing3D):
    def animate(self, name, speed=None, times=0):
        """Plays an animation by the name it has in the properties of the object. times: 1 stops at its last frame, 0 goes on."""
        about = _animations.get(self.name, {}).get(name)
        if not about:
            raise LapixError("%s has no animation %r. There are: %s" % (self.name, name, ", ".join(_animations.get(self.name, {})) or "none"))
        self.__dict__["_animation"] = name
        self._do("play frames of", float(about[0]), float(about[1]), float(speed if speed is not None else about[2] if len(about) > 2 else 25), int(times or (len(about) > 3 and not about[3])))

    def _frames(self):
        return [float(part) for part in self._do("frame of").split("|")]

    animation = property(lambda self: self.__dict__.get("_animation", ""), doc="The name of the animation that animate() started.")
    frame = property(lambda self: self._frames()[0], lambda self, number: self._do("to frame", float(number)), doc="Which frame of its animation it shows.")
    frame_speed = property(lambda self: self._frames()[3], lambda self, speed: self._do("frame speed", float(speed)), doc="How many frames it plays in a second. 0 stops it.")

    @property
    def animation_over(self):
        """Whether an animation that plays once is at its end."""
        frame, first, last, _ = self._frames()
        return last > first and frame >= last - 0.001

    @property
    def transparency(self):
        """How much one can see through it: 0 it is solid, 1 it can't be seen."""
        return self.__dict__.get("_see_through", 0.0)

    @transparency.setter
    def transparency(self, much):
        self.__dict__["_see_through"] = much = max(0.0, min(1.0, float(much)))
        self._do("see through", much)

    def flash(self, seconds):
        """Shows and hides it in turn, each for so many seconds. 0 ends it."""
        _flashing.pop(self.id, None)
        if seconds:
            _flashing[self.id] = self, max(1, round(float(seconds) * 60))
        self.visible = True

    def swap(self, other):
        """Changes places with another object."""
        self.position, other.position = tuple(other.position), tuple(self.position)

    def is_in(self, x, y, z, width, height, depth):
        """Whether it is inside this box: its middle, and how wide, high and deep it is."""
        return abs(self.x - x) <= width / 2 and abs(self.y - y) <= height / 2 and abs(self.z - z) <= depth / 2

    def is_on_line(self, start, end):
        """Whether a straight line between two places goes through its box."""
        low, high = 0.0, 1.0
        for a, b, middle, size in zip(start, end, self.position, self.box):
            if abs(b - a) < 1e-9:
                if abs(a - middle) > size / 2:
                    return False
                continue
            one, two = sorted(((middle - size / 2 - a) / (b - a), (middle + size / 2 - a) / (b - a)))
            low, high = max(low, one), min(high, two)
        return low <= high


_flashing, _animations = {}, {}


def _start_animations(all_):
    """{the name of a thing: {the name of an animation: (first frame, last frame, frames in a second, whether it goes on and on)}}"""
    _animations.update(all_)


def _launch(name, from_, speed, up=0):
    """Creates an object where another one is, and lets it fly the way that one is turned."""
    new = Things(name).create(*from_.position)
    turn = from_.heading[0] if from_ is lapix.player else from_.yaw
    tilt = from_.heading[1] if from_ is lapix.player else up
    new.yaw = turn
    _movers[new.id] = _Mover(new, [{"kind": "vector", "speed": float(speed), "yaw": turn, "up": tilt}])
    _movements.setdefault(name, [])
    return new


def _all_objects():
    """How many objects there are in this level."""
    return sum(not isinstance(thing, Panel) for name in lapix.objects if name != "Camera" for thing in Things(name))


# -- Arrays
class _Array:
    """lapix.array("Map"): numbers or words in up to three directions, counted from 0. .read(x, y, z), .write(value, x, y, z), and .at: a place that moves."""

    def __init__(self, size=(10, 1, 1), empty=0):
        self.size, self.empty, self.at = tuple(int(n) for n in (*size, 1, 1)[:3]), empty, [0, 0, 0]
        self.clear()

    def clear(self):
        self._all = {}

    def _spot(self, x, y, z):
        spot = int(x), int(y), int(z)
        if not all(0 <= n < m for n, m in zip(spot, self.size)):
            raise LapixError("%s is outside of the array, which is %s" % (spot, " x ".join(map(str, self.size))))
        return spot

    def read(self, x=None, y=0, z=0):
        return self._all.get(self._spot(*(self.at if x is None else (x, y, z))), self.empty)

    def write(self, value, x=None, y=0, z=0):
        self._all[self._spot(*(self.at if x is None else (x, y, z)))] = str(value) if self.empty == "" else value

    def at_end(self, way):
        return self.at[way] >= self.size[way] - 1

    def move(self, way, to=None):
        self.at[way] = self.at[way] + 1 if to is None else int(to)

    def save(self, name):
        _save("array " + str(name), {"size": list(self.size), "empty": self.empty, "all": [[*spot, value] for spot, value in self._all.items()]})

    def load(self, name):
        kept = _load("array " + str(name))
        if kept:
            self.size, self.empty = tuple(kept["size"]), kept["empty"]
            self._all = {tuple(spot): value for *spot, value in kept["all"]}
        return bool(kept)


_arrays = {}


def _array(name):
    """An array of the game: .read(), .write(), .size, .clear(), .save() and .load()."""
    if name not in _arrays:
        raise LapixError("there is no array %r. There are: %s" % (name, ", ".join(_arrays) or "none"))
    return _arrays[name]


def _start_array(name, size, empty):
    _arrays[name] = _Array(size, empty)


# -- Files of groups and items, such as [Settings] music = 5. They are kept as saves are, also in browsers
class _Ini:
    """lapix.ini("options"): .get(group, item, usual), .set(group, item, value), .remove(group, item). Kept at once."""

    def __init__(self, name):
        self.name = str(name)
        self.groups = _load("ini " + self.name, {})

    def get(self, group, item, usual=0):
        return self.groups.get(str(group), {}).get(str(item), usual)

    def set(self, group, item, value):
        self.groups.setdefault(str(group), {})[str(item)] = value
        _save("ini " + self.name, self.groups)

    def remove(self, group, item=None):
        self.groups.pop(str(group), None) if item is None else self.groups.get(str(group), {}).pop(str(item), None)
        _save("ini " + self.name, self.groups)


_inis = {}


def _ini(name="settings"):
    """A file of groups and items, by its name."""
    if name not in _inis:
        _inis[name] = _Ini(name)
    return _inis[name]


# -- Counters, scores, and tables of the best
class Counter(Text):
    """A number on the screen, as digits or as a bar. Made by add_counter(). .value, .low and .high. of: "score" or "lives" of the first player instead."""
    value, low, high, look, of, digits, colour, second, _said_last = 0, 0, 100, "number", "", 0, (248, 200, 88), None, None
    places, words, player = 0, "", 1

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if name in ("value", "low", "high") and not isinstance(self.value, str):
            self.__dict__["value"] = max(self.low, min(self.high, self.value))

    def _tick(self):
        if self.of:
            self.__dict__["value"] = max(self.low, min(self.high, getattr(lapix.players[int(self.player)], self.of)))
        now = self.value, self.low, self.high, self.colour, self.second, self.words
        if now == self._said_last or self._off:
            return
        self.__dict__["_said_last"] = now
        if self.look == "number":
            shown = "%.*f" % (self.places, self.value) if self.places else str(int(self.value)) if float(self.value).is_integer() else "%.2f" % self.value
            self.write(self.words + shown.rjust(self.digits, "0") if self.digits else self.words + shown)
        elif self.look.startswith("bar"):
            self._bar()

    _off = False

    def show(self):
        self.__dict__.update(_off=False, _said_last=None)
        self.visible = True

    def hide(self):
        self.__dict__["_off"] = True
        self.visible = False

    @property
    def shown(self):
        return not self._off and self.look != "hidden"

    def _bar(self):
        wide, high = self.size
        part = (self.value - self.low) / ((self.high - self.low) or 1)
        upright, back = "up" in self.look or "down" in self.look, "left" in self.look or "down" in self.look
        one, two = self.colour, self.second or self.colour
        full, dots = round(part * (high if upright else wide)), bytearray()
        for y in range(high):
            for x in range(wide):
                along = (high - 1 - y if upright else x) if not back else (y if upright else wide - 1 - x)
                mix = along / max(1, (high if upright else wide) - 1)
                red, green, blue = (round(a + (b - a) * mix) for a, b in zip(one, two))
                dots += bytes((blue, green, red, 250)) if along < full else bytes((30, 24, 20, 150))
        self.draw(wide, high, bytes(dots))
        self.__dict__.update(_shown=253, _steps=253)            # All of it at once: in words, how solid a dot is says when it comes


class Best(Text):
    """A table of the best scores. Made by add_high_scores(). It keeps itself. .add(score, name), .is_high(score), .rows: [(score, name), ...]"""
    count, rows, _dirty = 8, (), True

    def _begin(self, rows):
        self.__dict__["start"] = [tuple(row) for row in rows]
        self.__dict__["rows"] = [tuple(row) for row in _load("high scores " + self._called, None) or rows]

    def _keep(self):
        self.__dict__.update(rows=sorted(self.rows, key=lambda row: -row[0])[:self.count], _dirty=True)
        _save("high scores " + self._called, [list(row) for row in self.rows])

    def is_high(self, score):
        return score > 0 and (len(self.rows) < self.count or score > self.rows[-1][0])

    def add(self, score, name):
        self.__dict__["rows"] = [*self.rows, (score, str(name))]
        self._keep()

    def change(self, place, score=None, name=None):
        """The row at a place, from 1."""
        rows, n = list(self.rows), int(place) - 1
        if 0 <= n < len(rows):
            rows[n] = rows[n][0] if score is None else score, rows[n][1] if name is None else str(name)
            self.__dict__["rows"] = rows
            self._keep()

    def reset(self):
        self.__dict__["rows"] = list(self.start)
        self._keep()

    def ask(self, score, field):
        """Shows a field for the name, and puts it into the table when Enter is pressed."""
        if self.is_high(score):
            self.__dict__["_asks"] = score, field
            field.show()
            field.focus()

    def _tick(self):
        asks = self.__dict__.get("_asks")
        if asks and asks[1].entered:
            self.add(asks[0], asks[1].value)
            asks[1].hide()
            self.__dict__["_asks"] = None
        if self._dirty and not self._off:
            self.__dict__["_dirty"] = False
            self.write("\n".join("%d. %s\t%s" % (n, name, lapix.as_text(score)) for n, (score, name) in enumerate(self.rows, 1)) or " ")

    _off = False

    def show(self):
        self.__dict__.update(_off=False, _dirty=True)
        self.visible = True

    def hide(self):
        self.__dict__["_off"] = True
        self.visible = False

    shown = property(lambda self: not self._off)


# -- More for buttons, fields and lists
@_more
class Control(Control):
    def focus(self):
        """The keys go to it now."""
        global _focus
        _focus = self
        if isinstance(self, Field):
            _typed()

    def blur(self):
        global _focus
        if _focus is self:
            _focus = None

    has_focus = property(lambda self: _focus is self)


class Check(Button):
    """A box to tick. .checked"""
    checked = False

    def _draw_it(self):
        words = self.__dict__.get("words", "")
        self.__dict__["words"] = ("[x] " if self.checked else "[  ] ") + words
        Button._draw_it(self)
        self.__dict__["words"] = words

    def _enter(self):
        if self.enabled:
            self.__dict__["checked"] = not self.checked
            Button._enter(self)
            self._draw_it()

    def check(self, on=True):
        self.__dict__["checked"] = bool(on)
        if self.shown:
            self._draw_it()


class Radio(List):
    """Rows of which one is chosen, with a mark before each."""
    def _draw_it(self):
        self.__dict__["_first"] = 0
        self.write("\n".join("%s%s{}" % ("{gold}(o) " if n == self.chosen else "(  ) ", str(words)) for n, words in enumerate(self.rows)) or " ")


class Combo(Button):
    """A button that opens a list, and shows the row that was chosen: .value, .rows, .chosen"""
    list = None

    def _enter(self):
        if self.enabled:
            self.list.hide() if self.list.shown else self.list.show()
            Button._enter(self)

    def _tick(self):
        if self.list.pressed and self.list.shown:
            self.list.hide()
            self.__dict__["changed"] = True
            self.words = self.list.value or ""
        else:
            self.__dict__["changed"] = False
        Button._tick(self)

    changed = False
    value = property(lambda self: self.list.value)
    rows = property(lambda self: self.list.rows, lambda self, rows: setattr(self.list, "rows", rows))
    chosen = property(lambda self: self.list.chosen)
    is_open = property(lambda self: self.list.shown)

    def choose(self, number):
        self.list.chosen = number
        self.words = self.list.value or ""


@_more
class List(List):
    def insert(self, place, words):
        """Before the row at this place, from 0."""
        rows = list(self.rows)
        rows.insert(int(place), str(words))
        self.rows = rows

    def change(self, place, words):
        rows = list(self.rows)
        if 0 <= int(place) < len(rows):
            rows[int(place)] = str(words)
            self.rows = rows

    def remove(self, place):
        rows = list(self.rows)
        if 0 <= int(place) < len(rows):
            del rows[int(place)]
            self.rows = rows

    def scroll(self, to):
        self.__dict__["_first"] = int(to)
        if self.shown:
            self._draw_it()


Radio.__bases__ = (List,)
_extras = []


def _start_control(name, kind, x, y, size, box, more, shown, _before=_start_control):
    if kind in ("counter", "best"):
        _start_text(name, "text", x, y, size, (6, 3), size[0] * 3 // 4, box, None)
        thing = _texts[name]
        thing.__class__ = {"counter": Counter, "best": Best}[kind]
        thing.__dict__["_called"] = name
        rows = more.pop("rows", None)
        for key, value in more.items():
            thing.__dict__[key] = value
        if rows is not None:
            thing._begin(rows)
        _extras.append(thing)
        if not shown or thing.__dict__.get("look") == "hidden":
            thing.hide()
        return
    plain = {"check": "button", "radio": "list", "combo": "button"}.get(kind, kind)
    linked = more.pop("list", None)
    _before(name, plain, x, y, size, box, {}, False)
    thing = _texts[name]
    if kind != plain:
        thing.__class__ = {"check": Check, "radio": Radio, "combo": Combo}[kind]
    if linked:
        thing.__dict__["list"] = _texts[linked]
    for key, value in more.items():
        thing.__dict__[key] = value
    if kind == "field":
        thing.value = more.get("value", "")
    if shown:
        thing.show()


@_more
class Panel(Panel):
    """A picture in front of the world: .picture, .show(), .hide() and .put(x, y)."""
    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def put(self, x, y):
        """Its top left corner, in pixels of a picture 240 high, as for add_textbox()."""
        wide, high = getattr(self, "_measure", None) or self.size
        across, up = (float(x) + wide / 2) / 240 - lapix.frame_size()[0] / lapix.frame_size()[1] / 2, (120 - float(y) - high / 2) / 240
        for one in (self, getattr(self, "box", None)):
            if isinstance(one, Panel) or one is self:
                one.x_on_view, one.y_on_view = across, up
            elif isinstance(one, str):
                _panel(one, across, up)


def _picture_on_screen(name):
    thing = Things(name)[0]
    return thing if isinstance(thing, Panel) else _panel(name)


def _start_picture(name, width, height, shown):
    thing = _panel(name)
    thing.__dict__["_measure"] = width, height
    _pictures.add(name)
    if not shown:
        thing.hide()


_pictures = set()


def _control(name):
    """Something on the screen of the game, such as a button, a field, a list, a check box or a counter: .show(), .hide(), .shown, .enabled, .pressed."""
    if name in _pictures:
        return _picture_on_screen(name)
    thing = _words(name)
    if not isinstance(thing, (Control, Counter, Best)):
        raise LapixError("%r is a text or a menu, not a button, field or list" % name)
    return thing


lapix.button = lapix.field = lapix.list = _control


def _counter(name):
    """A counter or a table of high scores of the game."""
    thing = _words(name)
    if not isinstance(thing, (Counter, Best)):
        raise LapixError("%r isn't a counter" % name)
    return thing


# -- Texts with several paragraphs
def _set_paragraphs(name, all_):
    _paragraphs[name] = list(all_)


_paragraphs, _paragraph_at = {}, {}


def _paragraph(name, number):
    """Shows a paragraph of a text, from 1. Gives which one it is."""
    all_ = _paragraphs.get(name) or [""]
    _paragraph_at[name] = number = max(1, min(len(all_), int(number)))
    lapix.text(name).write(all_[number - 1])
    return number


def _tell_paragraph_of(name):
    """Which paragraph a text shows, from 1."""
    return _paragraph_at.get(name, 1)


lapix.paragraph_of = _tell_paragraph_of


def _tell_paragraphs(name):
    """All paragraphs of a text."""
    return _paragraphs.get(name, [])


lapix.paragraphs = _tell_paragraphs


# -- Before the rules of each tick
def _before_rules(iid, _before=_before_rules):
    global _idle_since, _pointer_was, _wheel_seen, _demo_at
    obj = _objects.get(iid)
    if obj and obj.ticks:
        _fired_now.clear()
        _fired_now.update(_fire_next)
        _fire_next.clear()
        _wheel_seen = False
        now = _access(iid, "mouse_x"), _access(iid, "mouse_y")
        if _keys_now or _fake_keys or now != _pointer_was or _pad_now:
            _idle_since = lapix.time()
        _pointer_was = now
        _twice.clear()
        for button in _MOUSE:
            if _mouse_pressed(button):
                last, x, y = _clicked_at.get(button, (-9, 0, 0))
                if lapix.time() - last < 0.4 and math.hypot(now[0] - x, now[1] - y) < lapix.frame_size()[1] / 60:       # Twice at the same place
                    _twice.add(button)
                    _clicked_at.pop(button)
                else:
                    _clicked_at[button] = lapix.time(), *now
        if not _paused:
            if _movements:
                obj.guard(_move_all, clear=False)
            for thing, each in list(_flashing.values()):
                if not thing.exists:
                    _flashing.pop(thing.id, None)
                elif _ticks % each == 0:
                    thing.visible = not thing.visible
        for one in _extras:
            obj.guard(one._tick, clear=False)
    _before(iid)


def _tick_with_demo(iid, _tick=API["tick"]):
    global _demo_at
    if _demo:
        _demo_at += 1
        if _demo[1]:
            _demo[0]["ticks"].append({})
        elif _demo_at >= len(_demo[0]["ticks"]):
            _stop_demo()
    _any_key_pressed.__dict__["held"] = _tick_with_demo.__dict__.get("fake", False)
    try:
        return _tick(iid)
    finally:
        _tick_with_demo.__dict__["fake"] = bool(_fake_keys)


API["tick"] = _tick_with_demo


def _mouse_down(button="left"):
    """While a button of the mouse is held."""
    return _MOUSE[button] in _keys_now


def _moment(tick):
    """Whether something that _Mover wrote down happened just now."""
    return tick >= _ticks - 1


def _randomize(number):
    """The same number gives the same random ones after it."""
    import random
    random.seed(number)


def _run_program(words):
    """Starts another program of the computer. Not in browsers."""
    import shlex
    import subprocess
    subprocess.Popen(shlex.split(str(words)))


_there_were = {}


def _all_gone(name, now):
    """Only in the moment when the last one is destroyed. name: another one for each place that asks."""
    before, _there_were[name] = _there_were.get(name, 0), now
    return bool(before) and not now


lapix.all_gone = _all_gone
_loops = {}


def _set_loop(name, index):
    """For loops of events: which number comes next. None ends the loop."""
    _loops[name] = float("inf") if index is None else int(index)


def _next_loop(name, now):
    """Which number of a loop comes after this one, see set_loop()."""
    return _loops.pop(name, now + 1)


def _set_player_key(way, key):
    """Another key for the player: "forward", "back", "left", "right" or "jump". Also for movements that keys steer."""
    ways = "forward", "back", "left", "right", "jump"
    if lapix.player:
        keys = list(lapix.player.keys)
        keys[ways.index(way)] = key
        lapix.player.keys = tuple(keys)
    _MOVE_KEYS[("up", "down", "left", "right", "jump")[ways.index(way)]] = (key,)


def _look_from_player(x, y, z):
    """Turns the player to a place."""
    a, b, c = lapix.player.position
    lapix.player.heading = math.degrees(math.atan2(x - a, z - c)), math.degrees(math.atan2(y - b, math.hypot(x - a, z - c)))


def _high_score(table, place, what=0):
    """The score at a place of a table, from 1, or with what=1 the name."""
    return table.rows[int(place) - 1][what] if 0 < int(place) <= len(table.rows) else "" if what else 0


lapix.mouse_down, lapix.moment, lapix.randomize, lapix.run_program, lapix.set_loop, lapix.next_loop, lapix.set_player_key, lapix.look_from_player, lapix.high_score = _mouse_down, _moment, _randomize, _run_program, _set_loop, _next_loop, _set_player_key, _look_from_player, _high_score
lapix.each_one = None


def _switched_on(name, on):
    """Only in the moment when a group of events is switched on."""
    before, _group_states[name] = _group_states.get(name, False), on
    return on and not before


lapix.group_switched_on = _switched_on
lapix.frame_time, lapix.set_frame_time, lapix.on_leave, lapix.on_end, lapix.quit, lapix.idle, lapix.fire, lapix.fired = _frame_time, _set_frame_time, _on_leave, _on_end, _quit, _idle, _fire, _was_fired
lapix.any_key_pressed, lapix.double_clicked, lapix.pointer_in, lapix.pointer_at, lapix.wheel, lapix.show_pointer = _any_key_pressed, _double_clicked, _pointer_in, _pointer_at, _wheel, _show_pointer
lapix.pause_game, lapix.go_on, lapix.restart_game, lapix.save_frame, lapix.load_frame = _pause_game, _go_on, _restart_game, _save_frame, _load_frame
lapix.record_demo, lapix.play_demo, lapix.stop_demo = _record_demo, _play_demo, _stop_demo
lapix.play_sample, lapix.change_sound, lapix.lock_channel, lapix.is_playing, lapix.sound_is_paused, lapix.sound_position = _play_sample, _change_sound, _lock_channel, _is_playing, _sound_is_paused, _sound_position
lapix.launch, lapix.all_objects, lapix.array, lapix.ini, lapix.counter, lapix.paragraph = _launch, _all_objects, _array, _ini, _counter, _paragraph


def _tell_background(red, green, blue):
    """Another colour behind everything, each part from 0 to 255."""
    return _ask("background", float(red), float(green), float(blue))


lapix.background = _tell_background


def _tell_full_screen(on=True):
    """The game fills the screen, or is in a window again."""
    return _ask("fullscreen", int(on))


lapix.full_screen = _tell_full_screen
lapix._start_picture = _start_picture
lapix._start_control, lapix._start_array, lapix._start_animations, lapix._start_paragraphs = _start_control, _start_array, _start_animations, _set_paragraphs

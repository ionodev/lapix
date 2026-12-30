# -- The computer around the game, forces, and more for texts, controls and players. The last part of the library ------
_close_seen, _dropped_seen, _own_clipboard, _picture_rate = [-9, False], [-9, []], "", 0.0


# -- The window and the computer
def _close_wanted():
    """Only in the moment when somebody closes the window. Where rules ask this, it stays open until they end the game."""
    if _close_seen[0] != _ticks:
        _ask("asks close", 1)
        _close_seen[:] = _ticks, bool(_ask("close asked"))
    return _close_seen[1]


def _dropped_files():
    """Only in the moment when files are dropped on the window: where they are."""
    if _dropped_seen[0] != _ticks:
        _dropped_seen[:] = _ticks, [one for one in str(_ask("dropped") or "").split("\n") if one]
    return _dropped_seen[1]


def _clipboard():
    """The text in the clipboard of the computer. In browsers only what the game put there."""
    if "_web_write" in globals() or _tester is not None:                        # A test leaves the clipboard of whoever runs it alone
        return _own_clipboard
    words = _ask("clipboard")
    return words if isinstance(words, str) else ""


def _to_clipboard(words=""):
    """Puts a text into the clipboard, or empties it."""
    global _own_clipboard
    _own_clipboard = str(words)
    if "_web_write" in globals():
        import js
        try:
            js.navigator.clipboard.writeText(_own_clipboard).then(_nothing, _nothing)
        except Exception:                       # Browsers allow it only after a click, and only on safe pages
            pass
    elif _tester is None:
        _ask("to clipboard", _own_clipboard)


def _nothing(*_):
    """For answers that nobody needs."""


def _system():
    """What the game runs on: "Linux", "Windows", "Mac" or "Browser"."""
    return "Browser" if "_web_write" in globals() else {"win32": "Windows", "darwin": "Mac"}.get(sys.platform, "Linux")


def _frame_rate(most=None):
    """How many pictures a second the game draws at most, 0 for as many as the screen shows. The rules always run 60 times a second."""
    global _picture_rate
    if most is not None:
        _picture_rate = max(0.0, float(most))
        _ask("frame rate", _picture_rate)
    return _picture_rate


_waits_for_screen = True


def _vsync(on=None):
    """Whether pictures wait for the screen. Without it they may be torn, but come sooner."""
    global _waits_for_screen
    if on is not None:
        _waits_for_screen = bool(on)
        _ask("vsync", int(_waits_for_screen))
    return _waits_for_screen


def _debugger_pause():
    """Stands still in "lapix run --debug", until somebody goes on there. Does nothing in a finished game."""
    _ask("debugger pause", 1)


_measures = True


def _profile(on=True):
    """Whether the profiler of the event editor counts from now on."""
    global _measures
    _measures = bool(on)


def _notice(function, _before=_notice):
    return _before(function) if _measures else None


# -- Limits
_times_done = {}


def _up_to(name, times):
    """True only so many times in a frame. name: another one for each place that asks."""
    _times_done[name] = done = _times_done.get(name, 0) + 1
    return done <= int(times)


def _arrive(_before=_arrive):
    _before()
    _times_done.clear()
    _forces.clear()
    _ask("asks close", 0)


_saved_at = -9


def _save_frame(name, values=None, _before=_save_frame):
    """Keeps where everything in this level is, under a name, together with values: {"score": 3}."""
    global _saved_at
    _before(name, values)
    _saved_at = _ticks


def _frame_saved():
    """Only in the moment after save_frame()."""
    return _moment(_saved_at) and _begins("lapix saved %d" % _saved_at)


# -- Forces: something that blows, pulls, or carries what lies on it
_forces, _no_bodies = {}, set()
_TO = {"to the right": (1, 0, 0), "to the left": (-1, 0, 0), "up": (0, 1, 0), "down": (0, -1, 0), "away": (0, 0, 1), "closer": (0, 0, -1)}


class _Force:
    """What thing.blow(), .pull() and .carry() make. .on, .strength, .reach and .way can change."""

    def __init__(self, thing, kind, strength, reach=0, way="up"):
        self.thing, self.kind, self.strength, self.reach, self.way, self.on = thing, kind, float(strength), float(reach), way, True

    def _tick(self):
        mine, box, way = self.thing, self.thing.box or (0, 0, 0), _TO.get(self.way, self.way)
        for name in lapix.objects:
            if name == "Camera" or not _is_body(name):
                continue
            for one in Things(name):
                if one is mine or one.id == mine.id:
                    continue
                away = [a - b for a, b in zip(one.position, mine.position)]
                if self.kind == "pull":
                    far = math.sqrt(sum(part * part for part in away))
                    if not 0.01 < far < self.reach:
                        continue
                    push = [-part / far * self.strength * (1 - far / self.reach) for part in away]
                elif self.kind == "blow":
                    along = sum(a * b for a, b in zip(away, way))
                    if not 0 < along < self.reach or any(abs(a) > size / 2 for a, size, part in zip(away, box, way) if not part):
                        continue
                    push = [part * self.strength * (1 - along / self.reach) for part in way]
                else:
                    half = one.box[1] / 2 if one.box else 0
                    if abs(away[0]) > box[0] / 2 or abs(away[2]) > box[2] / 2 or not -0.5 < away[1] - half - box[1] / 2 < 1:
                        continue
                    push = None
                try:
                    if push:
                        one.push(*(part * _STEP for part in push))
                    else:
                        x, y, z = one.velocity
                        one.velocity = x + (way[0] * self.strength - x) * 0.25, y, z + (way[2] * self.strength - z) * 0.25
                except LapixError:              # Nothing can push it
                    _no_bodies.add(name)
                    break
        player = lapix.player
        if player and self.kind == "carry":
            under = player.standing_on
            if under is not None and under.id == mine.id:
                x, y, z = player.position
                player.position = x + way[0] * self.strength * _STEP, y, z + way[2] * self.strength * _STEP


def _is_body(name):
    """Whether things of this name can be pushed. It is found out once, so that everything else costs nothing."""
    if name in _no_bodies:
        return False
    if name not in _bodies:
        first = next(iter(Things(name)), None)
        if first is None:
            return False
        try:
            if isinstance(first, Panel):
                raise LapixError(name)
            first.velocity
            _bodies.add(name)
        except LapixError:
            _no_bodies.add(name)
            return False
    return True


_bodies = set()


def _force_of(thing):
    """What thing.blow(), .pull() or .carry() made of it, or None."""
    return _forces.get(thing.id)


_force_kinds = {}


def _start_forces(all_):
    """What the properties say: {name: {"kind": "blow", "strength": 100, "reach": 60, "way": "up"}}"""
    _force_kinds.update(all_)


def _move_all(_before=_move_all):
    _before()
    for name, how in _force_kinds.items():
        for thing in Things(name):
            if thing.id not in _forces:
                _forces[thing.id] = made = _Force(thing, how["kind"], how.get("strength", 100), how.get("reach", 0), how.get("way", "up"))
                made.on = not how.get("off")
    for number, force in list(_forces.items()):
        if not force.thing.exists:
            del _forces[number]
        elif force.on:
            force._tick()


@_more
class Thing3D(Thing3D):
    def blow(self, strength, reach=60, way="up"):
        """It becomes a fan: bodies that fall are pushed away, less the farther they are. way: "up", "to the right" and so on."""
        _forces[self.id] = _Force(self, "blow", strength, reach, way)

    def pull(self, strength, reach=60):
        """It becomes a magnet for bodies that fall. Below 0 it pushes them away."""
        _forces[self.id] = _Force(self, "pull", strength, reach)

    def carry(self, speed, way="to the right"):
        """It becomes a treadmill: what lies on it, and the player, go along with it."""
        _forces[self.id] = _Force(self, "carry", speed, 0, way)

    def switch_force(self, on=True):
        """Switches off what blow(), pull() or carry() did, or on again."""
        if self.id in _forces:
            _forces[self.id].on = bool(on)

    @property
    def on_screen(self):
        """Whether its middle is in the picture. Something else can still be in front of it."""
        camera = Things("Camera")[0]
        ahead = [b - a for a, b in zip(camera.position, camera.target)]
        long = math.sqrt(sum(part * part for part in ahead)) or 1
        ahead = [part / long for part in ahead]
        flat = math.hypot(ahead[0], ahead[2]) or 1e-6
        side = ahead[2] / flat, 0, -ahead[0] / flat
        up = ahead[1] * side[2] - ahead[2] * side[1], ahead[2] * side[0] - ahead[0] * side[2], ahead[0] * side[1] - ahead[1] * side[0]
        to = [a - b for a, b in zip(self.position, camera.position)]
        deep, across, high = (sum(a * b for a, b in zip(to, way)) for way in (ahead, side, up))
        wide, tall = lapix.frame_size()
        half = Panel.VIEW / 2 * deep
        return deep > 0 and abs(high) <= half and abs(across) <= half * wide / tall


# -- Texts and controls
@_more
class Text(Text):
    ink = ""

    def set_colour(self, colour):
        """Another colour for all of its words that have none of their own: (red, green, blue)."""
        name = "#%02x%02x%02x" % tuple(int(part) for part in colour)
        Text.COLOURS[name] = tuple(int(part) for part in colour)
        self.__dict__["ink"] = name
        if self.__dict__.get("_last_page") is not None and self.visible:
            shown, steps = self._shown, self._steps
            self._page(*self.__dict__["_last_page"])
            self.__dict__["_shown"] = self._steps if shown >= steps else shown

    def _page(self, text, arrow, _before=Text._page):
        self.__dict__["_last_page"] = text, arrow
        _before(self, "{%s}%s" % (self.ink, str(text).replace("{}", "{%s}" % self.ink)) if text and self.ink else text, arrow)


@_more
class Field(Field):
    read_only, edited = False, False            # edited: only in the moment when somebody typed something else

    def _tick(self, _before=Field._tick):
        value = self.value
        _before(self)
        if self.read_only and self.value != value:
            self.value = value
        self.__dict__["edited"] = self.value != value

    @property
    def is_number(self):
        """Whether a number is in it."""
        try:
            float(self.value)
            return True
        except ValueError:
            return False

    def copy(self):
        """Puts what is in it into the clipboard."""
        _to_clipboard(self.value)

    def paste(self):
        """Adds the text of the clipboard at the cursor."""
        words = " ".join(_clipboard().split())[:max(0, self.most - len(self.value))]
        at = self._at
        self.value = self.value[:at] + words + self.value[at:]
        self.__dict__["_at"] = at + len(words)

    def save(self, name):
        """Keeps what is in it under a name, as saves are kept."""
        _save("text " + str(name), self.value)

    def load(self, name):
        self.value = str(_load("text " + str(name), self.value))


@_more
class List(List):
    def find(self, words, whole=False):
        """The number of the first row with these words, from 1, or 0. whole: the row says nothing else."""
        words = str(words).lower()
        return next((n for n, row in enumerate(self.rows, 1) if (words == str(row).lower() if whole else words in str(row).lower())), 0)

    @property
    def clicked_twice(self):
        """Only in the moment when a row is clicked twice."""
        return bool(self.shown and self.enabled and _double_clicked("left") and self._under_mouse())

    def save(self, name):
        """Keeps its rows under a name, as saves are kept."""
        _save("list " + str(name), [str(row) for row in self.rows])

    def load(self, name):
        self.rows = _load("list " + str(name), list(self.rows))


# -- Sounds: what was set
_channel_pan, _channel_pitch = {}, {}


def _change_sound(sound, what, number=0, _before=_change_sound):
    """Changes a sound while it plays, by its name or its channel, 0 for all: "volume" 0 to 100, "pan" -100 to 100, "position" in seconds, "frequency" 1 is as recorded, "pause", "resume", "stop"."""
    for channel in _channels_of(sound) if sound != 0 else ():
        if what in ("pan", "frequency"):
            {"pan": _channel_pan, "frequency": _channel_pitch}[what][channel] = float(number)
    _before(sound, what, number)


def _sound_is(sound, what):
    """The "volume", "pan" or "frequency" of a sound, by its name or channel, 0 for all."""
    if sound == 0:
        return {"volume": _main_volume, "pan": _main_pan, "frequency": 1.0}[what]
    channel = next(iter(_channels_of(sound)), None)
    return {"volume": (_channel_volume, 100.0), "pan": (_channel_pan, _main_pan), "frequency": (_channel_pitch, 1.0)}[what][0].get(channel, {"volume": 100.0, "pan": _main_pan, "frequency": 1.0}[what])


# -- Several players: each has keys, and a gamepad
_PLAYER_KEYS = {1: _MOVE_KEYS, 2: {"up": ("w",), "down": ("s",), "left": ("a",), "right": ("d",), "jump": ("q",)},
                3: {"up": ("i",), "down": ("k",), "left": ("j",), "right": ("l",), "jump": ("u",)}, 4: {"up": ("t",), "down": ("g",), "left": ("f",), "right": ("h",), "jump": ("r",)}}


def _pressing(way, once=False, player=1):
    """Whether a key of a player, or the same on that player's gamepad, is held."""
    player = int(player)
    if lapix.players[player].ignored:
        return 0
    keys, button = _PLAYER_KEYS[player][way], way if way != "jump" else "a"
    if any(_key_pressed(key) if once else _key_down(key) for key in keys):
        return 1
    if not _several_players():
        return int(_pad_pressed("a") if once and way == "jump" else not once and lapix.pad.down(button))
    pads = lapix.pads
    if len(pads) < player:
        return 0
    down, key = pads[player - 1].down(button), (player, button)
    before, _pads_before[key] = _pads_before.get(key, False), down
    return int(down and not before if once else down)


_pads_before = {}


def _several_players():
    return any(int(one.get("player", 1)) > 1 for kinds in _movements.values() for one in kinds)


def _set_player_key(way, key, player=1, _before=_set_player_key):
    """Another key for a player: "forward", "back", "left", "right" or "jump". Also for movements that keys steer."""
    if int(player) == 1:
        return _before(way, key)
    _PLAYER_KEYS[int(player)][{"forward": "up", "back": "down"}.get(way, way)] = (key,)


def _player_key(way, player=1):
    """Which key a player has for "forward", "back", "left", "right" or "jump"."""
    return _PLAYER_KEYS[int(player)][{"forward": "up", "back": "down"}.get(way, way)][0]


lapix.close_wanted, lapix.dropped_files, lapix.clipboard, lapix.to_clipboard, lapix.system = _close_wanted, _dropped_files, _clipboard, _to_clipboard, _system
lapix.frame_rate, lapix.vsync, lapix.debugger_pause, lapix.profile, lapix.up_to = _frame_rate, _vsync, _debugger_pause, _profile, _up_to
lapix._start_forces = _start_forces
lapix.save_frame, lapix.frame_saved, lapix.force_of = _save_frame, _frame_saved, _force_of
lapix.change_sound, lapix.sound_is, lapix.set_player_key, lapix.player_key = _change_sound, _sound_is, _set_player_key, _player_key

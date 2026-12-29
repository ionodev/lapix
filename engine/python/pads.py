

# -- Lapix: gamepads. See engine/src/pads.rs ----------------------------------
_PAD_BUTTONS = {name: n for n, name in enumerate((        # As on an Xbox pad. "a" is the lowest of the four, whatever is written on it
    "a", "b", "x", "y", "left shoulder", "right shoulder", "left trigger", "right trigger", "back", "start", "left stick", "right stick", "up", "down", "left", "right", "guide"))}


class _Pad:
    """One gamepad, or all of them together: lapix.pad is for games with one player, who may use any."""
    __slots__ = ("_number",)

    def __init__(self, number):
        self._number = number

    @property
    def number(self):
        """1 for the first one. A pad keeps it while it is plugged in."""
        return self._number

    def _state(self):
        """(buttons, left x, left y, right x, right y, left trigger, right trigger), or None if there is no pad."""
        told = _access(_owner().iid, "pad", self._number)
        if not told:
            return None
        down, *sticks = told.split("|")
        return (int(down), *map(float, sticks))

    def down(self, button):
        """While a button is held: a, b, x, y, left shoulder, right shoulder, left trigger, right trigger, back, start, up, down, left, right, guide, and left stick or right stick when it is pressed in."""
        if button.lower() not in _PAD_BUTTONS:
            raise ValueError("a gamepad has no button %r: use one of %s" % (button, ", ".join(_PAD_BUTTONS)))
        state = self._state()
        return bool(state and state[0] >> _PAD_BUTTONS[button.lower()] & 1)

    @property
    def left(self):
        """The left stick: (to the right, up), from -1 to 1. (0, 0) in the middle, and without a pad."""
        state = self._state()
        return state[1:3] if state else (0.0, 0.0)

    @property
    def right(self):
        """The right stick, as left."""
        state = self._state()
        return state[3:5] if state else (0.0, 0.0)

    @property
    def left_trigger(self):
        """How far it is pulled, from 0 to 1."""
        state = self._state()
        return state[5] if state else 0.0

    @property
    def right_trigger(self):
        """How far it is pulled, from 0 to 1."""
        state = self._state()
        return state[6] if state else 0.0

    @property
    def is_there(self):
        """Whether it is plugged in. Browsers only tell after a button was pressed."""
        return self._state() is not None

    @property
    def name(self):
        """What the pad says it is, or "" if it isn't there."""
        return _pads_there().get(self._number, "")

    def __repr__(self):
        return "<gamepad %d %s>" % (self._number, self.name)


def _pads_there():
    """{number: name} of the pads that are plugged in."""
    return {int(number): name for number, _, name in (line.partition(" ") for line in _access(_owner().iid, "pads").split("\n") if line)}


class _Pads:
    """lapix.pads: the gamepads that are plugged in now, for several players. One of them keeps its number until it is pulled out."""

    def __iter__(self):
        return iter([_Pad(number) for number in _pads_there()])

    def __len__(self):
        return len(_pads_there())

    def __getitem__(self, index):
        return list(self)[index]


def _pad_down(button):
    """While a button of any gamepad is held, as key_down() for keys: lapix.pad_down("a"). lapix.pad.down() has their names."""
    return lapix.pad.down(button)


lapix.pad, lapix.pads, lapix.pad_down = _Pad(0), _Pads(), _pad_down


@_more
class Player(Player):
    pad_turning = 160, 110                      # Degrees a second when the right stick is all the way: to the side, up and down
    pad_jump, pad_run, pad_sink = "a", "left stick", "b"        # pad_sink: down, while flying
    _stick, _runs_on, _jump_rests = None, False, False

    def _look(self, _before=Player._look):
        _before(self)
        self._stick = pad = lapix.pad._state()
        if pad is None or self.frozen:
            self._jump_rests = True             # A button that chose something in a menu isn't a jump as well
            return
        aside, up = pad[3], pad[4]
        self._turn += aside * abs(aside) * self.pad_turning[0] * self._pace                  # Slower near the middle, for looking at something
        self._tilt = max(-85.0, min(85.0, self._tilt + up * abs(up) * self.pad_turning[1] * self._pace))
        if not self._pressed(self.pad_jump):
            self._jump_rests = False
        self._runs_on = math.hypot(pad[1], pad[2]) > 0.3 and (self._runs_on or self._pressed(self.pad_run))       # One press, until it stops

    def _pressed(self, button):
        return bool(button and self._stick and self._stick[0] >> _PAD_BUTTONS[button] & 1)

    def _wishes(self, _before=Player._wishes):
        ahead, aside, jump = _before(self)
        if self._stick:
            ahead, aside = max(-1, min(1, ahead + self._stick[2])), max(-1, min(1, aside + self._stick[1]))
            jump = jump or not self._jump_rests and self._pressed(self.pad_jump)
        return ahead, aside, jump

    def _runs(self, _before=Player._runs):
        return _before(self) or bool(self.run and self._runs_on)

    def _rises(self, jump, _before=Player._rises):
        return _before(self, jump) - self._pressed(self.pad_sink)


@_more
class Menu(Menu):
    def _down(self, _before=Menu._down):
        down, pad = _before(self), lapix.pad._state()
        if pad:
            held = {name for name, n in _PAD_BUTTONS.items() if pad[0] >> n & 1}
            down |= held & {"up", "down", "left", "right"}
            aside, up = pad[1:3]
            if max(abs(aside), abs(up)) > 0.5:
                down.add(("right" if aside > 0 else "left") if abs(aside) > abs(up) else "up" if up > 0 else "down")
            if "a" in held:
                down.add("choose")
            if "start" in held or "b" in held and self.is_open:
                down.add("key " + (self.toggle or ("",))[0])
        return down

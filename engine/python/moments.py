# -- When something happens, for rules and for events. After levels.py ------------------------------------
_keys_now, _keys_before, _pad_now, _pad_before = frozenset(), frozenset(), 0, 0
_begun, _timers, _later, _entered = {}, {}, [], 0
_MOUSE = {"left": "1", "right": "2", "middle": "4"}


def _notice_senses(keys, pad):              # fast.py calls it at the beginning of each tick
    global _keys_now, _keys_before, _pad_now, _pad_before
    _keys_before, _keys_now = _keys_now, keys
    _pad_before, _pad_now = _pad_now, int(pad.split("|")[0]) if pad else 0


def _tick_with_moments(iid, _tick=API["tick"]):
    if _later and iid in _objects:
        due = [one for one in _later if one[0] <= _ticks]
        _later[:] = [one for one in _later if one[0] > _ticks]
        for _, function, given in due:
            _objects[iid].guard(lambda: function(*given), clear=False)
    return _tick(iid)


API["tick"] = _tick_with_moments


def _key_pressed(key):
    """Only in the moment when a key goes down. key_down() is true as long as it is held."""
    _key_down(key)                          # Says what is wrong with the name
    code = str(_KEYS.get(key.lower()) or ord(key.upper()))
    return code in _keys_now and code not in _keys_before


def _mouse_pressed(button="left"):
    """Only in the moment when a button of the mouse goes down: "left", "right" or "middle"."""
    if button not in _MOUSE:
        raise ValueError(f"unknown button {button!r}: use left, right or middle")
    return _MOUSE[button] in _keys_now and _MOUSE[button] not in _keys_before


def _pad_pressed(button):
    """Only in the moment when a button of any gamepad goes down. lapix.pad.down() has their names."""
    if button not in _PAD_BUTTONS:
        raise ValueError(f"unknown button {button!r}: use one of {', '.join(_PAD_BUTTONS)}")
    bit = 1 << _PAD_BUTTONS[button]
    return bool(_pad_now & bit and not _pad_before & bit)


def _every(seconds, name="every"):
    """True once in so many seconds: if lapix.every(2, "wave"): ... name: another one for each place in the rules that asks."""
    long = max(1, round(seconds * 60))
    last = _timers.get(name)
    if last is None:
        _timers[name] = _ticks - _ticks % long if long < 2 else _ticks
        return long < 2
    if _ticks - last < long:
        return False
    _timers[name] = _ticks if _ticks - last >= 2 * long else last + long
    return True


def _after(seconds, function, *given):
    """Runs a function later, once: lapix.after(3, open_gate)."""
    _later.append((_ticks + max(1, round(seconds * 60)), function, given))


def _begins(name):
    """For what shall happen once while something goes on: if near and lapix.begins("near"): ... True in the first tick, and again after a break."""
    last, _begun[name] = _begun.get(name), _ticks
    return last is None or last < _ticks - 1


def _just_started():
    """Only in the first tick of the game."""
    return _owner().ticks == 1


def _just_entered(level=None):
    """Only in the moment when the player comes to a level, or to this one. For the first level also when the game starts."""
    return (_entered == _ticks or _owner().ticks == 1) and level in (None, lapix.level)


def _arrive(_before=_arrive):
    global _entered
    if _fresh:                              # Nothing waits any more, and every clock begins again
        _later.clear(), _timers.clear(), _begun.clear()
    _before()
    _entered = _ticks + 1


def _all_of(*names):
    """Every object of several names, as one list: lapix.all_of("Bat", "Rat")."""
    return [thing for name in names for thing in Things(name)]


def _as_text(value):
    """How a text shows a value: 3 instead of 3.0, and 0.33 instead of 0.3333333."""
    return f"{round(value, 2):g}" if isinstance(value, float) and abs(value) < 1e6 else str(value)


@_more
class Player(Player):
    name = "Player"

    def touches(self, thing):
        """Whether the player's body overlaps the box around a thing."""
        x, y, z = self.position
        half = self.height / 2 + 0.5
        return all(abs(a - b) * 2 < c + d for a, b, c, d in zip((x, y - self.height + half, z), thing.position, (2 * self.WIDTH, 2 * half, 2 * self.WIDTH), thing.box))


lapix.key_pressed, lapix.mouse_pressed, lapix.pad_pressed, lapix.every, lapix.after = _key_pressed, _mouse_pressed, _pad_pressed, _every, _after
lapix.begins, lapix.just_started, lapix.just_entered, lapix.as_text, lapix.all_of = _begins, _just_started, _just_entered, _as_text, _all_of

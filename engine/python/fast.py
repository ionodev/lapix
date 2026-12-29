# -- Lapix: the ways that every tick takes, short. The last part of the library ------
# In a browser Python runs in WebAssembly, and each question to the engine passes through JavaScript as text. So a tick asks once for all that
# doesn't change while it runs, sends all moves together as plain numbers, and leaves out what can't be seen.
_senses = None                              # While a tick runs: (the keys that are down, the pads together as text)
_codes = {}


def _key_down(key, _slow=_key_down):
    if _senses is None or _fake_keys is not None:
        return _slow(key)
    code = _codes.get(key)
    if code is None:
        _slow(key)                          # Says what is wrong with the name
        code = _codes[key] = str(_KEYS.get(key.lower()) or ord(key.upper()))
    return code in _senses[0]


lapix.key_down = _key_down


def _any_key():
    """Whether anything is pressed: a key, a button of the mouse or of a gamepad. For "press any key"."""
    keys, pad = _senses or (lambda told: (told[0].split(), told[2]))(_access(_owner().iid, "senses").partition("/"))
    return bool(keys) or bool(pad) and pad.split("|")[0] != "0" or bool(_fake_keys)


def _may_sound():
    """Whether sounds can be heard yet. In a browser only after the player pressed a key or clicked, and Escape doesn't count."""
    return _access(_owner().iid, "may sound") == 1


lapix.any_key, lapix.may_sound = _any_key, _may_sound


def _pad_state(self, _slow=_Pad._state):
    if _senses is None or self._number:
        return _slow(self)
    told = _senses[1]
    if not told:
        return None
    down, *sticks = told.split("|")
    return (int(down), *map(float, sticks))


_Pad._state = _pad_state


def _before_rules(iid):                     # controls.py has something to do here
    pass


def _tick_with_senses(iid, _tick=API["tick"]):
    global _senses
    told = _access(iid, "senses")
    keys, _, pad = told.partition("/")
    _senses = frozenset(keys.split()), pad
    _notice_senses(*_senses)
    try:
        _before_rules(iid)
        return _tick(iid)
    finally:
        _senses = None
        if _ticks == 90:                    # What is there by now stays. Python then never looks through all of it again in the middle of the game
            import gc
            gc.collect()
            gc.freeze()
            gc.set_threshold(20000, 20, 50)


API["tick"] = _tick_with_senses


# -- Things by their names
_names = None


def _is_known(self, name):
    global _names
    if _names is None:
        _names = frozenset(self)            # A game can't get new kinds of things while it runs
    return name in _names


_Objects.__contains__ = _is_known


def _first(self):
    found = _found.get(self._name)
    if not found:
        found = self._all()
        if not found:
            raise LapixError(f"no {self._name!r} exists right now")
    return found[0]


Things._first = _first


# -- Moving
def _state(self, _slow=Thing3D._state):
    kept = self.__dict__.get("_kept")
    if kept is not None and (kept[0] == "mine" or kept[0] == _ticks):
        return kept[1]
    return _slow(self)


def _change(self, place, values):
    own = self.__dict__
    kept = own.get("_kept")
    state = kept[1] if kept is not None and (kept[0] == "mine" or kept[0] == _ticks) else self._state()
    x, y, z = values
    new = float(x), float(y), float(z)
    if place >= len(state):
        raise LapixError(f"{self.name} has no {('position', 'rotation', 'scale', 'target')[place]}")
    if state[place] != new:
        state[place] = new
        if kept is None or kept[0] != "mine":
            own["_kept"] = _ticks if self._collides() else "mine", state
        _moved[self.id, place] = new


Thing3D._state, Thing3D._change = _state, _change


def _send_moves():
    """All moves of a tick at once: thing, what, x, y, z, and so on."""
    orders, aims = [], []
    for (fixed, place), (x, y, z) in _moved.items():
        if place < 3:                       # The engine leaves out what is gone
            orders += fixed, place, x, y, z
        else:
            aims.append((fixed, x, y, z))
    _moved.clear()
    for fixed, x, y, z in aims:
        if fixed not in _destroyed and _things[fixed].exists:
            _bridge("aim", _things[fixed].name, fixed, x, y, z)
    if orders:
        if "_web_moves" in globals():
            import array
            _web_moves(array.array("d", orders))
        else:
            _access(_owner().iid, "moves", *orders)


# -- Panels: most of a game's are hidden at any time
def _panels_follow():
    place = ahead = None
    for panel in _panels:
        own = panel.__dict__
        if own.get("_visible") is False:
            picture = own.get("_picture")
            if (picture is None or panel._hidden and picture == panel._loaded) and type(panel) in _usual_panels:
                continue
        if place is None:
            camera = Things("Camera")._first()
            place = camera.position
            ahead = [a - b for a, b in zip(camera.target, place)]
            size = math.sqrt(sum(a * a for a in ahead)) or 1
            ahead = [a / size for a in ahead]
        panel.follow(place, ahead)


_usual_panels = {Panel, Text, Menu}               # Others may do more, even while they are hidden

# -- Several levels in one game. After fast.py ------------------------------------
_codes, _fresh = {}, False                                  # What each level begins with, and whether this one begins again
_walkers, _firsts, _comers, _going = {}, {}, {}, None        # By the levels' names: their players, what they begin with, and the rules for arriving
lapix.level = ""


def _go_to(level, at=None, looking=None):
    """To another level, before the next tick. Everything there is as it was left, and what the player carries with attach_to() comes along.

    at: where the player's eyes are then. Without it the player is where they were the last time, or at the level's start. looking: (turn, tilt)."""
    global _going, _fresh
    if level not in _firsts:
        raise LapixError(f"there is no level {level!r}. There are: {', '.join(_firsts)}")
    _going, _fresh = (level, at, looking), False


def _restart():
    """This level from its beginning, before the next tick: its things, the player and all that waits are as at the start. What the rules remember stays,
    such as a score, and so do texts and menus."""
    global _going, _fresh
    _going, _fresh = (lapix.level, None, None), True


def _on_enter(level):
    """@lapix.on_enter("Cellar") above a function: it runs each time when the player comes to this level. For the first level also when the game starts."""
    def keep(function):
        _comers.setdefault(level, []).append(function)
        return function
    return keep


def _begin_level(level):
    code, _firsts[level] = _firsts[level], None
    if code:
        exec(compile(code, "<level>", "exec"), {"lapix": lapix})


def _arrive():
    global _going, _fresh
    (level, at, looking), _going = _going, None
    if _fresh:
        _fresh = False
        _send_moves()
        told = _access(_owner().iid, "restart", "")
        if told != 1:
            raise LapixError(told)
        _found.clear()
        for thing in _things.values():
            if not isinstance(thing, Panel):
                thing.refresh()
        lapix.player, _firsts[level] = None, _codes[level]
        _begin_level(level)
    elif level != lapix.level:
        _send_moves()
        _walkers[lapix.level] = lapix.player
        told = _access(_owner().iid, "go to", level)
        if told != 1:
            raise LapixError(told)
        _found.clear()
        for thing in _things.values():
            if not isinstance(thing, Panel):
                thing.refresh()
        lapix.level, lapix.player = level, _walkers.get(level)
        if _firsts[level] is not None:
            _begin_level(level)
    if lapix.player:
        if at is not None:
            lapix.player.position = at
        if looking is not None:
            lapix.player.heading = looking
        lapix.player._show()
    elif at is not None:
        _camera = Things("Camera")._first()
        ahead = [a - b for a, b in zip(_camera.target, _camera.position)]
        _camera.position = at
        _camera.target = [a + b for a, b in zip(at, ahead)]
    for function in _comers.get(level, ()):
        _owner().guard(function, clear=False)


def _start_levels(names, codes):
    """The last line of the rules: all levels of the game, and what each of them begins with."""
    lapix.level = names[0]
    _firsts.update(zip(names, codes))
    _codes.update(_firsts)
    _begin_level(names[0])
    for level in _comers:
        if level not in _firsts:
            raise LapixError(f"on_enter: there is no level {level!r}. There are: {', '.join(names)}")
    _at_start(lambda: [_owner().guard(function, clear=False) for function in _comers.get(names[0], ())])


@_more
class Player(Player):
    def _tick(self, _before=Player._tick):
        if self is lapix.player:                    # The others wait in their levels
            _before(self)


def _tick_between(iid, _tick=API["tick"]):
    if _going and iid in _objects:
        _objects[iid].guard(_arrive, clear=False)
    return _tick(iid)


API["tick"] = _tick_between
lapix.go_to, lapix.restart, lapix.on_enter, lapix._start_levels = _go_to, _restart, _on_enter, _start_levels

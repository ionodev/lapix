# -- Rules that change while the game runs, under `lapix run`. After levels.py, and never in a finished game. See src/live.rs
import ast as _ast

_running = {}                                  # The rules as they are now: "code"


def _keep_code(iid, code, _start=API["start"]):
    _running["code"] = code
    return _start(iid, code)


API["start"] = _keep_code


def _read_rules(code):
    """[(the syntax tree, the file's name)], as start() reads them."""
    return [(_ast.parse(part, name), name) for part, name in _parts_of(code)]


_FUNCTIONS = _ast.FunctionDef, _ast.AsyncFunctionDef


def _sorted_out(parts):
    """({functions and classes by name}, {values by name}, imports, everything else)"""
    made, values, imports, others = {}, {}, [], []
    for part in (one for tree, _ in parts for one in tree.body):
        if isinstance(part, (*_FUNCTIONS, _ast.ClassDef)):
            if part.name in made:
                others.append(part)
            made[part.name] = part
        elif isinstance(part, _ast.Assign) and all(isinstance(t, _ast.Name) for t in part.targets):
            values[tuple(t.id for t in part.targets)] = part
        elif isinstance(part, (_ast.Import, _ast.ImportFrom)):
            imports.append(part)
        elif not (isinstance(part, _ast.Expr) and isinstance(part.value, _ast.Constant)):
            others.append(part)
    return made, values, imports, others


def _same(a, b):
    return _ast.dump(a) == _ast.dump(b)


def _reason(old, new, space):
    """Why these rules can't take the place of the old ones while the game runs, or nothing."""
    if [_ast.dump(p) for p in old[3]] != [_ast.dump(p) for p in new[3]]:
        return "something changed that only happens at the start"
    for name, was in old[0].items():
        now, there = new[0].get(name), space.get(name)
        if now is None:
            if was.decorator_list and [_ast.unparse(d) for d in was.decorator_list] not in (["lapix.every_frame"], ["lapix.at_start"]):
                return f"{name} is gone"
        elif type(was) is not type(now) or [_ast.dump(d) for d in was.decorator_list] != [_ast.dump(d) for d in now.decorator_list]:
            return f"{name} is something else now"
        elif not _same(was, now):
            if isinstance(now, _ast.ClassDef):
                if not isinstance(there, type) or now.decorator_list or [_ast.dump(b) for b in was.bases + was.keywords] != [_ast.dump(b) for b in now.bases + now.keywords] or "super(" in _ast.unparse(now):
                    return f"the class {name} changed"
            elif not isinstance(there, types.FunctionType) or there.__code__.co_freevars:
                return f"{name} can't be exchanged"
    return ""


@api
def live_fits(iid, code):
    obj = _objects[iid]
    _current.append(obj)
    try:
        _send_moves()                       # Before the engine changes its things
    finally:
        _current.pop()
    if code == _running["code"]:
        return ""
    return _reason(_sorted_out(_read_rules(_running["code"])), _sorted_out(_read_rules(code)), obj.ns)


def _made(part, name, space):
    """What a def or class gives, without what its @ lines do."""
    kept, there = part.decorator_list, space.get(part.name)
    part.decorator_list = []
    try:
        exec(compile(_ast.Module([part], []), name, "exec"), space)
        return space[part.name]
    finally:
        part.decorator_list = kept
        if there is None:
            space.pop(part.name, None)
        else:
            space[part.name] = there


def _exchange(old, new, everything):
    """The old function does what the new one does: whoever knows it needs no other."""
    old.__code__ = new.__code__
    if everything:
        old.__defaults__, old.__kwdefaults__, old.__doc__ = new.__defaults__, new.__kwdefaults__, new.__doc__


def _codes_of(tree, name):
    """The code of all functions of the rules, without running anything."""
    return {one.co_name: one for one in compile(tree, name, "exec").co_consts if isinstance(one, types.CodeType)}


def _change_rules(space, code):
    old, parts = _sorted_out(_read_rules(_running["code"])), _read_rules(code)
    new, known = _sorted_out(parts), [_ast.dump(p) for p in old[2]]
    for tree, name in parts:
        _change_part(space, old, new, known, tree, name)
    frames = _owner().every_frame
    for gone in set(old[0]) - set(new[0]):
        there = space.pop(gone, None)
        if there in frames:
            frames.remove(there)


def _change_part(space, old, new, known, tree, name):
    codes = _codes_of(tree, name)
    for part in tree.body:                  # In their order
        if part in new[2]:
            if _ast.dump(part) not in known:
                exec(compile(_ast.Module([part], []), name, "exec"), space)
        elif isinstance(part, _ast.Assign) and new[1].get(tuple(getattr(t, "id", "") for t in part.targets)) is part:
            before = old[1].get(tuple(t.id for t in part.targets))
            if before is None or not _same(before, part):
                exec(compile(_ast.Module([part], []), name, "exec"), space)
        elif isinstance(part, (*_FUNCTIONS, _ast.ClassDef)):
            before, there = old[0].get(part.name), space.get(part.name)
            if before is None:
                exec(compile(_ast.Module([part], []), name, "exec"), space)
            elif isinstance(part, _ast.ClassDef):
                if not _same(before, part):
                    for key, value in vars(_made(part, name, space)).items():
                        if isinstance(value, types.FunctionType) and isinstance(vars(there).get(key), types.FunctionType):
                            _exchange(vars(there)[key], value, True)
                        elif key not in ("__dict__", "__weakref__"):
                            setattr(there, key, value)
            elif not _same(before, part):
                _exchange(there, _made(part, name, space), True)
            elif isinstance(there, types.FunctionType) and not there.__code__.co_freevars and there.__code__.co_name == part.name:
                there.__code__ = codes.get(part.name, there.__code__)          # It may be in another line now


@api
def live_change(iid, code):
    global _names
    obj = _objects[iid]
    _found.clear()
    _names = None
    _meshes.clear()
    for thing in _things.values():
        if not isinstance(thing, Panel):
            thing.refresh()
    for player in {id(p): p for p in (lapix.player, *_walkers.values()) if p}.values():
        player._boxes, player._cells, player._round = {}, {}, {}
    if code != _running["code"]:
        obj.guard(lambda: _change_rules(obj.ns, code))
        _running["code"] = code
    return ""


@api
def live_keep(iid, _):
    import json
    player = lapix.player
    return json.dumps({"level": lapix.level, **({"at": player.position, "looking": player.heading} if player else {})})


@api
def live_resume(iid, kept):
    """After a new start, and after what the rules do then: the player stands where they stood."""
    import json
    kept = json.loads(kept)

    def back():
        if kept["level"] not in _firsts:
            return
        if kept["level"] != lapix.level:
            _go_to(kept["level"], kept.get("at"), kept.get("looking"))
        elif lapix.player and "at" in kept:
            lapix.player.position, lapix.player.heading = kept["at"], kept["looking"]
            lapix.player._show()
    _objects[iid].starting.append(back)
    return ""

"""The application: game.lapix holds its name, its window, and its frames in their order, with the events and transitions of each.
The editor's storyboard and properties change it, and the script that makes the game opens it:

    game = open_game("game.lapix")
    game.run()

The file is JSON. "frames": [{"file": "levels/start.frame3d", "title": "Start", "events": ["levels/start.events"], "fade in": 0.5, "fade out": 0.5}]. Events
of a frame only happen there, those in "events" of the application in all frames."""
import json
import os
import re
import sys

FRAME = {"title": "", "events": [], "fade in": 0, "fade out": 0, "password": "", "global events": True}
WHOLE = {"name": "Game", "window": [960, 540], "look": "plain", "full screen": False, "events": [], "frames": [],
         "icon": "", "author": "", "copyright": "", "title bar": True, "resizable": True, "maximized": False, "score": 0, "lives": 3, "keys": {}, "keys of others": {}, "frame rate": 0, "values": {}}
START = "LAPIX_FRAME"                                        # The frame that the editor plays alone


def complete(data):
    if not isinstance(data, dict) or not isinstance(data.get("frames", []), list):
        raise ValueError("this isn't an application")
    made = {**json.loads(json.dumps(WHOLE)), **data}
    made["frames"] = [{"file": "", **json.loads(json.dumps(FRAME)), **frame} for frame in made["frames"]]
    for frame in made["frames"]:
        if not str(frame.get("file", "")).endswith(".frame3d"):
            raise ValueError("%r isn't a frame: they end in .frame3d" % frame.get("file"))
        frame["title"] = frame["title"] or name_of(frame["file"])
    if len({name_of(frame["file"]) for frame in made["frames"]}) != len(made["frames"]):
        raise ValueError("two frames have the same file name")
    return made


def load(path):
    with open(path, encoding="utf-8") as file:
        return complete(json.load(file))


def text(data):
    """One frame in a line, so that git shows what changed."""
    data, line = complete(data), lambda value: json.dumps(value, ensure_ascii=False)
    rows = [" %s: %s" % (line(key), line(value)) for key, value in data.items() if key not in ("frames", "format") and (key in ("name", "window") or value != WHOLE.get(key))]
    frames = ["  " + line({key: value for key, value in frame.items() if value != FRAME.get(key) and not (key == "title" and value == name_of(frame["file"]))}) for frame in data["frames"]]
    return '{\n "format": 1,\n%s\n}\n' % ",\n".join([*rows, ' "frames": [\n%s\n ]' % ",\n".join(frames) if frames else ' "frames": []'])


def name_of(path):
    return os.path.splitext(os.path.basename(path))[0]


TRANSITIONS = '''"""How the frames begin and end: from game.lapix."""
import lapix
transitions = %r


def go_through(level, at=None, looking=None, fade=0, plain=getattr(lapix.go_to, "plain", lapix.go_to)):
    away = transitions.get(lapix.level, (0, 0))[1]
    if fade or not away:
        return plain(level, at, looking, fade)
    if not go_through.busy:
        def there():
            go_through.busy = False
            plain(level, at, looking)
        go_through.busy = True
        lapix.fade(1, away, then=there)


go_through.plain, go_through.busy, lapix.go_to = getattr(lapix.go_to, "plain", lapix.go_to), False, go_through


def begin_frame():
    slow = transitions.get(lapix.level, (0, 0))[0]
    lapix.fade(1 if slow else 0, 0, then=(lambda: lapix.fade(0, slow)) if slow else None)


for level in transitions:
    lapix.on_enter(level)(begin_frame)
'''


def open_game(path="game.lapix"):
    """The game of an application file, which the editor makes: its frames, their events, and what is between them. More can be added to it:
    game.worlds[0] is the World of the first frame."""
    from .game import Game
    script = sys._getframe(1).f_globals.get("__file__")
    whole = path if os.path.isabs(path) else os.path.join(os.path.dirname(os.path.abspath(script)) if script else ".", path)
    data = load(whole)
    if not data["frames"]:
        raise ValueError("%s has no frame yet" % path)
    game = Game(data["name"], *data["window"], folder=os.path.dirname(os.path.abspath(whole)), ps1=data["look"] == "ps1", _depth=2)
    frames, first = data["frames"], os.environ.get(START)
    game.order = [name_of(frame["file"]) for frame in frames]
    if first in game.order:                                  # Played alone: the game begins with it
        frames = sorted(frames, key=lambda frame: name_of(frame["file"]) != first)
    worlds = [game.open_frame(frame["file"]) for frame in frames]
    game.passwords = {frame["password"]: name_of(frame["file"]) for frame in frames if frame["password"]}
    game.window_is = [word for word, on in (("fixed", not data["resizable"]), ("maximized", data["maximized"]), ("bare", not data["title bar"])) if on]
    if data["icon"]:
        game.icon = data["icon"]
        game.add_files(data["icon"])
    if data["author"] or data["copyright"]:
        game.companions["about.txt"] = ("\n".join(filter(None, (data["name"], data["author"], data["copyright"]))) + "\n").encode()
    game.keys = {way: key for way, key in data["keys"].items() if key}
    first_values = ["import lapix", *("%s = %r" % one for one in data["values"].items()), "lapix.players[1].score, lapix.players[1].lives = %r, %r" % (data["score"], data["lives"])]
    first_values += ["lapix.set_player_key(%r, %r, %d)" % (way, key, int(player)) for player, keys in data["keys of others"].items() for way, key in keys.items() if key]
    if data["frame rate"]:
        first_values.append("lapix.frame_rate(%r)" % data["frame rate"])
    if data["values"] or data["score"] or data["lives"] != 3 or len(first_values) > 2 + len(data["values"]):
        worlds[0].add_python("Values", "\n".join(first_values) + "\n")
        game.values.update(dict.fromkeys(data["values"]))
    if any(frame["fade in"] or frame["fade out"] for frame in frames):
        worlds[0].add_python("Transitions", TRANSITIONS % {name_of(frame["file"]): (frame["fade in"], frame["fade out"]) for frame in frames})
    from . import events
    everywhere = [name_of(frame["file"]) for frame in frames if frame["global events"]]
    for file in data["events"]:
        events.add(worlds[0], file, None if len(everywhere) == len(frames) else everywhere)
    for world, name, file in game.behaviours:
        events.add(world, file, world.frame.name, name)
    for frame, world in zip(frames, worlds):
        for file in frame["events"]:
            events.add(world, file, name_of(frame["file"]))
    game.frame.add_fullscreen(at_start=bool(data["full screen"]))
    return game


# --- For the editor ------------------------------------------------------------------

def file_name(title, taken):
    """A name for a new frame's file that none has yet."""
    plain = re.sub(r"[^\w-]+", "_", title.strip()).strip("_").lower() or "frame"
    made, number = plain, 2
    while made in taken:
        made, number = "%s_%d" % (plain, number), number + 1
    return made

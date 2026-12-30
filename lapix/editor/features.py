"""The list of everything a game can do, for the Code page: taken from the library itself, so it can't fall behind.

A feature is {"group", "name", "signature", "kind", "doc", "insert", "owner", "rules", "words"}. insert is what Monaco calls a snippet, with
${1:places} to fill in. owner says what it belongs to: a class, whose objects the page then offers. rules: for code inside the game."""
import functools
import inspect
import re

from . import code

# (class, title, example of what it is used on)
GAME_GROUPS = [("Game", "The game", "game"), ("World", "Making the world", "world"), ("Camera", "The camera", "camera"), ("Frame", "The frame", "game.frame")]
RULES_GROUPS = [("lapix", "In the rules: general", "lapix"), ("Things", "In the rules: objects", "thing"), ("Player", "In the rules: the player", "lapix.player"),
                ("_Mouse", "In the rules: mouse", "lapix.mouse"), ("_Pad", "In the rules: gamepads", "lapix.pad"), ("_Sound", "In the rules: sounds", 'lapix.sounds["name"]'), ("_Sounds", "In the rules: sounds", "lapix.sounds")]

# What the library doesn't say about itself, or says too shortly. "name" goes for every class, "Class.name" for one
DOCS = {
    "lapix.players": "Scores and lives: lapix.players[1].score, .lives and .name. .ignored = True: the keys of movements do nothing.",
    "lapix.each_one": "The object that a loop for each one of the events is at.",
    "lapix.level": "The name of the level where the player is.",
    "Game.frame": "What the World is made in: World(game.frame).",
    "lapix.translate": "Your function that gets every text before it is drawn, and returns what is drawn. For games in several languages.",
    "Things.x": "Where it is, to the right.",
    "Things.y": "Where it is, upwards.",
    "_Mouse.x": "Where the mouse is, from the left.",
    "_Mouse.y": "Where the mouse is, from the top.",
    "Player.speed": "How fast it walks, in units per second.",
    "Player.run": "Its speed while shift is held, or None.",
    "Player.pad_turning": "Degrees a second when the right stick is all the way: to the side, up and down. A minus turns it around.",
    "Player.pad_jump": "The button of a gamepad for jumping, or None.",
    "Player.pad_run": "The button of a gamepad that switches running on and off, or None.",
    "Player.pad_sink": "The button of a gamepad that goes down while flying, or None.",
    "Player.jump": "How fast it goes up when it jumps. 0: it can't jump.",
    "Player.gravity": "How much faster it falls each second.",
    "Player.height": "How high its eyes are.",
    "Player.step": "How high a step it still walks up.",
    "Player.turning": "Degrees for each pixel of the mouse.",
    "Player.keys": "The keys for forward, back, left, right and jump.",
    "Player.flying": "True: through walls and up into the air, for looking at a level.",
    "Player.frozen": "True stops walking and looking, for a conversation or a menu.",
    "Player.escapes": "Whether Escape lets go of the mouse. A menu does that by itself.",
    "Player.walked": "How far it has walked, for footsteps.",
    "Player.falling": "How fast it falls now.",
    "Player.standing_on": "What it stands on, or None.",
    "Player.solid": "The names of what it walks on and bumps into.",
    "Player.camera": "The name of its camera.",
    "Player.bodies": "People and animals it can't walk through: {name: (half the width, height)}.",
    "_Sounds.resume": "Goes on after pause().",
    "_Sounds.is_playing": "Whether a channel plays something now.",
    "colour": "A colour, each part from 0 to 255.", "pause": "Stops the game until a key is pressed.", "number": "A text as a number.", "Game.add_sound": "A sound file. Gives a sound: .play()",
    "World.add_sphere": "A ball. detail: how round it is.", "x": "Where it is, from the left.", "y": "Where it is, from the top.", "create": "Makes a new one. near: x and y count from another object.",
    "destroy": "Removes it.", "set_gravity": "How strongly it falls. For platform movements.", "push": "Physics: a sudden push. How strong, and its direction in degrees.",
    "spin": "Physics: makes it turn at once.", "lapix.objects": "Every object of a name: lapix.objects[\"Coin\"]. Loop over it, or use it like a single one.",
    "lapix.sounds": "lapix.sounds[\"name\"].play()", "lapix.mouse": ".x .y .left .right", "lapix.player": "The one who walks, after first_person().", "lapix.key_down": "While a key is held down.",
    "lapix.every_frame": "@lapix.every_frame above a function: it runs on every tick, usually 60 times a second.",
    "lapix.at_start": "@lapix.at_start above a function: it runs once, when the frame starts.", "lapix.time": "Seconds since the game started.", "lapix.frame_size": "(width, height)",
    "lapix.text": "Words from add_textbox(): lapix.text(\"Talk\").say(\"Hello!\")", "lapix.menu": "A menu from add_menu(): .title, .rows, .open() and .close().",
    "lapix.settings": "What the player chose, kept until the next time: lapix.settings(\"My game\", music=5)",
    "lapix.panel": "A picture in front of the 3D world: lapix.panel(\"Message\").picture = \"text/2.png\"",
    "lapix.pad": "All gamepads together, for one player: lapix.pad.left is the left stick, lapix.pad.down(\"a\") a button.", "lapix.pads": "The gamepads that are plugged in, for several players.",
    "lapix.materials": "lapix.materials[\"Water\"].speed = 2 changes a value of the shader that the game gave a material.", "lapix.shared": "A dict that all frames share, for things to remember.",
    "Things.scale": "1 is normal.", "exists": "False when it was destroyed.", "visible": "Change it to show or hide.", "Things.text": "What a String shows. Change it to show something else.",
    "Things.name": "The name of the object.", "Things.move_to": "Puts it somewhere in the world.", "Things.distance_to": "How far it is from another object.",
    "Things.touches": "Whether the boxes around two objects overlap.", "z": "Where it is, away from the camera.", "pitch": "Nodding, in degrees.", "yaw": "Turning, in degrees.",
    "roll": "Tilting, in degrees.", "gliding": "While glide_to() or follow_path() moves it.", "on_ground": "Whether it stands on something.", "pace": "How fast it walks now.",
    "_Mouse.left": "Whether the left button is held.", "_Mouse.right": "Whether the right button is held.", "_Sound.stop": "Stops this sound.",
}
# Other words people look for: a pattern for the feature's owner.name, and those words
ALSO = [
    (r"\.visible|\.paint$", "opacity invisible fade ghost hide show"), (r"\.ray$|add_body|\.push$|\.velocity", "fire gun shoot bullet projectile throw"),
    (r"touch|\.hit$|let_collide", "collision collide bump overlap"), (r"first_person|gravity|\.jump$", "jump jumping walk fall"), (r"open_frame", "level scene room stage map"),
    (r"^_Pad|\.pads?$|pad_", "gamepad controller joystick xbox input button press controls"), (r"^\.(saves?|load|forget)$", "savegame store progress checkpoint"), (r"play$|Sound|sound", "music noise effect audio"), (r"destroy", "delete remove kill"),
    (r"create", "spawn make new instance clone"), (r"\.time$|every_frame", "timer time delay wait seconds countdown"), (r"key_|any_key|typed", "input button press controls keyboard"), (r"[Mm]ouse", "click cursor pointer input"), (r"[Cc]amera|look_at|\.view$", "camera view follow pan zoom"),
    (r"\.scale$", "size grow shrink zoom bigger"), (r"(?<![a-z])(yaw|pitch|roll|rotation|spin|face)$", "rotate rotation turn angle"), (r"\.quit$", "exit close end"), (r"halt|frozen|pause", "stop freeze"), (r"fullscreen", "full screen maximize"), (r"text|\.menu$|add_menu|panel", "write message words show label hud score"),
    (r"move_to|\.[xyz]$|\.position", "position move teleport location coordinates"), (r"velocity|\.speed", "fast slow movement"), (r"add_material|picture", "texture colour image"), (r"terrain|ground", "map level landscape hills floor"), (r"particles|burst|emit", "fire smoke rain snow sparks explosion"),
    (r"add_material|materials", "shader effect glow wgsl fx"), (r"path|glide", "patrol route waypoints move"), (r"add_python", "script rules"), (r"attach", "hold carry hand hang"), (r"add_light|add_sun", "lamp torch sun")]
QUOTED = {"name": "name", "key": "space", "path": "file", "words": "words", "text": "text", "material": "material", "picture": "file.png", "button": "a"}
HIDDEN = {"pack", "describe", "write", "LapixError", "Thing3D", "Panel"}


def _snippet(parts):
    """What is filled in, one place after the other."""
    return "(%s)" % ", ".join("${%d:%s}" % (n, re.sub(r"([$}\\])", r"\\\1", part)) for n, part in enumerate(parts, 2))      # 1 is what it is used on


def _needed(thing):
    """Examples for what a function can't do without."""
    given = [one for one in inspect.signature(thing).parameters.values() if one.name not in ("self", "cls") and one.default is one.empty and one.kind != one.VAR_KEYWORD]
    return ['"%s"' % QUOTED[one.name] if one.name in QUOTED else one.name for one in given]


def _doc(owner, name, text):
    return DOCS.get("%s.%s" % (owner, name)) or code._first_line(text) or DOCS.get(name, "")


def _entry(group, owner, name, signature, kind, doc, insert, rules=False, example=None):
    full = "%s.%s" % (owner or "", name)
    return {"group": group, "owner": owner, "name": name, "signature": re.sub(r", _\w+=[^,)]+", "", signature), "kind": kind, "doc": doc, "insert": insert, "rules": rules, "example": example,
            "words": " ".join(words for pattern, words in ALSO if re.search(pattern, full))}


def _of_class(owner, title, example):
    """What the script that makes a game can do with one of the library's classes."""
    cls = code.library()[1][owner]
    for name, thing in inspect.getmembers_static(cls):
        if name.startswith("_") or name in HIDDEN or not (callable(thing) or isinstance(thing, property)):
            continue
        plain = isinstance(thing, property)
        yield _entry(title, owner, name, "" if plain else code._signature(thing), "making", _doc(owner, name, thing.__doc__), name + ("" if plain else _snippet(_needed(thing))), example=example)


def _general():
    for name, (kind, signature, doc) in code.library()[0].items():
        if name in ("Game", "World", "picture"):
            thing = getattr(__import__("lapix"), name)
            yield _entry("Beginning a game", "", name, signature, "making", DOCS.get(name) or doc, name + _snippet(_needed(thing)))


def _rules():
    for owner, title, example in RULES_GROUPS:
        for name, (kind, signature, doc) in code.rules_classes()[owner].items():
            if name in HIDDEN:
                continue
            needed = [part.split("=")[0].split(":")[0].strip() for part in re.split(r",\s*(?![^(\[]*[)\]])", signature.strip("()")) if part and "=" not in part and not part.startswith("**")] if kind != "property" else []
            needed = ['"%s"' % QUOTED[n] if n in QUOTED else n.strip("*") for n in needed]
            text = _doc(owner, name, doc)
            insert = name + (_snippet(needed) if kind != "property" else "")
            if name in ("every_frame", "at_start"):
                insert, signature = "@lapix.%s\ndef ${2:%s}():\n    ${0:pass}\n" % (name, "update" if name == "every_frame" else "begin"), ""
            elif owner == "lapix":
                insert = "lapix." + insert + {"objects": '["${2:Name}"]', "sounds": '["${2:name}"].play()'}.get(name, "")
            elif owner in ("_Mouse", "_Pad", "Player", "_Sounds"):
                insert = example + "." + insert
            elif owner == "_Sound":
                insert = 'lapix.sounds["${1:name}"].' + insert
            yield _entry(title, owner if owner == "Things" else "", name, signature, "value" if kind == "property" else "function", text, insert, True, example)


@functools.lru_cache(None)
def features():
    return [*_general(), *(one for group in GAME_GROUPS for one in _of_class(*group)), *_rules()]


def around(editor, text, line):
    """What the list has to know about the code: whether this line runs inside the game, and which names stand for what."""
    lines, project = text.split("\n"), code.Project(editor)
    line = min(max(line, 0), len(lines) - 1)
    rules = code._in_rules(lines, line) or (any(map(code.RULES_IMPORT.match, lines)) and not re.search(r"^\s*from lapix import .*(\*|\bGame\b)", text, re.M))
    names, types = {}, code._Types(project, lines, line, rules)
    for name in dict.fromkeys(re.findall(r"\b([A-Za-z_]\w*)\s*(?==[^=]|,[\w\s,]*=[^=]|\s+in\b)", text)):
        made = types.name(name)
        if made and (made in code.rules_classes()) == rules and made != "lapix":
            names.setdefault({"Thing3D": "Things"}.get(made, made), []).append(name)
    return {"rules": rules, "names": names, "objects": dict(sorted(project.objects.items()))}


# --- In a terminal -----------------------------------------------------------

def find(words, rules=None, tests=False):
    """The features that all the words fit, the best first. rules: only those for inside (True) or outside (False) the game."""
    words, good = [w for w in re.split(r"[\s.()_]+", words.lower()) if w], []
    for one in features() + (playing() if tests and rules is None else []):
        if rules is not None and one["rules"] != rules:
            continue
        name, rest, points = one["name"].replace("_", " ").lower(), " ".join((one["group"], one["doc"], one["words"])).lower(), 0
        for word in words:
            at = 40 if name == word else 25 if word in name.split() else 12 if word in name else 6 if re.search(r"\b" + re.escape(word), rest) else 0
            if not at:
                break
            points += at
        else:
            good.append((points, one))
    return [one for _, one in sorted(good, key=lambda pair: -pair[0])] if words else [one for _, one in good]


def playing():
    """What a playtest can use: the words of lapix/play.py."""
    from .. import play
    found = []
    for name in play.WORDS:
        doc = code._first_line(getattr(play.Player, name).__doc__)
        found.append({"group": "In TEST.py, for lapix play", "owner": "", "name": name, "signature": code._signature(getattr(play.Player, name)), "kind": "test", "doc": doc,
                      "insert": name + code._signature(getattr(play.Player, name)), "rules": None, "example": "", "words": "playtest test keys keyboard " + name})
    return found


def plain(one):
    """What a feature looks like in code, without the marks for the editor."""
    text = re.sub(r"\$\{\d+:((?:[^}\\]|\\.)*)\}", lambda m: re.sub(r"\\(.)", r"\1", m[1]), one["insert"])
    on = one["example"] or "thing"
    return ("%s." % on if one["owner"] and not text.startswith("@") else "") + text


def listing(words, limit=40, **how):
    """The same as text."""
    good, lines, group = find(words, tests=bool(words), **how), [], None
    for one in good[:limit]:
        if one["group"] != group:
            group = one["group"]
            lines.append(group)
        lines.append("  %-9s %s%s" % (one["kind"], plain(one).replace("\n", "\n            ").rstrip(), "   # " + one["doc"] if one["doc"] and not one["insert"].startswith("@") else ""))
        if one["signature"] not in ("", "()") and "=" in one["signature"] and one["kind"] != "test":
            lines.append("            %s%s" % (one["name"], one["signature"]))
    if len(good) > limit:
        lines.append("%d more: add a word or --all" % (len(good) - limit))
    return "\n".join(lines) or "Nothing found. Try another word, or  lapix features  for everything"

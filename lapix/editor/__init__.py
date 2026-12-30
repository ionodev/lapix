"""The editors: a small web server for this computer only, whose pages open in the browser."""
import fnmatch
import hashlib
import base64
import http.server
import io
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import urllib.parse
import webbrowser

from .. import assets, build, check, debug, events, frame3d, models, monaco, project, pythons, starter, system, window
from . import code, features, references

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
MODELS = (".ply", ".obj", ".b3d")
PICTURES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tga", ".webp")
SOUNDS = (".wav", ".ogg")
LEFT_OUT = ("export", "reports", "backups", "__pycache__", "node_modules")
DRAWN = (".png", ".jpg", ".jpeg", ".bmp")                                      # Pictures that can be changed here
PROJECT = "game.lapix"
PAGES = {".frame3d": "frame3d.html", ".events": "events.html", **dict.fromkeys(DRAWN, "pictures.html"), **dict.fromkeys(code.TEXTS, "code.html")}


def game_folder(path):
    """The folder of the game that a file belongs to: the nearest one with a Python file in it."""
    start = here = os.path.dirname(os.path.abspath(path))
    for _ in range(4):
        if any(name.endswith(".py") for name in os.listdir(here)):
            return here
        here = os.path.dirname(here)
    return start


class Editor:
    """What the pages can ask for. Everything stays inside the game's folder."""

    def __init__(self, folder=None):
        self.key = secrets.token_urlsafe(16)
        self.enter(folder)

    def enter(self, folder):
        """Another game. None: no game yet, and the page asks for one."""
        self.folder = folder and os.path.realpath(folder)
        self.program, self.lines, self.lock = None, [], threading.Lock()
        self.making, self.make_again, self.trouble = None, False, ""
        self.count, self.debugging, self.asked, self.answers, self.answered = 0, False, 0, {}, threading.Condition()

    def path(self, name):
        if not self.folder:
            raise ValueError("no game is open")
        whole = os.path.realpath(os.path.join(self.folder, name))
        if os.path.commonpath([whole, self.folder]) != self.folder:
            raise ValueError("%s is outside the game's folder" % name)
        return whole

    def files(self):
        found = {"frames": [], "events": [], "models": [], "pictures": [], "sounds": [], "scripts": [], "texts": [], "fonts": []}
        for here, folders, names in os.walk(self.folder):
            folders[:] = sorted(f for f in folders if not f.startswith(".") and f not in LEFT_OUT)
            if os.path.relpath(here, self.folder).count(os.sep) > 4:
                folders[:] = []
            for name in sorted(names):
                end = os.path.splitext(name)[1].lower()
                kind = ("frames" if end == ".frame3d" else "events" if end == ".events" else "sounds" if end in SOUNDS else "models" if end in MODELS else "pictures" if end in PICTURES else "scripts" if end == ".py" else "fonts" if end in (".ttf", ".otf") else "texts" if end in code.TEXTS else None)
                if kind and len(found[kind]) < 3000:
                    found[kind].append(os.path.relpath(os.path.join(here, name), self.folder).replace(os.sep, "/"))
        return found

    def changed(self, name):
        try:
            return str(os.stat(self.path(name)).st_mtime_ns)
        except FileNotFoundError:
            return ""

    # -- Which game: the start page
    def get_start(self):
        """The games that were open last, and whether everything is there that has to be downloaded once."""
        games = [{"path": path, "name": os.path.basename(path)} for path in _recent() if os.path.isdir(path)]
        return {"open": bool(self.folder), "games": games, "place": os.path.join(os.path.expanduser("~"), "Lapix"), "home": os.path.expanduser("~")}

    def get_folders(self, path):
        """What is in a folder of this computer, to choose a game."""
        path = os.path.abspath(os.path.expanduser(path))
        found = []
        with os.scandir(path) as all_:
            for one in all_:
                try:
                    if one.is_dir() and not one.name.startswith("."):
                        found.append({"name": one.name, "path": one.path, "game": _is_game(one.path)})
                except OSError:
                    continue
        return {"path": path, "above": os.path.dirname(path), "game": _is_game(path), "folders": sorted(found, key=lambda f: (not f["game"], f["name"].lower()))}

    def do_open_game(self, folder):
        if not os.path.isdir(folder):
            raise ValueError("%s isn't there" % folder)
        self.do_stop()
        self.enter(folder)
        _remember(self.folder)
        return {}

    def do_new_game(self, folder, events=False, ps1=False):
        folder = os.path.abspath(os.path.expanduser(folder))
        if os.path.isdir(folder) and os.listdir(folder):
            raise ValueError("%s isn't empty" % folder)
        starter.make(folder, events, ps1)
        return self.do_open_game(folder)

    def do_show_folder(self, folder=""):
        """In the computer's own file manager."""
        system.show(self.path(folder))
        return {}

    def do_fetch(self, what):
        """Downloads what the program needs once: "monaco" for the code, "python" for games in the browser."""
        {"monaco": monaco.fetch, "python": pythons.fetch}[what]()
        return {}

    # -- What pages ask for: get_... and do_..., with their words as arguments
    def get_files(self):
        found, hidden = self.files(), self.hidden()
        found["models"] = [path for path in found["models"] if not any(fnmatch.fnmatchcase(path, one) for one in hidden)]
        return {**found, "name": os.path.basename(self.folder)}

    # -- What somebody prefers: kept for all games
    PREFERENCES = {"backups": 3, "undo": 200, "sort": "order", "icons": "large", "application opens": "story", "frame opens": "frame", "object opens": "edit", "events_view": "grid", "event zoom": 100}

    def get_preferences(self):
        try:
            with open(PREFER, encoding="utf-8") as file:
                return {**self.PREFERENCES, **json.load(file)}
        except (OSError, ValueError):
            return dict(self.PREFERENCES)

    def do_prefer(self, **given):
        kept = {**self.get_preferences(), **given}
        os.makedirs(os.path.dirname(PREFER), exist_ok=True)
        build.replace(PREFER, json.dumps({key: value for key, value in kept.items() if value is not None}, ensure_ascii=False, indent=1).encode())
        return {}

    def _back_up(self, path):
        """Copies of what is overwritten: backups/start.frame3d.1 is the newest."""
        many = int(self.get_preferences()["backups"] or 0)
        if not many or not os.path.isfile(path):
            return
        name = os.path.join(self.folder, "backups", os.path.relpath(path, self.folder))
        os.makedirs(os.path.dirname(name), exist_ok=True)
        for number in range(many - 1, 0, -1):
            if os.path.isfile("%s.%d" % (name, number)):
                os.replace("%s.%d" % (name, number), "%s.%d" % (name, number + 1))
        shutil.copyfile(path, name + ".1")

    def get_find_all(self, words):
        """Everywhere that has these words: names of objects, events in their sentences, and code. [{"file", "line", "where", "text"}]"""
        words, found = words.lower().strip(), []
        if not words:
            return []
        files = self.files()
        for path in files["frames"]:
            try:
                with open(self.path(path), encoding="utf-8") as file:
                    for name, one in (json.load(file).get("objects") or {}).items():
                        if words in name.lower() or any(words in str(value).lower() for value in (one.get("values") or {})):
                            found.append({"file": path, "line": 0, "where": "Object", "text": name})
            except (OSError, ValueError, AttributeError):
                continue
        for path in files["events"]:
            try:
                data = events.load(self.path(path))
            except (events.EventError, OSError):
                continue
            for number, event, _ in events.numbered(data["events"]):
                said = [event.get("group", ""), event.get("note", "")]
                for key, known, word in (("if", events.CONDITIONS, "is"), ("do", events.ACTIONS, "do")):
                    for one in event.get(key, ()):
                        if one.get(word) in known:
                            said.append(re.sub(r"\{(\w+)\}", lambda part, one=one: str(one.get(part[1], "")), known[one[word]][1]))
                said = [one for one in said if words in one.lower()]
                if said:
                    found.append({"file": path, "line": number, "where": "Event %d" % number, "text": said[0]})
        return (found + [{"file": one["file"], "line": one["line"], "where": "Line %d" % one["line"], "text": one["text"]} for one in code.search(self, words)])[:300]

    # -- The application and its frames: see lapix/project.py
    def get_project(self):
        """The application with its frames, and what is in each of them. Of a game without game.lapix: what its levels say. {"made": False} then."""
        made = os.path.isfile(self.path(PROJECT))
        files, lists = self.files(), {}
        if made:
            data = project.load(self.path(PROJECT))
        else:
            scripts = code.Project(self).scripts()
            in_order = [path for text in scripts.values() for path in re.findall(r"open_frame\(\s*[\"']([^\"']+)[\"']", text)]
            frames = [path for path in dict.fromkeys([*in_order, *files["frames"]]) if path in files["frames"]]
            data = {**project.WHOLE, "name": os.path.basename(self.folder), "frames": [{**project.FRAME, "file": path, "title": project.name_of(path)} for path in frames], "events": files["events"]}
        for frame in data["frames"]:
            try:
                with open(self.path(frame["file"]), encoding="utf-8") as opened:
                    lists[frame["file"]] = [{"name": name, "kind": one.get("kind", "box")} for name, one in (json.load(opened).get("objects") or {}).items() if not one.get("fixed")]
            except (OSError, ValueError, AttributeError):
                lists[frame["file"]] = []
        taken = {path for frame in data["frames"] for path in (frame["file"], *frame["events"])} | set(data["events"])
        return {"made": made, "data": data, "changed": self.changed(PROJECT), "objects": lists, "loose": [path for path in [*files["frames"], *files["events"]] if path not in taken]}

    def do_save_project(self, data, changed=None):
        if changed is not None and self.changed(PROJECT) != changed:
            return {"conflict": True}
        build.replace(self.path(PROJECT), project.text(data).encode())
        return {"changed": self.changed(PROJECT)}

    def do_new_frame(self, title, like=""):
        """A frame with an event list of its own, at the end. like: the file of a frame to copy."""
        data = project.load(self.path(PROJECT))
        old = next((frame for frame in data["frames"] if frame["file"] == like), None)
        name = project.file_name(title, {project.name_of(path) for kind in ("frames", "events") for path in self.files()[kind]})
        os.makedirs(self.path("levels"), exist_ok=True)
        made = {**(old or project.FRAME), "title": title, "file": "levels/%s.frame3d" % name, "events": []}
        if old:
            shutil.copyfile(self.path(old["file"]), self.path(made["file"]))
        else:
            with open(self.path(made["file"]), "x", encoding="utf-8") as file:
                file.write(frame3d.text(frame3d.new()))
        for number, path in enumerate(old["events"] if old else [""]):
            to = "levels/%s%s.events" % (name, "_%d" % (number + 1) if number else "")
            with open(self.path(to), "x", encoding="utf-8") as file:
                file.write(events.text(events.load(self.path(path)) if path else events.new()))
            made["events"].append(to)
        data["frames"].insert(data["frames"].index(old) + 1 if old else len(data["frames"]), made)
        build.replace(self.path(PROJECT), project.text(data).encode())
        return {"file": made["file"]}

    def _small(self, file):
        return os.path.join(system.CACHE, "frames", hashlib.sha256(self.path(file).encode()).hexdigest()[:20] + ".jpg")

    def do_small_picture(self, file, picture):
        """What a frame looks like, for the storyboard: a JPEG in base64."""
        self.level(file)
        os.makedirs(os.path.dirname(self._small(file)), exist_ok=True)
        build.replace(self._small(file), base64.b64decode(picture.split(",", 1)[-1]))
        return {}

    def get_small_picture(self, file):
        self.level(file)
        try:
            with open(self._small(file), "rb") as opened:
                return {"picture": "data:image/jpeg;base64," + base64.b64encode(opened.read()).decode()}
        except OSError:
            return {"picture": ""}

    def do_check_expression(self, words, data, kind="number", file=""):
        """What is wrong with a calculation in this event list, or "". kind: "words" for a text with calculations in {}."""
        try:
            one = events.Event(self._rules(data, file), 0, [take for _, event, _ in events.numbered(data["events"]) for take in event.get("takes", ())])
            one.words(words) if kind == "words" else one.number_(words)
        except (events.EventError, IndexError, AttributeError) as problem:
            return {"problem": problem.args[0]}
        return {"problem": ""}

    def hidden(self):
        """What library.json calls no business of people: scenery that a script makes, and so on."""
        if not os.path.exists(self.path("library.json")):
            return []
        with open(self.path("library.json"), encoding="utf-8") as file:
            return json.load(file).get("hidden", [])

    def get_frame(self, file):
        self.level(file)
        return {"data": frame3d.load(self.path(file)), "changed": self.changed(file), "kinds": frame3d.KINDS, "painted": frame3d.PAINTED, "solid": frame3d.SOLID, "material": frame3d.MATERIAL, **self.files()}

    def get_events(self, file):
        """An event list, what can be chosen in it, and the names of everything in the game."""
        if not file.endswith(".events"):
            raise ValueError("%s isn't an event list: they end in .events" % file)
        kinds = lambda known: {kind: {"group": group, "words": words, "fields": {name: {"kind": what, "usual": usual} for name, (what, usual) in fields.items()}} for kind, (group, words, fields) in known.items()}
        return {"data": events.load(self.path(file)), "changed": self.changed(file), "conditions": kinds(events.CONDITIONS), "actions": kinds(events.ACTIONS), "keys": sorted(check.keys()), "pad": list(check.pad_buttons()),
                "ways": list(events.WAYS), "compare": list(events.OPERATORS), "parts": events.PARTS, "axes": events.AXES, "joints": events.JOINTS, "control_ways": events.CONTROL_WAYS, "movements": frame3d.MOVEMENTS, "functions": list(events.FUNCTIONS), "shared": self._shared(file), **self.names(self._frame_of(file))}

    def _frame_of(self, file):
        """The frame that an event list belongs to, or None."""
        if not os.path.isfile(self.path(PROJECT)):
            return None
        return next((frame["file"] for frame in project.load(self.path(PROJECT))["frames"] if file in frame["events"]), None)

    def _shared(self, file=""):
        """The global values of the other event lists."""
        try:
            return events.values_of(self.folder, file)
        except (ValueError, OSError):
            return {}

    def names(self, only=None):
        """{"things": [...], "materials": [...], "boxes": [...], "levels": [...], "sounds": [...]} of all levels and scripts. only: of this level and the scripts."""
        files, scripts = self.files(), code.Project(self)
        materials, boxes, plain, controls, menus, animations, owns, qualifiers = {}, {}, {}, {}, {}, {}, {}, {}
        for path in files["frames"] if only is None else [only]:
            try:
                with open(self.path(path), encoding="utf-8") as file:
                    level = json.load(file)
                materials.update(level.get("materials") or {})
                plain.update(level.get("objects") or {})
                for name, one in (level.get("objects") or {}).items():
                    animations.update(one.get("animations") or {})
                    owns.update({(name, value): first for value, first in (one.get("values") or {}).items()})
                    for qualifier in one.get("qualifiers") or ():
                        qualifiers.setdefault(qualifier, []).append(name)
            except (OSError, ValueError, AttributeError):
                continue
        for text in scripts.scripts().values():
            controls.update({name: kind for kind, name in re.findall(r"\.add_(button|field|list|check|radio|combo|counter|picture)\(\s*[\"']([^\"'\n]+)[\"']", text)})
            menus.update(dict.fromkeys(re.findall(r"\.add_menu\(\s*[\"']([^\"'\n]+)[\"']", text)))
            for method, name in re.findall(r"\.add_(textbox|material|menu|(?!button|field|list)(?!python|events|files|sound|body|panel|fullscreen|reporter)\w+)\(\s*[\"']([^\"'\n]+)[\"']", text):
                (boxes if method == "textbox" else materials if method == "material" else plain if method != "menu" else {})[name] = None
        return {"things": sorted(plain, key=str.lower), "materials": sorted(materials, key=str.lower), "boxes": sorted(boxes), "levels": files["frames"], "sounds": files["sounds"], "pictures": files["pictures"], "fonts": files["fonts"], "controls": controls, "menus": sorted(menus), "animations": sorted(animations), "owns": sorted({value for _, value in owns}), "qualifiers": qualifiers, "kinds": {name: one.get("kind", "box") for name, one in plain.items() if isinstance(one, dict)}}

    def do_read_events(self, data, file=""):
        """The Python that events become, and their mistakes: {"python": text, "lines": [number of the event for each line], "mistakes": [[number, message]]}"""
        try:
            script, lines, mistakes = self._rules(data, file).write()
        except events.EventError as problem:
            return {"python": "", "lines": [], "mistakes": [[problem.number, problem.args[0]]]}
        return {"python": script, "lines": lines, "mistakes": mistakes}

    def _rules(self, data, file=""):
        frame = file and self._frame_of(file)
        names, sure = self.names(), code.Project(self).sure
        return events.Rules(events.complete(data), names["things"] if sure else None, set(names["materials"]) if sure else None, [events.name_of(n) for n in names["levels"]] + self._level_names(), {events.name_of(n) for n in names["sounds"]},
                            check.keys(), check.pad_buttons(), names["boxes"], names["controls"], names["menus"], self._shared(file), frame and project.name_of(frame), self._passwords(), qualifiers=names["qualifiers"])

    def _passwords(self):
        if not os.path.isfile(self.path(PROJECT)):
            return {}
        return {frame["password"]: project.name_of(frame["file"]) for frame in project.load(self.path(PROJECT))["frames"] if frame["password"]}

    def _level_names(self):
        return [name for text in code.Project(self).scripts().values() for name in re.findall(r"(?:add_level\(|level=)\s*[\"']([^\"'\n]+)[\"']", text)]

    @staticmethod
    def level(file):
        if not file.endswith(".frame3d"):
            raise ValueError("%s isn't a level: they end in .frame3d" % file)

    def get_pictures(self, file):
        """What the picture editor needs to know, except for the picture itself."""
        from PIL import Image
        with Image.open(self.path(file)) as picture:
            size = picture.size
        return {"size": size, "changed": self.changed(file), **self.files()}

    def do_pixels(self, path):
        """A picture's width and height as text, then 4 bytes for each pixel: browsers would change half see-through colours."""
        if os.path.splitext(path)[1].lower() not in PICTURES:
            raise ValueError("that isn't a picture")
        picture = assets.open_picture(self.path(path))
        return b"%d %d\n" % picture.size + picture.tobytes()

    def do_new(self, file, size=(64, 64), picture=""):
        """picture: what a new picture starts with."""
        path = self.path(file)
        if file.lower().endswith(".png"):
            from PIL import Image
            if os.path.exists(path):
                raise FileExistsError("%s is there already" % file)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            (assets.open_picture(self.path(picture)) if picture else Image.new("RGBA", tuple(size), (255, 255, 255, 255))).save(path)
            return {"file": file}
        if not file.endswith(".events"):
            self.level(file)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "x", encoding="utf-8") as made:
            made.write(events.text(events.new()) if file.endswith(".events") else frame3d.text(frame3d.new()))
        return {"file": file}

    def do_save(self, file, data=None, changed=None, picture=None):
        """changed: when the page's version is from, to not overwrite what someone else wrote since then. picture: (width, height, the pixels in base64)"""
        path = self.path(file)
        if changed is not None and self.changed(file) not in ("", changed):
            return {"conflict": True}
        if picture is not None and os.path.splitext(file)[1].lower() in DRAWN:
            from PIL import Image
            width, height, pixels = picture
            Image.frombytes("RGBA", (width, height), base64.b64decode(pixels)).convert("RGBA" if path.lower().endswith(".png") else "RGB").save(path)
            return {"changed": self.changed(file)}
        self._back_up(path)
        listed = file.endswith(".events")
        if not listed:
            self.level(file)
        with open(path + ".new", "w", encoding="utf-8") as made:
            made.write(events.text(data) if listed else frame3d.text(data))
        os.replace(path + ".new", path)
        if data.get("made_by"):
            self._make(data["made_by"], path)
        return {"changed": self.changed(file)}

    def do_merge(self, base, mine, theirs):
        """mine: several versions, such as now and what undo goes back to."""
        return [dict(zip(("data", "replaced"), frame3d.merge(base, one, theirs))) for one in mine]

    def _make(self, script, frame):
        """Runs the script that a frame comes from, so that it works out what people changed. If it runs already, once more after that."""
        whole = self.path(script)
        if not whole.endswith(".py") or not os.path.isfile(whole):
            raise ValueError("%s isn't a script of this game" % script)
        with self.lock:
            if self.making:
                self.make_again = True
                return
            self.making = threading.Thread(target=self._made, args=(whole, frame), daemon=True)
            self.making.start()

    def _made(self, script, frame):
        while True:
            done = subprocess.run([sys.executable, script, frame], cwd=self.folder, capture_output=True, text=True, errors="replace",
                                  env={**os.environ, "PYTHONPATH": os.pathsep.join([build.ROOT, os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep)})
            self.trouble = done.stderr.strip()[-600:]
            with self.lock:
                if not self.make_again:
                    self.making = None
                    return
                self.make_again = False

    def get_library(self):
        """Every model and picture of the game: how models are painted, what the parts of a sheet are called, and where each is used.
        library.json in the game's folder can tell more: {"pictures": {model: [pictures]}, "tiles": {picture: {"grid": [4, 4], "names": {name: [column, row]}}},
        "actions": {model: {name: [first, last]}}, "parts": {model: [[picture, name of a tile]]}, "used": {file: [where]}, "hidden": ["folder/*"]}"""
        found, about, used, looks, hidden = self.files(), {}, {}, {}, self.hidden()
        if os.path.exists(self.path("library.json")):
            with open(self.path("library.json"), encoding="utf-8") as file:
                about = json.load(file)
            used.update({path: list(where) for path, where in about.get("used", {}).items()})
        for frame in found["frames"]:
            with open(self.path(frame), encoding="utf-8") as file:
                data = json.load(file)
            for name, thing in data.get("objects", {}).items():
                material = data.get("materials", {}).get(thing.get("material"), {})
                if thing.get("fixed"):                                        # The scenery that a script makes: it would be in every list
                    continue
                if thing.get("file"):
                    looks.setdefault(thing["file"], []).append(material.get("picture"))
                    used.setdefault(thing["file"], []).append("%s in %s" % (name, os.path.basename(frame)))
                if material.get("picture"):
                    used.setdefault(material["picture"], []).append("%s in %s" % (name, os.path.basename(frame)))
        scripts = {}
        for name in found["scripts"]:
            with open(self.path(name), encoding="utf-8", errors="replace") as file:
                scripts[name] = file.read()
        shown = lambda path: not any(fnmatch.fnmatchcase(path, one) for one in hidden)
        def entry(path, **more):
            places = used.get(path, []) + [name for name, text in scripts.items() if os.path.basename(path) in text]
            return {"path": path, "changed": self.changed(path), "used": places[:40], **more}
        return {"models": [entry(path, pictures=about.get("pictures", {}).get(path) or [p for p in dict.fromkeys(looks.get(path, [])) if p],
                                 actions=about.get("actions", {}).get(path, {}), parts=about.get("parts", {}).get(path, [])) for path in found["models"] if shown(path)],
                "pictures": [entry(path, tiles=about.get("tiles", {}).get(path)) for path in found["pictures"] if shown(path)]}

    def do_shape(self, thing):
        if thing.get("file"):
            self.path(thing["file"])
        if thing.get("frame"):
            made = models.triangles(self.path(thing["file"]), int(thing["frame"]))
        else:
            made = frame3d.shape({**frame3d.KINDS[thing["kind"]], **thing}, self.folder)
        if not made:
            raise ValueError("it has no file yet")
        with open(made, "rb") as file:
            head = json.loads(file.readline())
            body = file.read()
        if thing.get("file", "").endswith(".ply"):                            # Its loader doesn't know pictures, but the file can name one
            with open(self.path(thing["file"]), "rb") as file:
                named = re.search(rb"^comment TextureFile (.+)$", file.read(1500).split(b"end_header")[0], re.M)
            if named and head["parts"]:
                head["parts"][0]["picture"] = os.path.join(os.path.dirname(self.path(thing["file"])), named.group(1).decode().strip())
        for part in head["parts"]:                                            # Only pictures from the game's folder
            path = part["picture"] and os.path.realpath(part["picture"])
            part["picture"] = os.path.relpath(path, self.folder) if path and os.path.exists(path) and path.startswith(self.folder + os.sep) else None
        return json.dumps(head).encode() + b"\n" + body

    def picture(self, path):
        path = self.path(path)
        end = os.path.splitext(path)[1].lower()
        if end not in PICTURES:
            raise ValueError("that isn't a picture")
        if end in (".tga", ".bmp"):                                           # Browsers don't know these, or not all of them
            from PIL import Image
            made = io.BytesIO()
            Image.open(path).convert("RGBA").save(made, "png")
            return "image/png", made.getvalue()
        with open(path, "rb") as file:
            return mimetypes.guess_type(path)[0] or "image/png", file.read()

    # -- Code
    def get_text(self, file):
        path = self.path(file)
        if os.path.splitext(file)[1].lower() not in code.TEXTS:
            raise ValueError("%s isn't a text file" % file)
        with open(path, "rb") as opened:
            data = opened.read(1 << 23)
        try:
            return {"text": data.decode("utf-8"), "changed": self.changed(file)}
        except UnicodeDecodeError:
            raise ValueError("%s isn't UTF-8 text" % file) from None

    def do_save_text(self, file, text, changed=None):
        """changed: what the file was like when it was opened, "" for a new one, or None to overwrite whatever is there."""
        path = self.path(file)
        if os.path.splitext(file)[1].lower() not in code.TEXTS:
            raise ValueError("the name has to end in .py")
        if changed is not None and self.changed(file) != changed:
            return {"conflict": True}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".new", "w", encoding="utf-8", newline="") as made:
            made.write(text)
        if os.path.exists(path):
            os.chmod(path + ".new", os.stat(path).st_mode & 0o777)
        os.replace(path + ".new", path)
        return {"changed": self.changed(file)}

    def do_changes(self, files): return {file: self.changed(file) for file in files}
    def do_complete(self, text, line, column): return code.complete(self, text, line, column)
    def do_check(self, file, text): return code.check(self, file, text)
    def get_search(self, words): return code.search(self, words)
    def get_uses(self, name): return code.uses(self, name)
    def get_features(self): return features.features()
    def do_around(self, text, line): return features.around(self, text, line)

    # -- For Claude, or anybody else: see references.py
    def do_reference(self, what, **given):
        if what == "mistake":
            return {"text": references.mistake(self, self.lines)}
        return {"text": {"things": references.things, "running": references.running, "lines": references.lines}[what](self, **given)}

    def get_games(self):
        """The scripts that make a game."""
        found = []
        for name, text in code.Project(self).scripts().items():
            if re.search(r"\blapix\b", text) and re.search(r"\b(Game|open_game)\(", text):
                found.append(name)
        return {"games": sorted(found, key=lambda name: (name != "game.py", name)), "monaco": monaco.ready(), "web": pythons.ready("web"), "targets": [target for target in build.TARGETS if target == "web" or build.can_make(target)]}

    def get_scripts(self, file): return self.scripts_for(file)

    # -- Playing
    def scripts_for(self, file):
        """The game's own scripts that open this frame, or that use the script that makes it."""
        with open(self.path(file), encoding="utf-8", errors="replace") as frame:
            maker = re.search(r'^\s*"made_by": "([\w./-]+)\.py"', frame.read(), re.M)
        if maker:
            uses, scripts = re.compile(r"^(import|from) %s\b" % re.escape(os.path.basename(maker.group(1))), re.M), code.Project(self).scripts()
            return [name for name in self.get_games()["games"] if uses.search(scripts[name])]
        found = []
        if os.path.isfile(self.path(PROJECT)) and any(frame["file"] == file for frame in project.load(self.path(PROJECT))["frames"]):
            found = [name for name, text in code.Project(self).scripts().items() if "open_game(" in text]
        for name in self.files()["scripts"]:
            with open(self.path(name), encoding="utf-8", errors="replace") as script:
                if os.path.basename(file) in script.read() and name not in found:
                    found.append(name)
        return found

    def do_export(self, script, targets):
        """A finished game, in the folder export."""
        if not targets or set(targets) - set(build.TARGETS):
            raise ValueError("choose what to export for")
        return self._start(["export", self.path(script), *targets])

    def do_play(self, file="", script="", debugging=False, frame=""):
        """frame: the file of the frame to begin with."""
        return self._start(["run", *["--debug-editor"] * debugging, self.path(script)] if script else ["try", self.path(file), self.folder], debugging, {project.START: project.name_of(frame)} if frame else {})

    def _start(self, words, debugging=False, more={}):
        making = self.making
        if making:                                                            # The game needs what the last save changed
            making.join(180)
        with self.lock:
            if self.program and self.program.poll() is None:
                raise ValueError("the game is still running")
            self.lines, self.debugging, self.answers = [], debugging, {}
            self.program = subprocess.Popen([sys.executable, "-u", "-m", "lapix", *words], cwd=self.folder, stdin=subprocess.PIPE if debugging else subprocess.DEVNULL,
                                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **system.apart(),
                                            env={**os.environ, **more, "PYTHONIOENCODING": "utf-8", "PYTHONPATH": os.pathsep.join([build.ROOT, os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep)})
        threading.Thread(target=self._listen, args=(self.program,), daemon=True).start()
        return {}

    def _listen(self, program):
        gap = False
        for line in program.stdout:
            if debug.ANSWER in line:                          # Something the debugger was asked, see ask_game()
                answer = json.loads(line.split(debug.ANSWER, 1)[1])
                gap = False
                with self.answered:
                    self.answers[answer.pop("id")] = answer
                    self.answered.notify_all()
                continue
            for line in [""] * gap + [line.rstrip()] * bool(line.strip()):    # An answer has an empty line before it
                self.lines, self.count = (self.lines + [line])[-2000:], self.count + 1
            gap = not line.strip()
        program.wait()
        with self.answered:
            self.answered.notify_all()

    def do_debug(self, do, given=()):
        """Asks the debugger of the running game."""
        if not self.debugging or not self.program or self.program.poll() is not None:
            raise ValueError("no game is being debugged")
        with self.answered:
            self.asked += 1
            number = self.asked
            try:
                self.program.stdin.write(json.dumps({"id": number, "do": do, "with": list(given)}) + "\n")
                self.program.stdin.flush()
            except OSError:
                raise ValueError("the game was closed") from None
            self.answered.wait_for(lambda: number in self.answers or self.program.poll() is not None, 6)
            answer = self.answers.pop(number, {"problem": "the game doesn't answer yet"})
        if "problem" in answer:
            raise ValueError(answer["problem"])
        return answer["answer"]

    def get_output(self, since=0):
        """The lines after number `since`."""
        lines, count, running = self.lines, self.count, bool(self.program and self.program.poll() is None)
        return {"lines": lines[max(0, len(lines) - (count - int(since))):] if count > int(since) else [], "count": count, "playing": running,
                "debugging": running and self.debugging, "code": self.program.returncode if self.program and not running else None}

    def do_stop(self):
        if self.program:
            system.stop(self.program)
        return {}

    def get_status(self, file=""):
        return {"making": bool(self.making), "trouble": self.trouble, "changed": self.changed(file) if file else ""}


GAMES, PREFER = os.path.join(system.CONFIG, "games.json"), os.path.join(system.CONFIG, "editor.json")


def _recent():
    """The folders of the games that were open, the last one first."""
    try:
        with open(GAMES, encoding="utf-8") as file:
            return [path for path in json.load(file) if isinstance(path, str)]
    except (OSError, ValueError):
        return []


def _remember(folder):
    known = [folder, *(path for path in _recent() if path != folder)][:20]
    os.makedirs(os.path.dirname(GAMES), exist_ok=True)
    build.replace(GAMES, json.dumps(known, ensure_ascii=False, indent=1).encode())


def _is_game(folder):
    """Whether a script in it makes a Game."""
    try:
        for name in os.listdir(folder)[:300]:
            if name.endswith(".py"):
                with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as file:
                    text = file.read(1 << 18)
                if re.search(r"\blapix\b", text) and re.search(r"\b(Game|open_game)\(", text):
                    return True
    except OSError:
        pass
    return False


class Handler(http.server.BaseHTTPRequestHandler):
    editor = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *_): pass

    def answer(self, code, kind, body):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "frame-ancestors 'self'")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self, words):
        """Other pages in the browser can reach this server too, so it only listens to those that know the key."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        given = self.headers.get("X-Key") or words.pop("k", "")
        return host in ("127.0.0.1", "localhost") and secrets.compare_digest(given.encode(), self.editor.key.encode())

    def handle_words(self, prefix, name, words):
        words.pop("k", None)
        method = getattr(self.editor, prefix + name, None)
        if not method:
            return self.answer(404, "text/plain", b"unknown")
        try:
            made = method(**words)
        except (build.BuildError, ValueError, OSError, KeyError, TypeError) as problem:
            return self.answer(400, "application/json", json.dumps({"problem": str(problem)}).encode())
        if isinstance(made, bytes):
            return self.answer(200, "application/octet-stream", made)
        self.answer(200, "application/json", json.dumps(made).encode())

    def do_GET(self):
        where = urllib.parse.urlsplit(self.path)
        words = dict(urllib.parse.parse_qsl(where.query))
        if where.path in ("/", "/edit"):
            page = "library.html" if words.get("file") == "library" and where.path == "/edit" else PAGES.get(os.path.splitext(words.get("file", ""))[1].lower(), "home.html") if where.path == "/edit" else "home.html"
            return self.static(page)
        if where.path.startswith("/static/"):
            return self.static(where.path[8:])
        if where.path.startswith("/monaco/"):
            return self.monaco(where.path[8:])
        if not self.allowed(words):
            return self.answer(403, "text/plain", b"open the address that lapix edit printed")
        if where.path == "/picture":
            try:
                return self.answer(200, *self.editor.picture(words.get("path", "")))
            except (ValueError, OSError) as problem:
                return self.answer(404, "text/plain", str(problem).encode())
        self.handle_words("get_", where.path.removeprefix("/api/"), words)

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(size) if size < 1 << 27 else b""
        if not self.allowed({}):
            return self.answer(403, "text/plain", b"no")
        try:
            words = json.loads(body or b"{}")
        except ValueError:
            return self.answer(400, "text/plain", b"not JSON")
        self.handle_words("do_", urllib.parse.urlsplit(self.path).path.removeprefix("/api/"), words)

    def monaco(self, name):
        whole = os.path.realpath(os.path.join(monaco.FOLDER, name))
        if not whole.startswith(os.path.realpath(monaco.FOLDER) + os.sep) or not os.path.isfile(whole):
            return self.answer(404, "text/plain", b"no such file")
        with open(whole, "rb") as file:
            self.answer(200, (mimetypes.guess_type(name)[0] or "application/octet-stream") + "; charset=utf-8", file.read())

    def static(self, name):
        if name not in os.listdir(STATIC):
            return self.answer(404, "text/plain", b"no such page")
        with open(os.path.join(STATIC, name), "rb") as file:
            self.answer(200, (mimetypes.guess_type(name)[0] or "text/plain") + "; charset=utf-8", file.read())


def serve(folder=None, port=0):
    """Starts the server and returns it with its address."""
    editor = Editor(folder)
    handler = type("Handler", (Handler,), {"editor": editor})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    server.editor = editor
    return server, "http://127.0.0.1:%d/" % server.server_port


def try_out(path, folder=None):
    """Plays a level by itself: walk around in it."""
    from ..game import Game
    path = os.path.abspath(path)
    folder = os.path.abspath(folder or game_folder(path))
    game = Game("Trying " + os.path.splitext(os.path.basename(path))[0], 1280, 720, folder=folder)
    game.open_frame(os.path.relpath(path, folder)).add_python("Rules", "import lapix")
    game.run()


def edit(path=None, show=True, port=0, browser=False):
    """Opens a game or one of its files in the editor. Works until the window is closed, or Ctrl+C. browser: a page of your browser instead of a window."""
    if path is None:
        path = "." if _is_game(".") else None
    path = path and os.path.abspath(path)
    folder = path and (path if os.path.isdir(path) else game_folder(path))
    if path and not os.path.isdir(path) and os.path.splitext(path)[1].lower() not in PAGES:
        raise ValueError("%s: the editor knows folders and files that end in %s" % (path, " or ".join(sorted(PAGES))))
    server, address = serve(folder, port)
    words = {"k": server.editor.key}
    if path and not os.path.isdir(path):
        file = os.path.relpath(path, folder).replace(os.sep, "/")
        if not os.path.exists(path):
            server.editor.do_new(file)
            print("Made", path)
        words = {"open": file, **words}
    if folder and _is_game(folder):
        _remember(server.editor.folder)
    address += "?" + urllib.parse.urlencode(words)
    print("The editor is at %s\nPress Ctrl+C here to close it." % address, flush=True)
    shown = show and not browser and window.show(address)
    if shown:
        threading.Thread(target=lambda: (shown.wait(), server.shutdown()), daemon=True).start()
    elif show:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        if shown:
            shown.terminate()
    server.editor.do_stop()



# -- Lapix: saved games, added after host.py ----------------------------------
# Each one is a file NAME.json: {"format": 1, "game": ..., "name": ..., "when": ..., "data": ...}. NAME.before.json is the one before it.
# In a browser the same texts are in localStorage, as GAME/saves/NAME.json.
_SAVE_FORMAT = 1
_unkept = {}                                            # {file: text} of what couldn't be written. The running game can still load it
_save_words = set()                                     # What was said already


def _say_once(words):
    if words not in _save_words:
        _save_words.add(words)
        print(words)


def _plain(value, where):
    """Says what can't be saved, and where it is, before anything is written."""
    if isinstance(value, dict):
        for key, one in value.items():
            if not isinstance(key, str):
                raise LapixError("%s has the name %r: only texts can be names in a save, such as %r" % (where, key, str(key)))
            _plain(one, "%s[%r]" % (where, key))
    elif isinstance(value, (list, tuple)):
        for n, one in enumerate(value):
            _plain(one, "%s[%d]" % (where, n))
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise LapixError("%s is %r, which can't be saved" % (where, value))
    elif value is not None and not isinstance(value, (bool, int, str)):
        raise LapixError("%s is a %s, which can't be saved: use numbers, texts, lists, dictionaries, True, False and None" % (where, type(value).__name__))


def _save_file(name):
    """What a save is called on the disk. All letters outside a-z are written as %C3%A5, and so are dots."""
    if not isinstance(name, str) or not name:
        raise LapixError("the name of a save has to be a text, not %r" % (name,))
    from urllib.parse import quote
    file = quote(name, safe=" ", errors="replace").replace(".", "%2E")
    if len(file) > 200:
        raise LapixError("the name of a save is too long: %r" % name)
    return file


class _Disk:
    """Saves as files, where Linux keeps what belongs to a program: ~/.local/share/GAME/saves."""

    def __init__(self, game):
        home = os.environ.get("XDG_DATA_HOME") or ""
        if not os.path.isabs(home):
            home = {"win32": os.environ.get("APPDATA") or "~", "darwin": "~/Library/Application Support"}.get(sys.platform, "~/.local/share")
            home = os.path.expanduser(home)
        self.folder = os.environ.get("LAPIX_SAVES") or os.path.join(home, game, "saves")

    def _path(self, file):
        return os.path.join(self.folder, file + ".json")

    def files(self):
        try:
            return [file[:-5] for file in os.listdir(self.folder) if file.endswith(".json")]
        except FileNotFoundError:
            return []

    def read(self, file):
        """The text, or None if there is no such file."""
        try:
            with _python_open(self._path(file), encoding="utf-8") as opened:
                return opened.read()
        except FileNotFoundError:
            return None

    def write(self, file, text, old):
        """Everything goes into another file first, which then takes the place of the old one. If the power goes in between, one of the two is whole.
        old: what the save that is there now is called from now on, or None if there is none."""
        os.makedirs(self.folder, exist_ok=True)
        part = os.path.join(self.folder, "%s.%d.part" % (file, os.getpid()))
        try:
            with _python_open(part, "w", encoding="utf-8") as opened:
                opened.write(text)
                opened.flush()
                os.fsync(opened.fileno())               # Now it is on the disk, and not only on its way there
            if old:
                os.replace(self._path(file), self._path(old))
            os.replace(part, self._path(file))
        except BaseException:
            try:
                os.remove(part)
            except OSError:
                pass
            raise
        try:                                            # The names of the files, too. Not every disk can do that
            folder = os.open(self.folder, os.O_RDONLY)
            try:
                os.fsync(folder)
            finally:
                os.close(folder)
        except OSError:
            pass

    def remove(self, file):
        try:
            os.remove(self._path(file))
        except FileNotFoundError:
            pass


class _Browser:
    """Saves in the browser's localStorage. It writes a text wholly or not at all."""

    def __init__(self, game):
        self.before = game + "/saves/"

    @property
    def _all(self):
        import js                                       # Asking for it is already an error where storage is blocked
        if not hasattr(js.localStorage, "getItem"):
            raise OSError("this browser doesn't let the page keep anything")
        return js.localStorage

    def files(self):
        kept = self._all
        names = [str(kept.key(n)) for n in range(kept.length)]
        return [name[len(self.before):-5] for name in names if name.startswith(self.before) and name.endswith(".json")]

    def read(self, file):
        text = self._all.getItem(self.before + file + ".json")
        return text if isinstance(text, str) else None

    def write(self, file, text, old):
        kept, now = self._all, self.before + file + ".json"
        was = self.read(file) if old else None
        try:
            kept.setItem(now, text)
        except Exception:                               # Full: the new save matters more than the one before the last
            spare = self.read(file + ".before")
            if spare is None:
                raise
            self.remove(file + ".before")
            try:
                kept.setItem(now, text)
            except Exception:
                kept.setItem(self.before + file + ".before.json", spare)
                raise
        if was is not None:
            try:
                kept.setItem(self.before + old + ".json", was)
            except Exception:
                _say_once("there is no room to keep the save before the last one")

    def remove(self, file):
        self._all.removeItem(self.before + file + ".json")


_shelf_made = []


def _place_of(game):
    """What a game's folder is called, as lapix.settings() does it."""
    return "".join(c if c.isalnum() else "-" for c in game.lower())


def _shelf():
    """Where the saves are. None in a run that nobody plays, such as lapix FOLDER --speed: it only remembers them until it ends."""
    if not _shelf_made:
        game = _place_of(_access(_owner().iid, "game"))
        _shelf_made.append(None if _tester or os.environ.get("LAPIX_SAVES") in ("", "none") else (_Browser if "_web_write" in globals() else _Disk)(game))
    return _shelf_made[0]


def _why(problem):
    return " ".join(str(problem).split())[:200] or type(problem).__name__


def _opened(file, name):
    """What is in one file, if it is whole. Whatever is wrong with it is only said."""
    import json
    try:
        text = _unkept.get(file)
        if text is None and _shelf():
            text = _shelf().read(file)
        if text is None:
            return None
        whole = json.loads(text)
        if not isinstance(whole, dict) or not {"format", "when", "data"} <= set(whole):
            raise ValueError("something is missing in it")
        if whole["format"] > _SAVE_FORMAT:
            raise ValueError("a newer version of the game made it")
        return {"when": float(whole["when"]), "data": whole["data"]}
    except Exception as problem:
        _say_once("the save %r (%s.json) can't be read: %s" % (name, file, _why(problem)))
        return None


def _save(name, data):
    """lapix.save("evening", {"place": (1, 2, 3)}): keeps numbers, texts, lists, dictionaries, True, False and None under a name, also after the game has ended.

    True if it is kept. False if that isn't possible, such as on a full disk or where a browser forbids it: then load() gives it only until the game ends."""
    import json
    import time
    file = _save_file(name)
    try:
        _plain(data, name)
        text = json.dumps({"format": _SAVE_FORMAT, "game": _access(_owner().iid, "game"), "name": name, "when": round(time.time(), 3), "data": data}, ensure_ascii=False, indent=1)
        text.encode("utf-8")
    except RecursionError:
        raise LapixError("%s holds itself somewhere, which can't be saved" % name) from None
    except UnicodeEncodeError:
        raise LapixError("%s has a text with half a letter in it, which can't be saved" % name) from None
    shelf = _shelf()
    if shelf is None:
        _unkept[file] = text
        return True
    try:
        _unkept.pop(file, None)
        try:
            there = shelf.read(file) is not None
        except ValueError:                              # Not even a text
            there = True
        # A damaged one doesn't push out the good one before it. It stays beside it, for somebody who can repair it
        shelf.write(file, text, None if not there else file + (".before" if _opened(file, name) else ".damaged"))
        return True
    except Exception as problem:
        _unkept[file] = text
        _say_once("the save %r isn't kept: %s" % (name, _why(problem)))
        return False


def _load(name, default=None):
    """What save() kept under this name, or default. Tuples come back as lists. If the save is damaged, it is the one before it."""
    file = _save_file(name)
    found = _opened(file, name) or _opened(file + ".before", name)
    return found["data"] if found else default


def _saves():
    """All saves that load() can read, the newest first: {name: when it was made}, in seconds as time.time() counts them."""
    from urllib.parse import unquote
    files = set(_unkept)
    try:
        files.update(_shelf().files() if _shelf() else ())
    except Exception as problem:
        _say_once("the saves can't be read: %s" % _why(problem))
    found = {}
    for file in {file.partition(".")[0] for file in files if not file.endswith(".damaged")}:
        name = unquote(file)
        whole = _opened(file, name) or _opened(file + ".before", name)
        if whole:
            found[name] = whole["when"]
    return dict(sorted(found.items(), key=lambda one: -one[1]))


def _forget(name):
    """Removes a save, and the one before it. True if it is gone."""
    file = _save_file(name)
    _unkept.pop(file, None)
    try:
        for one in (file + ".before", file + ".damaged", file) if _shelf() else ():
            _shelf().remove(one)
        return True
    except Exception as problem:
        _say_once("the save %r can't be removed: %s" % (name, _why(problem)))
        return False


def _was_called(*names):
    """lapix.was_called("Old name"): for a game that has another name now. If it has no saves or settings yet, it takes over those from under
    its old name, or the first of several that has some. They also stay where they were. Ask before the first load() and settings()."""
    shelf = _shelf()
    if shelf is None or _tester or os.environ.get("LAPIX_SAVES"):
        return
    new = _place_of(_access(_owner().iid, "game"))
    for name in names:
        old = _place_of(name)
        try:
            before = type(shelf)(old)
            files = [] if shelf.files() else before.files()
            for file in files:
                text = before.read(file)
                if text is not None:
                    shelf.write(file, text, None)
            if isinstance(shelf, _Browser):
                kept = shelf._all
                if not isinstance(kept.getItem(new), str) and isinstance(kept.getItem(old), str):
                    kept.setItem(new, kept.getItem(old))
            else:
                home = os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
                there, here = (os.path.join(home, place, "settings.json") for place in (old, new))
                if os.path.exists(there) and not os.path.exists(here):
                    os.makedirs(os.path.dirname(here), exist_ok=True)
                    with _python_open(there, encoding="utf-8") as one, _python_open(here, "w", encoding="utf-8") as two:
                        two.write(one.read())
        except Exception as problem:
            _say_once("nothing was taken over from %r: %s" % (name, _why(problem)))


lapix.save, lapix.load, lapix.saves, lapix.forget, lapix.was_called = _save, _load, _saves, _forget, _was_called

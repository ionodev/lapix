# -- Buttons, typing fields and lists on the screen, and rows of menus that only have words. After moments.py ----------
_controls, _controlled = [], None               # All there are, and what the player was like before they were shown
_focus = None


class Control(Text):
    """What Button, Field and List have in common. While one is shown, the mouse is free and the player stands still."""
    words, enabled, _over_it = "", True, False
    pressed = False                             # Only in one tick: it was clicked, or confirmed with Enter, Space or a gamepad

    def show(self):
        self._hidden = False
        self._draw_it()

    def hide(self):
        global _focus
        Text.hide(self)
        if _focus is self:
            _focus = None

    @property
    def shown(self):
        return bool(self._picture)

    def _under_mouse(self):
        """(from the left, from the top) in its own pixels, or None."""
        wide, high = lapix.frame_size()
        x = (lapix.mouse.x - wide / 2) / high * 240 - self.x_on_view * 240 + self.size[0] / 2
        y = lapix.mouse.y / high * 240 - 120 + self.y_on_view * 240 + self.size[1] / 2
        return (x, y) if 0 <= x < self.size[0] and 0 <= y < self.size[1] else None

    def _long(self, words):
        letters = self._type()
        return sum(letters[c][0] for c in words)

    def _redraw(self):
        if self.shown:
            self._draw_it()

    def _tick(self):
        pass

    def _enter(self):
        """Confirmed with a key or a gamepad."""
        self.pressed = True


class Button(Control):
    """A button. Made by add_button(). .words is what it says, .pressed is True in the moment when it is pressed, and .on_press a function for it."""
    on_press = None

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if name in ("words", "enabled") and self.shown:
            self._draw_it()

    def _draw_it(self):
        words = str(lapix.translate(self.words) if lapix.translate else self.words)
        self.__dict__["inside"] = max(2, (self.size[0] - self._long(words)) // 2), max(1, (self.size[1] - self._type().ROWS - 2) // 2)
        self.write(("{grey}" if not self.enabled else "{gold}" if self._over_it or _focus is self else "") + words)

    def _tick(self):
        over = bool(self.enabled and self._under_mouse())
        if over != self._over_it or self.__dict__.get("_was_focus") != (_focus is self):
            self.__dict__.update(_over_it=over, _was_focus=_focus is self)
            self._draw_it()
        if over and _mouse_pressed("left"):
            self._enter()

    def _enter(self):
        if self.enabled:
            self.pressed = True
            if self.on_press:
                self.on_press()


class Field(Control):
    """A line to type in. Made by add_field(). .value is what is in it, .entered is True in the moment when Enter is pressed. most: letters."""
    value, most, entered, hint = "", 40, False, ""
    _at, _blink, _from, _pulls, read_only = 0, None, None, False, False      # _from: the other end of what is selected

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if name == "value":
            self.__dict__.update(_at=len(value), _from=None)
            if self.shown:
                self._draw_it()

    def _draw_it(self):
        self.__dict__["inside"] = 6, max(1, (self.size[1] - self._type().ROWS - 2) // 2)
        mine, room, first = _focus is self, self.size[0] - 16, 0
        while self._long(self.value[first:self._at]) > room:             # What the cursor is at stays in sight
            first += 1
        last = len(self.value)
        while last > self._at and self._long(self.value[first:last]) > room:
            last -= 1
        plain = lambda words: words.replace("{", "(").replace("}", ")")
        a, b = (min(max(n, first), last) for n in self._marked())
        if a < b:
            shown = plain(self.value[first:a]) + "{selected}" + plain(self.value[a:b]) + "{}" + plain(self.value[b:last])
        else:
            shown = plain(self.value[first:self._at]) + ("{gold}|{}" if mine and self._blink else "") + plain(self.value[self._at:last])
        self.__dict__["_first"] = first
        self.write(shown or ("{grey}" + self.hint if self.hint and not mine else " "))

    _first = 0

    def _marked(self):
        """(from, to): what is selected, counted between the letters. Twice the same: nothing."""
        return (self._at, self._at) if self._from is None else (min(self._from, self._at), max(self._from, self._at))

    @property
    def selection(self):
        """The words that are selected."""
        a, b = self._marked()
        return self.value[a:b]

    def select(self, first=1, count=None):
        """Selects letters: from which one, counted from 1, and how many. Without numbers all of them."""
        global _focus
        a = max(0, min(len(self.value), int(first) - 1))
        self.__dict__.update(_from=a, _at=len(self.value) if count is None else max(a, min(len(self.value), a + int(count))))
        if _focus is not self:
            _typed()
        _focus = self
        if self.shown:
            self._draw_it()

    def replace(self, words):
        """Puts words where something is selected, or at the cursor."""
        a, b = self._marked()
        words = str(words)[:max(0, self.most - len(self.value) + b - a)]
        self.value = self.value[:a] + words + self.value[b:]
        self.__dict__["_at"] = a + len(words)
        if self.shown:
            self._draw_it()

    def _spot(self, x):
        """Between which letters a place is, in its own pixels."""
        return next((n for n in range(self._first, len(self.value) + 1) if self._long(self.value[self._first:n + 1]) - self._long(self.value[n:n + 1]) / 2 >= x - 6), len(self.value))

    def _mouse(self, place):
        """Pressing puts the cursor somewhere, pulling and shift select, and a double click takes a word."""
        if _mouse_pressed("left") and place:
            at = self._spot(place[0])
            self.__dict__.update(_from=(self._at if self._from is None else self._from) if _key_down("shift") else at, _at=at, _pulls=True)
        elif not lapix.mouse.left:
            self.__dict__["_pulls"] = False
        elif self._pulls:
            wide, high = lapix.frame_size()
            self.__dict__["_at"] = self._spot((lapix.mouse.x - wide / 2) / high * 240 - self.x_on_view * 240 + self.size[0] / 2)
        if place and _double_clicked("left"):
            a = b = min(self._at, max(0, len(self.value) - 1))
            while a > 0 and self.value[a - 1:a].isalnum():
                a -= 1
            while b < len(self.value) and self.value[b].isalnum():
                b += 1
            self.__dict__.update(_from=a, _at=b, _pulls=False)

    def _tick(self):
        global _focus
        place = self._under_mouse()
        if _mouse_pressed("left") and self.enabled:
            if place:
                if _focus is not self:
                    _typed()                    # What was typed before belongs to something else
                _focus = self
            elif _focus is self:
                _focus, self.__dict__["_from"] = None, None
        if _focus is self:
            self._mouse(place)
        value, at, start, shift = self.value, self._at, self._from, _key_down("shift")
        seen = self.__dict__.get("_seen")
        if _focus is self:
            for one in _typed():
                if one == "enter":
                    self.entered = self.pressed = True
                    continue
                a, b = (at, at) if start is None else (min(start, at), max(start, at))
                new = None                                              # What comes in the place of a to b
                if one in ("left", "right", "home", "end"):
                    if shift:
                        start = at if start is None else start
                    if a < b and not shift and one in ("left", "right"):
                        at = a if one == "left" else b
                    else:
                        at = {"left": max(0, at - 1), "right": min(len(value), at + 1), "home": 0, "end": len(value)}[one]
                    start = start if shift else None
                elif one == "ctrl a":
                    start, at = 0, len(value)
                elif one in ("ctrl c", "ctrl x") and a < b:
                    _to_clipboard(value[a:b])
                    new = "" if one == "ctrl x" else None
                elif one == "ctrl v":
                    new = " ".join(_clipboard().split())
                elif one == "backspace":
                    a, new = a if a < b else max(0, a - 1), ""
                elif one == "delete":
                    b, new = b if a < b else min(len(value), b + 1), ""
                elif len(one) == 1 and one.isprintable():
                    new = one
                if new is not None and not self.read_only:
                    new = new[:max(0, self.most - len(value) + b - a)]
                    value, at, start = value[:a] + new + value[b:], a + len(new), None
        blink = _focus is self and _ticks // 30 % 2 == 0
        now = value, at, start, blink
        if now != seen:
            self.__dict__.update(value=value, _at=at, _from=start, _blink=blink, _seen=now)
            self._draw_it()

    def _enter(self):
        pass                                    # It hears of Enter by itself


class List(Control):
    """Rows to choose from. Made by add_list(). .rows are the words, .chosen the number of the row or None, .value its words,
    .pressed is True in the moment when one is chosen."""
    rows, chosen, _first = (), None, 0

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if name == "rows":
            self.__dict__["rows"] = value = list(value)
            if self.chosen is not None and self.chosen >= len(value):
                self.__dict__["chosen"] = len(value) - 1 if value else None
        if name in ("rows", "chosen") and self.shown:
            self._draw_it()

    @property
    def value(self):
        return self.rows[self.chosen] if self.chosen is not None and self.chosen < len(self.rows) else None

    def add(self, words):
        self.rows = [*self.rows, str(words)]

    def _fits(self):
        return max(1, (self.size[1] - 6) // self.LINE)

    def _draw_it(self):
        fits, room = self._fits(), self.size[0] - 28
        self.__dict__["_first"] = max(0, min(self._first, len(self.rows) - fits))
        lines = []
        for n, words in list(enumerate(map(str, self.rows)))[self._first:self._first + fits]:
            while self._long(words) > room:
                words = words[:-1]
            lines.append("%s%s{}" % ("{gold}\u25b6" if n == self.chosen else "\u3000", words.replace("{", "(").replace("}", ")")))
        self.write("\n".join(lines) or " ")

    def _tick(self):
        place = self._under_mouse()
        if place and self.enabled:
            if _mouse_pressed("left"):
                row = self._first + int((place[1] - self.inside[1]) // self.LINE)
                if 0 <= row < len(self.rows):
                    self.chosen, self.pressed = row, True
            wheel = [one for one in _typed() if one.startswith("wheel")]
            if wheel:
                self.__dict__["_first"] = self._first + sum(1 if one == "wheel down" else -1 for one in wheel)
                self._draw_it()
        if _focus is self:
            way = _pressed_again("down") - _pressed_again("up")
            if way and self.rows:
                self.__dict__["_first"] = self._first
                chosen = max(0, min(len(self.rows) - 1, (-1 if self.chosen is None else self.chosen) + way))
                self.__dict__["_first"] = max(chosen - self._fits() + 1, min(self._first, chosen))
                self.chosen = chosen

    def _enter(self):
        self.pressed = self.chosen is not None


_held_for = {}


def _pressed_again(way):
    """A key or the cross of a gamepad when it goes down, and again and again while it is held."""
    down = _key_down(way) or lapix.pad.down(way)
    _held_for[way] = n = _held_for.get(way, 0) + 1 if down else 0
    return n == 1 or n > 24 and n % 5 == 0


def _controls_tick():
    """Before the rules of a tick."""
    global _controlled, _focus
    for one in _controls:
        one.__dict__["pressed"] = False
        if isinstance(one, Field):
            one.__dict__["entered"] = False
    shown = [one for one in _controls if one.shown and not any(isinstance(t, Menu) and t.is_open for t in _texts.values())]
    player = lapix.player
    if shown and _controlled is None and player:
        _controlled = player.frozen
        player.frozen = True
        player.free_pointer(True)
    elif not shown and _controlled is not None:
        if player and not any(isinstance(t, Menu) and t.is_open for t in _texts.values()):
            player.frozen = _controlled
            player.free_pointer(False)
        _controlled = None
    if not shown:
        return
    if _focus is not None and _focus not in shown:
        _focus = None
    usable = [one for one in shown if one.enabled]
    way = 0
    if _key_pressed("tab"):
        way = -1 if _key_down("shift") else 1
    elif not isinstance(_focus, (Field, List)):
        way = _pressed_again("down") - _pressed_again("up")
    if way and usable:
        _focus = usable[(usable.index(_focus) + way) % len(usable)] if _focus in usable else usable[0 if way > 0 else -1]
        if isinstance(_focus, Field):
            _typed()
    for one in shown:
        one._tick()
    if _focus is not None and (_key_pressed("enter") or not isinstance(_focus, Field) and _key_pressed("space") or _pad_pressed("a")):
        _focus._enter()


def _before_rules(iid):
    if _controls and iid in _objects and _objects[iid].ticks:
        _objects[iid].guard(_controls_tick, clear=False)


def _start_control(name, kind, x, y, size, box, more, shown):
    """After the rules were read."""
    _start_text(name, "text", x, y, size, (6, 3), size[0] // 2, box, None)
    thing = _texts[name]
    thing.__class__ = {"button": Button, "field": Field, "list": List}[kind]
    for key, value in more.items():
        setattr(thing, key, value)
    _controls.append(thing)
    if shown:
        thing.show()


def _control(name):
    """A button, field or list of the game: .show(), .hide(), .shown, .enabled, .pressed."""
    thing = _words(name)
    if not isinstance(thing, Control):
        raise LapixError("%r is a text or a menu, not a button, field or list" % name)
    return thing


@_more
class Menu(Menu):
    """Rows that are only words: choosing one closes the menu, and .picked is these words for one tick."""
    picked = None

    def open(self, title=None, rows=None, _before=Menu.open):
        rows = self.rows if rows is None else rows
        _before(self, title, [(row, lambda row=row: self._pick(row)) if isinstance(row, str) else row for row in rows])

    def _pick(self, words):
        self.close()
        self.__dict__["_next"] = words

    def _tick(self, _before=Menu._tick):
        self.picked, self.__dict__["_next"] = self.__dict__.get("_next"), None
        if not self.is_open and not any(self.toggle):
            return
        opens = self.toggle
        if not self.is_open and any(one.shown for one in _controls):       # There Enter is for the buttons and fields
            self.toggle = opens[:1]
        try:
            _before(self)
        finally:
            self.toggle = opens


def _start_menu(name, title, rows, opens):
    """A menu of an event list."""
    menu = _words(name)
    menu.title, menu.rows = title, rows
    menu.toggle = ("escape", "enter") if opens else ()


lapix.button = lapix.field = lapix.list = _control
lapix._start_control, lapix._start_menu = _start_control, _start_menu

# -- Fonts and tooltips as the properties say, and what single particles do. After computer.py -------------------------
_tips, _tip_over = {}, [None, 0, (0, 0)]        # {the name of a control: the text that shows its tooltip}, and what the mouse is over, since how many ticks, where


# -- Fonts
_looks = {}


def _start_font(name, font, size, bold, italic):
    """What the properties of a text or control say about its letters."""
    _looks[name] = {"font": font, "font_size": size, "bold": bold, "italic": italic}
    if name in _texts:
        _texts[name].__dict__.update(_looks[name])
        _texts[name]._redraw()


def _start_text(name, *how, _before=_start_text):
    _before(name, *how)
    _texts[name].__dict__.update(_looks.get(name, {}))


# -- Tooltips
@_more
class Control(Control):
    tooltip = ""                                # Words that appear while the mouse is over it


def _start_tooltip(name, tip, words):
    thing = _panel(tip)
    if not isinstance(thing, Text):
        thing.__class__ = Text
        thing.DISTANCE, thing.box = 1.4, None   # In front of everything else
    _tips[name] = thing
    if name in _texts and not _texts[name].__dict__.get("tooltip"):
        _texts[name].__dict__["tooltip"] = words


def _show_tip(one):
    """Beside the mouse, but never outside of the picture."""
    tip, lines, letters = _tips[one.name], str(one.tooltip).split("\n"), one._type() if one.font_size <= 16 else Text._type(_tips[one.name])
    plain = [_plain_words(line) for line in lines]
    wide, high = max(sum(letters[c][0] for c in line) for line in plain) + 10, len(lines) * (letters.ROWS + 1) + 5
    across = int(240 * lapix.frame_size()[0] / lapix.frame_size()[1])
    tip.__dict__.update(size=(min(wide, across), min(high, 240)), inside=(5, 3), _sized=False)
    dots, _ = tip._paint("\n".join(lines), False, letters)
    wide, high = tip.size
    for y in range(high):
        for x in range(wide):
            at = 4 * (wide * y + x)
            if not dots[at + 3]:
                dots[at:at + 4] = b"\x58\xc8\xf8\x01" if x in (0, wide - 1) or y in (0, high - 1) else b"\x28\x18\x18\x01"
    x, y = _pointer_at()
    tip.draw(wide, high, bytes(dots))
    tip.__dict__.update(_shown=253, _steps=253, _hidden=False)
    x, y = min(x + 6, across - wide), y + 14 if y + 14 + high <= 240 else y - high - 4
    tip.x_on_view, tip.y_on_view = (max(0, x) + wide / 2) / 240 - lapix.frame_size()[0] / lapix.frame_size()[1] / 2, (120 - max(0, y) - high / 2) / 240


def _plain_words(words):
    """The words without the names of colours."""
    import re
    return re.sub(r"\{\w*\}", "", words)


def _tips_tick():
    menu = any(isinstance(one, Menu) and one.is_open for one in _texts.values())
    over = next((one for one in reversed(_controls) if one.name in _tips and one.tooltip and one.shown and one._under_mouse()), None) if not menu else None
    now, (before, since, spot) = (lapix.mouse.x, lapix.mouse.y), _tip_over
    if over is not before or over and _mouse_pressed("left"):
        for tip in {id(tip): tip for tip in _tips.values()}.values():
            tip._hidden = True
        _tip_over[:] = over, -999 if over is before else 0, now
    elif over:
        _tip_over[1:] = (since + 1 if since >= 0 and (now == spot or since >= 30) else min(since, 0)), now
        if _tip_over[1] == 30:                  # The mouse rested there for half a second
            _show_tip(over)


def _controls_tick(_before=_controls_tick):
    _before()
    if _tips:
        _tips_tick()


# -- Single particles
_particle_news = {}


def _particles_of(told):
    """[(number, what it hit, (x, y, z))]"""
    return [(int(number), int(id_), (float(x), float(y), float(z))) for number, id_, x, y, z in (one.split(" ") for one in str(told).split(";") if one)]


@_more
class Thing3D(Thing3D):
    _these = ()                                 # The particles that the last question was true for

    def particles_hit(self, name=""):
        """Whether particles of it just hit something, or a thing of this name. Then stop_particles(), destroy_particles() and bounce_particles() mean those."""
        kept = _particle_news.get(self.id)
        if not kept or kept[0] != _ticks:
            told = self._do("particles hitting")
            if told == NOTHING:
                raise LapixError("%s has no particles" % self.name)
            _particle_news[self.id] = kept = _ticks, _particles_of(told)
        self.__dict__["_these"] = [one for one in kept[1] if not name or _thing(one[1]).name == name]
        return bool(self._these)

    def particles_leave(self, x, y, z, width, height, depth):
        """Whether particles of it just left this box: its middle, and how wide, high and deep it is."""
        told = self._do("particles leaving", *map(float, (x - width / 2, y - height / 2, z - depth / 2, x + width / 2, y + height / 2, z + depth / 2)))
        self.__dict__["_these"] = _particles_of(told)
        return bool(self._these)

    particles = property(lambda self: int(self._do("count particles")), doc="How many particles of it there are now.")

    @property
    def particle_place(self):
        """Where the particle is that the last question was true for, the first one of several."""
        return self._these[0][2] if self._these else tuple(self.position)

    def _to_particles(self, what, much=0.0):
        if self._these:
            self._do(what + " particles", " ".join(str(one[0]) for one in self._these), float(much))

    def stop_particles(self):
        """They stay where they hit, until their time is over."""
        self._to_particles("stop")

    def destroy_particles(self):
        """They are gone at once."""
        self._to_particles("destroy")

    def bounce_particles(self, keeps=0.5):
        """They fly back from what they hit. keeps: how much of their speed is left."""
        self._to_particles("bounce", keeps)


lapix._tips_shown = lambda: any(tip.visible for tip in _tips.values())
lapix._tips_size = lambda: next(tip.size for tip in _tips.values())
lapix._start_text, lapix._start_font, lapix._start_tooltip = _start_text, _start_font, _start_tooltip

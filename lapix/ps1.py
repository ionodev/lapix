"""The look of the first PlayStation for 3D games, with one word:

    game = Game("Evening", 960, 720, ps1=True)

Everything else stays the same, so without it the same game is drawn the modern way. guides/ps1-look.md is the guide.

Sources: psx-spx (https://psx-spx.consoledev.net/graphicsprocessingunitgpu/) and Sony's Run-Time Library Overview 4.7 ("RTL").

- 320 x 240 pixels. Corners land on whole pixels
- Pictures are stretched without perspective, so they bend. Next to the camera they don't: games cut such surfaces into small parts
- Colour = picture x corner colour / 128, then a 4 x 4 dither pattern, then 5 bits for each of red, green and blue
- See-through in fixed ways only: half and half, or added
- Light: baked into the corners of scenery, three directions and one colour all around for the rest. No light for each pixel
- Fog by swapping palettes: 16 palettes for each picture, and one for a whole surface (RTL 9, "Depth Cueing Using Textures")
- Sorted by pixel, which the console could not: it sorted whole surfaces by their middle (RTL 10, "Z-Sort Problem"), and games
  hid the faults by hand. Here nothing shows through, in any scene

Scenery goes through scenery.py whenever the game is built. If surfaces still show through others, or pictures bend too much, the
game isn't built."""
import hashlib
import json
import os
import tempfile

import numpy as np

from . import scenery

MOST_TRIANGLES = 6000                                       # In one picture, at 30 pictures a second

class Look:
    """What World uses when the game has ps1=True. strict: False only warns about faults in the scenery."""

    def __init__(self, world, strict=True, draft=False):
        self.draft = draft                                  # Cut, but not looked at from all sides
        self.world, self.strict, self._scenery, self._materials = world, strict, [], {}
        self.size = world.frame.size

    # -- what World tells
    def know(self, name, **how):
        """A new material: colour, picture, lit, blend and more."""
        self._materials[name] = dict(how, kind=None)

    def owns(self, material):
        """Whether this may still choose how a material is drawn."""
        return material in self._materials and self._materials[material]["kind"] != "own"

    def dress(self, material, kind):
        """The material for this kind of thing: "scenery", "animated" or "shape". Used for two kinds, it is made twice."""
        if not self.owns(material):
            return material
        how = self._materials[material]
        if how["kind"] not in (None, kind):
            other = "%s (%s)" % (material, kind)
            if other not in self._materials:
                self.world.add_material(other, **{name: value for name, value in how.items() if name != "kind"})
            return self.dress(other, kind)
        if how["kind"] is None:
            how["kind"] = kind
            self.world.materials[material]["kind"] = kind       # ps1.wgsl draws it
        return material

    def scenery(self, path, material, solid, at, turned, scale):
        """The file to use for a model that doesn't move and has its light baked in, or None if this isn't such a model."""
        how = self._materials.get(material)
        if not path.endswith(".ply") or not how or how["kind"] == "own" or how["lit"] or how["blend"] not in (None, "cutout"):
            return None
        companions = self.world.frame.project.companions
        once = at is not None and len(at) == 3 and isinstance(at[0], (int, float)) and tuple(turned) == (0, 0, 0) and scale in (1, (1, 1, 1))
        file = self.world.frame.prefix + os.path.splitext(path)[0] + (".ps1.ply" if once else ".ps1 copies.ply")
        if file not in companions:
            if once:
                self._scenery.append((path, how["picture"], solid, tuple(at), file))
                companions[file] = lambda: self._prepared()[file]
            else:
                companions[file] = lambda: self._cut(path)
        elif once:
            raise ValueError("%s is already in the world: give a list of places to show it more than once" % path)
        return file

    def _near(self, path):
        return os.path.join(getattr(self.world.frame.project, "folder", ""), path)

    def _cut(self, path):
        """Copies, and models that are turned: cut into parts of one size, since the player can be near any of them. Twice the size bends a little, but copies cost speed."""
        from .build import say
        say("%s is only cut, not checked: several copies, or turned" % path)
        s = scenery.read(self._near(path))
        with tempfile.TemporaryDirectory() as folder:
            name = os.path.join(folder, "cut.ply")
            scenery.write(name, scenery.sew(scenery.split(s, np.full(len(s), scenery.SIZE * 2))))
            with open(name, "rb") as file:
                return file.read()

    def _prepared(self):
        """{file in the game: where it is on the disk}. All scenery together, since models can hide each other. Kept until something changes."""
        from .build import CACHE, say
        here = os.path.dirname(os.path.abspath(__file__))
        files = [os.path.join(here, "scenery.py"), os.path.join(here, "scenery.c")] + [self._near(f) for p in self._scenery for f in p[:3] if isinstance(f, str)]
        same = [(known.st_size, known.st_mtime_ns) for known in map(os.stat, files)], len(self._scenery), self.draft, tuple(getattr(self.world.camera, "eye", (0, 0, 0)))
        if self.__dict__.get("_known", (None,))[0] != same:         # Every file of the scenery asks
            self._known = same, self._look_up(files, CACHE, say)
        return self._known[1]

    def _look_up(self, files, CACHE, say):
        eye = getattr(self.world.camera, "eye", (0, 0, 0))
        height, step = getattr(self.world, "walking", (0, 0))
        mark = hashlib.sha1(json.dumps([self.draft, self.size, eye, height, step, [p[3] for p in self._scenery], [bool(p[2]) for p in self._scenery]]).encode())
        for path in files:
            with open(path, "rb") as file:
                mark.update(hashlib.sha1(file.read()).digest())
        for picture in (p[1] for p in self._scenery if p[1] is not None and not isinstance(p[1], str)):
            mark.update(picture.tobytes())
        base = os.path.join(CACHE, "scenery", mark.hexdigest()[:16])
        if not os.path.exists(base + ".json"):
            self._prepare(base, eye, height, step, say)
        with open(base + ".json") as file:
            self.report = scenery.Report(**json.load(file), blame=None, tied=None, seen=None)
        try:
            scenery.complain(self.report)
        except scenery.SceneryError as problem:
            if self.strict:
                raise
            say("the scenery has faults:", problem)
        if self.report.most > MOST_TRIANGLES:
            say("up to %d triangles of scenery in one picture: a PlayStation drew about %d" % (self.report.most, MOST_TRIANGLES))
        return {name: "%s.%d.ply" % (base, n) for n, (*_, name) in enumerate(self._scenery)}

    def _prepare(self, base, eye, height, step, say):
        from PIL import Image
        from .build import link
        say("the scenery is cut" + " and looked at from all sides" * (not self.draft))
        os.makedirs(os.path.dirname(base), exist_ok=True)
        parts, sees, uses, places = [], [], [], [np.array(p[3], float) for p in self._scenery]
        for (model, picture, _, _, _), at in zip(self._scenery, places):
            part = scenery.read(self._near(model))
            part.place += at
            parts.append(part)
            if not any(picture is u or (isinstance(u, str) and picture == u) for u in uses):
                uses.append(picture)
                image = Image.new("RGBA", (8, 8), "white") if picture is None else Image.open(self._near(picture)) if isinstance(picture, str) else picture
                sees.append(np.array(image.convert("RGBA"))[..., 3] > 127)
        solids = [(np.fromfile(self._near(p[2]), "<f4"), at) for p, at in zip(self._scenery, places) if p[2]]
        eyes = scenery.everywhere(solids, eye, height, step) if solids and height else np.array([eye], float)
        wide, high = max(s.shape[1] for s in sees), max(s.shape[0] for s in sees)
        see = np.stack([s[np.arange(high) * s.shape[0] // high][:, np.arange(wide) * s.shape[1] // wide] for s in sees])
        starts = np.cumsum([0] + [len(part) for part in parts])
        for part, start, scene in zip(parts, starts, self._scenery):
            part.layer[:] = next(n for n, u in enumerate(uses) if u is scene[1] or (isinstance(u, str) and u == scene[1]))
            part.origin += start
        whole, twice = scenery.apart(scenery.Surfaces.join(parts))
        if twice:
            spots = ", ".join("(%.0f, %.0f, %.0f)" % tuple(whole.place[n].mean(0)) for _, n, _ in twice[::max(1, len(twice) // 3)][:3])
            say("%d surfaces lay in exactly the same place as others and were moved a hair apart, for example at %s" % (len(twice), spots))
        scenery.BY_MIDDLE = 2
        if self.draft:                                       # Each model by itself, so that a change costs little
            files, many = scenery.draft(whole, eyes, starts.tolist(), places, os.path.dirname(base))
            say("a draft: %d surfaces, %d of %d models cut, but not looked at" % (len(whole), many, len(files)))
            for n, file in enumerate(files):
                link(file, "%s.%d.ply" % (base, n))
            with open(base + ".json", "w") as file:
                json.dump({name: value for name, value in scenery.UNSEEN(eyes)._asdict().items() if name not in ("blame", "tied", "seen")}, file, default=float)
            return
        cut, report = scenery.prepare(whole, eyes, see=see, tell=say, draft=self.draft, wide=self.size[0], high=self.size[1])
        for n, at in enumerate(places):
            mine = cut.pick((cut.origin >= starts[n]) & (cut.origin < starts[n + 1]))
            mine.place -= at
            scenery.write("%s.%d.ply" % (base, n), mine)
        with open(base + ".json", "w") as file:
            json.dump({name: value for name, value in report._asdict().items() if name not in ("blame", "tied", "seen")}, file, default=float)

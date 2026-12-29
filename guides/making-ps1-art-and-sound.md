# Making graphics and sound in the PlayStation style with an LLM

How to make streets, people and sounds with code, also with a language model. The person decides about the look; the LLM writes scripts, runs them, looks at the result and corrects it.

Why the rules are as they are: [ps1-style.md](ps1-style.md).

## Tools

| Tool | For | How the LLM uses it |
|---|---|---|
| Python with Pillow and NumPy | Pictures, light, checks | Scripts |
| [Crocotile 3D](https://crocotile3d.com) (paid) | Models and their projects | [crocotile/](../crocotile/README.md) opens it on a hidden screen and controls it through its debugging port |
| [figure.py](../crocotile/figure.py) | People with bones and movements | Turns a Crocotile project into a `.b3d` file |
| ffmpeg | Reading recordings | Called from Python |
| [spu.py](../lapix/spu.py) | The PlayStation's sound chip | Called from Python |
| `lapix check` and `play` | Mistakes, and playing the game with pictures | The command line |

Aseprite also works from the command line (`aseprite -b --script`), see [when to use it](#python-or-aseprite).

## Order of work

1. **Agree on a list** of what is needed: textures, models, sounds. Each with source, licence and size.
2. **Ask before downloading.** Only CC0 files, with the page's licence checked and written down (`SOURCES.md`).
3. **Make one small corner first**, with one person in it, and let the user judge it. Everything else copies its style.
4. Pictures, then models, then light, then people, then sounds. Each has a script, so a change never means starting over.
5. **Look after each step.** See [Checking](#checking).

## Pictures

**Every texture starts as a photo.** Drawing is only for writing (signs, prices, menus) and small added detail (buttons, a seam, grime, holes). A drawn shelf, window or lantern stands out next to photos at once.

### Finding photos

| Where | Good for |
|---|---|
| [Poly Haven](https://polyhaven.com), [ambientCG](https://ambientcg.com) | Surfaces that repeat: stone, plaster, wood, cloth, paving, leaves with holes. Both have an API with names and sizes |
| [Wikimedia Commons](https://commons.wikimedia.org) | Things from a real place: shop shelves, flats, doors, air conditioners, lanterns |
| [MakeHuman's assets](https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html) | Skin, hair, eyes, eyebrows |

1. On Commons, search with one to three words and the place, and show only CC0 photos: `Hong Kong red lantern haswbstatement:P275=Q6938433 filemime:jpeg`. Wait about 3 seconds between searches, or it answers with error 429.
2. Put the small previews side by side on one page and pick by eye. Titles say little.
3. Prefer photos taken from the front, in even light, with the whole thing in view and nothing before it.
4. Check the licence on the photo's own page. CC0 covers the photo, not brand names on things in it: choose parts where they can't be read once small.
5. Write file, page and licence into `SOURCES.md` in the same step as the download.
6. **Save useful finds** for later, too, even if they don't fit what you are looking for now. Give them names that say what they show, such as `hk_flats_laundry_aircons.jpg`. Look in that folder before searching again. A width of 1920 is plenty.

### From photo to texture

1. **Turn it to face the viewer.** Most photos are taken from an angle. Mark the four corners of the flat part and undo the perspective, so that straight lines stay straight. Stretching the four corners evenly (Pillow's `QUAD`) isn't enough: it bends lines. Skip very steep angles, because the far side gets blurry. For a round thing, such as a lantern, unroll its front instead.
2. **Cut.** A wall shows 2 to 4 metres; a window, door or shelf fills its tile.
3. **Shrink** to 128 x 128 (`LANCZOS`) and sharpen a little, because shrinking makes photos soft.
4. **Fit the brightness and colour** of this one photo, and add grime in soft spots with stains running down. That hides repeating.
5. **Add writing or detail**, if it needs any, with real fonts. Let some of the paint flake off.
6. **Grade**, the same for all pictures: see below.
7. **16 colours** without dots, then 5 bits for each colour. The console adds the dots itself.

```python
# Step 1. corners: top left, top right, bottom right, bottom left, in pixels of the photo
for (x, y), (u, v) in zip(corners, ((0, 0), (W, 0), (W, H), (0, H))):
    rows += [[u, v, 1, 0, 0, 0, -x * u, -x * v], [0, 0, 0, u, v, 1, -y * u, -y * v]]
    wanted += [x, y]
flat = photo.transform((W, H), Image.PERSPECTIVE, tuple(np.linalg.solve(np.array(rows, float), wanted)), Image.BICUBIC)

# Step 7
small = picture.quantize(16, Image.MEDIANCUT, dither=Image.NONE).convert("RGB")
colours = (np.asarray(small).astype(int) >> 3) * 255 // 31
```

A window at night is the photo of a dark window: what is dark in it becomes the colour of a lamp, and its frame and bars stay.

### One colour grade

Photos from different places have different light. One shared grade makes them belong together:

- Dark parts get a tint, bright parts another. For an evening: cool blue for shade, warm for light.
- Less colour everywhere, so that lamps and signs are the loudest things.
- Pictures move a quarter of the way to a common brightness, except things that give light themselves.
- Choose the lamps, sky and fog to match: warm light, cool shade.

It is one function with one set of numbers, called for every texture just before step 7. Another evening or district is another set of numbers. The grade is in the textures and the light, not a filter over the screen, which the PlayStation didn't have.

### The sky

PlayStation games had no real skybox. They used one colour, a gradient, or a small flat picture that moved as the player turned, and fog to hide where the world ended. A photo of the sky all around works too, such as the "pure sky" pictures of [Poly Haven](https://polyhaven.com/hdris) (CC0, already seamless): shrink it to 256 x 128, grade it and lower it to 16 colours like everything else. `world.add_sky("art/sky.png")` shows it. The fog should have the colour of the haze.

### Python or Aseprite?

Cutting, straightening, grading and lowering colours belong in the script: one changed number updates every texture. Aseprite is for touching up single pixels by hand, such as an edge, a seam or a small letter. Save such work as its own file and let the script read it, or the next run overwrites it.

### Tiles

All tiles go into one picture, 8 x 8 of them, because a frame only has names for so many pictures. Holes, as in leaves, are fully see-through or not at all.

For a face, bend the skin photo around the head: 100 degrees to both sides, from chin to hairline. Eyes and eyebrows are photos as well. Eyes and mouth must be strong enough to survive at 128 pixels: the iris fills about half of the eye, with white on both sides. **Give the white and the pupil fixed places among the 16 colours.** They are so few pixels that they otherwise get none, and the eyes turn into dark holes. Look at the face from close up after every change.

## Models

```python
model = Model("art/city.png", PLACE, 128, (1024, 1024))
model.quad([bottom_left, top_left, top_right, bottom_right], "plaster", colours)     # as seen from the front
model.build("corner", "models")
```

- **Not blocky** means shapes, not more triangles: roofs that curve, balconies, awnings, pipes, cables, roots, things standing about. Round things get 6 to 8 sides.
- 8 units are a metre, and one tile covers 3 metres. Keep this the same everywhere, or pictures look different in size.
- **Use what an old console could draw:** about 2,200 triangles of scenery in view and 360 for a person.
- Write helpers first (`surface`, `box`, `lathe`, `pipe`), then describe the place with them.
- **No flicker:** a surface must not stand halfway inside another or lie exactly on it. Signs hang 0.1 or more in front of a wall.
- **No lines between surfaces:** let neighbours meet exactly, edge on edge. Lapix then gives them the same corners. It can't repair a gap in the model itself, so let walls reach a little below an uneven ground.
- **What can be seen is solid**, unless it is thin or out of reach. See below.
- Fit the tile to the thing: a photo of a door goes on a door once, not repeated over a wall.
- Add a `draft` way without Crocotile 3D, which takes a second instead of a minute.

### Uneven ground

A street that is perfectly flat looks like a floor. Let it sink and rise a little, more where trucks drive, and slant it towards the gutter, so that it is clear where the water goes: the lowest line is the gutter, and it falls towards a grate.

- Keep the heights in **one** table. The model, flat effects, shadows, reflections and people all ask it, or something will hover or sink.
- Keep it level where something stands or where puddles and manhole covers lie. Water is always level.
- 10 cm up or down is plenty. Walking has to stay smooth.
- Walls, posts and kerbs reach down to the lowest point.

### A whole city

1. Draw the map as a table: rectangles with a height, and stairs or slopes between two heights. Everything is made from this table: the model, the map in the phone, the names of places.
2. Fill the squares beside the ways by rule (houses, woods, water). Then the map is closed without extra work.
3. Prove that the player reaches every square and nothing else, before any detail is made.
4. Walk through it in simple shapes with a few colours of light. Distances, heights and views are cheap to change now and expensive later.
5. On a hill, back walls go down as far as somebody below can look up at them.
6. Then finish one place after the other, and replace its simple shapes.

### Dressing a place

- Write everything on a wall in the wall's own measures: along it, up, and out into the street. Then one shop function serves all directions.
- Collect the lamps first, then build. Give many small lamps less than half the strength of a street lamp, or the place turns white.
- Paint what lies flat on the ground, such as a crossing or a drain, into the ground's picture. Pieces on top of it break up.
- Give furniture another colour than its floor.
- Rooms can lie far away from the city as a model of their own. A door fades to dark, moves the player and fades back.

### Making places different

A big map turns into the same street everywhere unless you plan against it.

- **Give each place its own set of pictures:** two grounds, two walls, two lower walls, windows, doors and trims, all from other photos than its neighbours'.
- **Give each place its own colour of light** and its own kinds of windows, and mix two styles of house along a street.
- **Give each place a landmark** seen from its entrance: a chimney, a bridge, a temple gate, a cabin on a rope.
- **Furnish by use.** Ask who is here in the evening and what they use: umbrella tables by the river, shared bicycles at a crossing, ping-pong in a yard. Put it at the edges or in groups, and keep the ways free. An empty square needs a few such groups, not many single things.
- **Look at one picture of every place side by side.** If two could be swapped without anybody noticing, one isn't finished.

### The edge of the map

The player must never see where the world ends. Close each view with something that belongs there: a house front, a gate, a wall a few steps into an alley, stairs that turn. Fog and a skyline cover what is far away, not a gap close by.

`lapix check` looks out in all directions from everywhere the player can stand, and names the places from which nothing is in the way.

### Solid things

A player who walks through a table stops believing in the place.

- Quads are solid by themselves. Leave out (`solid=False`) cloth, signs, cables and other thin things.
- Round and detailed things get a simple invisible shape instead: `model.block(at, radius, height)`. It is smoother to walk around and quicker.
- People and other models that move are solid without doing anything.
- Lapix looks for what the player could walk through when it checks the game, and names the places. `first_person(..., ghosts=True)` turns that off for games that want it.
- Also play a test that walks into every kind of thing, and into people from all sides.

### Placing things

Every object needs a place that makes sense and a reason to be there. Before adding one, ask:

1. **What holds it?** Nothing floats. A pot stands on a floor, a sign hangs on a wall, an awning's supports reach the wall itself, not where the wall is one floor up.
2. **Where does it lead?** Every cable, rope, pipe and rail ends at something: a pole, a hook, an arm on a wall, the ground. Overhead cables need poles. This goes for strings of lanterns too.
3. **Is the place free?** An air conditioner doesn't hang on a sign, and a pipe doesn't run through a balcony. Keep a list of what already hangs on a wall, or leave places out for it.
4. **Would somebody put it there?** Air conditioners sit below windows, washing hangs where a person can reach it, stools stand around a table.
5. **Is it too much?** Leave some walls and windows empty. If each has something, nothing stands out and the place looks random. About one in four empty is a start for a busy street; quieter streets need more.
6. **Is it closed?** Every side of an object that the player can see needs a surface: top, bottom, back and ends. Surfaces are only drawn from the front, so an open bottle or jar shows through to what is behind it. Close bottles, jars, posts and pipe ends by default in the helper that makes round things, and leave one open only if something else covers it. Boxes need a bottom if they can be seen from below, walls and rocks an end, roofs a back. Remember views from stairs and roofs.

Random placement needs these rules most, because nobody looked at each result. Lapix finds much of it:

| Fault | Found by |
|---|---|
| Things that nothing holds | `lapix check` |
| Missing ends, bottoms, lids and backs, from everywhere the player can go | `lapix check` |
| Two things in the same place | `with model.thing("air conditioner"):` around what belongs together |
| Cables and pipes that end in the air | `model.ends(first, start, end)` in the function that makes them |

The last two stop `model.build()`, or are listed by `model.faults()`. They can't tell whether a place makes sense or is too full: that needs [a look](#reviewing-a-place).

### Light

Light is worked out for each corner and stored as its colour. For every lamp: colour x strength x (0.22 + 0.78 x how straight it hits) x (1 - distance / reach)^1.3, plus a dim blue from the sky. Corners near the ground are darker. Night scenes work best with few, warm lamps and cool shade between them.

Surfaces have to be small enough for this, about 3 metres, because light only changes from corner to corner.

### People

- About 360 triangles: rings of 8 corners joined into tubes for body, arms and legs, and a shaped head.
- Bones for hip, spine, chest, head, arms, hands, legs and feet. Corners at elbows and knees follow two bones.
- Movements are written as angles over time. Walking is 8 poses for thigh, shin and foot, with the other leg half a turn later. Hips and chest turn against each other.
- Standing still must move a little too: breathing and shifting weight.
- A dark spot under the feet, and for main people an outline lying on the ground. See [Shadows](ps1-style.md#shadows).
- Eyes blink every 2 to 4 seconds for about 7 pictures, and the mouth opens and closes while they talk. Make each as the same face with one small part changed **in the same palette**, give them to `add_model(looks=...)` and swap them with `paint()`.
- Make simpler faces for further away: average the photo down to 24 x 24 and 12 x 12 dots, then set brows, eyes and mouth dot by dot, darker than they are. Swap them by distance, with a small gap between coming and going so that they don't jump back and forth. [Why, and how large](ps1-style.md#faces-from-further-away).

#### Many people

- Make a few bodies from one builder with numbers for shoulders, hips, belly, stoop, hair and what they carry. Give all pictures the same layout. Then any body can wear any picture, and a new person is only a picture and a size.
- Use photos of faces of different ages. Bring them to the same brightness and contrast first, or people from different photos don't belong together. Give each person their own skin tone, eyebrows and eye size.
- **One photo can give several faces.** Move eyes, brows, nose, mouth and jaw by a few dots, and change age and skin. Also change the head's shape and the hair for every main person: at a distance, hair and outline are all one sees.
- **Cut clothes from photos of real garments,** with front, back and sleeve apart, so that zips, collars and patterns are where they belong. Plain cloth with drawn buttons looks like paper.
- Put everybody side by side with the same light. Two that look like siblings by accident need another hairstyle or another coat.
- Hair is a second shell. Let it stand off the head by the same amount at every height, and look at it from behind: a flat triangle cuts through a round head.
- Draw everybody from three sides, standing, walking and sitting, before building the game.
- Let people walk by a timetable, and find their ways while the game is built. Keep the rules of a day in a file that doesn't need the game, and test whole days with it in a second.
- Write a cutscene as a Python generator, where each `yield` waits for the next picture.
- People are lit by the world's plain light, scenery by lamps painted into its corners. Compare their brightness in the game.

### What moves and shines

A place without movement looks dead. Before a map is finished, ask what moves there: wind, water, light, steam, animals. [The list of effects](ps1-style.md#everything-the-chips-can-do) shows what is possible; use what the place gives a reason for.

- **One small sheet for all added effects**, in shades of grey, with the colour in the models' corners. Eight pictures of 64 x 64 are enough for steam, reflections, pools of light, rain, splashes and water.
- **A shadow starts at the feet.** Look at it from above and from the side: where feet and shadow meet, there must be no gap. Remember that the top of a picture is `v = 0`, or the shadow lies upside down with the head at the feet.
- **A reflection moves with the eye, but its shape belongs to the ground.** A lamp on wet ground is seen where a mirror would show it, so it does follow the player. To look real, it must break up and change on the way: long and strong in puddles, weak on uneven stones, gone where a roof keeps the ground dry. Draw each one in a few pieces and size each piece by how wet its place is.
- **Shine lies on the surface.** A glow that hangs in front of a window or beside a jar is seen from the side. Light only the glass of the window, and lay the shine of a jar flat on the side that mirrors the lamp. Look from at least two directions.
- **Very dark colours fall apart.** With 32 steps, a faint orange that fades out turns green and then red. Keep such surfaces almost grey.
- **Move what hangs by its top.** Put the middle of the model where it is fastened, then a few degrees of turning are enough. Give each copy another moment, or all move like one.
- **Turn slow things only every second picture.** Nobody sees it.
- **Light is several things at once:** glow, cone, pool on the ground, patch on the wall and reflection. When a lamp flickers, all of them do.
- **Flicker rarely.** Long calm, then two or three quick breaks. Constant blinking is tiring.
- **Rain stays around the player** in squares that repeat, never under roofs. If it rains, it is heard too, and the ground is wet.
- **Stains** have to run down from something, and must not look like blood: brown, not red.
- **Work out how big far things are.** The picture is 240 pixels high, so at 330 units away 9 units are 4 pixels, and the bright middle of a glow only one.
- **Lights far away** need `add_material(fog=False)`, or the fog hides them.
- **Count the see-through surfaces.** They cost the console most, since each pixel is read and written again. Standing inside a light cone is the worst.

### Things that people can move

Build cars, stalls, trees and lamps as models of their own around 0, 0, 0, and keep a list of where they stand. Then a person can move them in the [frame editor](editor.md#a-frame-that-a-script-makes) while a script goes on making the rest.

- Join them into the scenery only when the game is built. Each corner then gets the light of its place, and hundreds of things cost no extra models or loading time.
- Let each thing bring its own lamps. A moved lamp takes its light along, and only the parts of the map within its reach are built again.
- One model for all directions, turned where it stands. Three variants of a tree are enough.
- What stands somewhere decides what is blocked. Work out the squares that nobody can cross from the models, not from a list by hand.

## Sound

From CC0 recordings ([Freesound](https://freesound.org), and [notes of a guzheng and a xiao](https://github.com/sparklecatta-lang/XSXB-Band-Samples)):

| Kind | How |
|---|---|
| Backgrounds | Find the most even stretch, 2 to 13 seconds at 5 to 22 kHz, and let its end melt into what came before its start. Play it twice on each side at different times, so that it sounds wide and long |
| Short sounds | Find each step by its loudness, cut 0.3 seconds, fade out |
| Plucked notes | About one recorded note for each few notes needed; the chip changes the pitch. Correct notes that are out of tune |
| Blown notes | Loop a whole number of waves, so that the note can be held |
| Music | Written as lists of (beat, note), in the scale of the instrument |

Then everything goes through `Spu`, with one reverb. Low rates for dull sounds save the most memory.

```python
from lapix.spu import Spu
chip = Spu("Hall")
note = chip.sample(numbers, rate=22050, base=62)
chip.play(note, at=0, note=66, volume=0.4, pan=0.3)
chip.write("music.wav", 8)
```

## In the game

### A phone in the hand

- Make hand and phone as a model that swings up in about half a second, screen dark, and light the screen when it is there. The model gives the movement, and panels in front of it give sharp dots.
- Paint each app as one picture for the whole screen, and put on top only what changes: a mark, rows of text, small pictures.
- Letters of 12 pixels need room. Measure every text against its box in a test, in both languages.
- Hide other boxes while the phone is up, or they lie across it.
- Keep money, orders, chats and rides in a file that doesn't need the game. Then a test can try every app, meal and ride in a second.

### Loading time

- Measure each step before changing anything. Most of the waiting is often for things done twice.
- `still=True` for the parts of a big map. They load when they are first shown.
- `ps1="draft"` while building, and the full look before handing it over.
- After making something faster, look at the game again.

## Checking

| What | How | Time |
|---|---|---|
| One model | The Library in the editor, from several sides | a second |
| Mistakes in the game | `lapix check game.py` | a second |
| Walking through things | `lapix check game.py`, and a playthrough that walks into them | a minute |
| Seeing past the edge of the map | `lapix check game.py` | ten seconds, once per change |
| Bending, flicker and lines between surfaces | By itself when the game is built | up to half a minute |
| How it looks | `lapix play game.py look.py` saves pictures | a minute |
| Speed | Many copies of the scene on the real graphics card. `lapix play` draws in software, so its speed says nothing | a minute |
| Sounds | Loudness, tuning, the step where a loop repeats, memory | a minute |

### Reviewing a place

Do this before showing a map to anybody, and again after every change to where things stand:

1. Run `lapix check` and repair what it names.
2. Take pictures of every part, from the ground and from above, also upwards, backwards and from the far end.
3. Go through them one object at a time with the six questions of [Placing things](#placing-things). Follow each cable to both ends.
4. Then look at the whole picture: is it too full anywhere, or are there bare stretches? Does the eye find the way?
5. Look at people from close up, face first.

**An LLM can't hear.** It can measure sounds, but a person has to listen. It also sees single pictures, so a person should walk around and look for movement that seems wrong.

## Mistakes to avoid

- **Trusting a playthrough that only looks at rules.** It can pass while the player is below the ground. Start every playthrough with `expect(ask("lapix.player.on_ground"), ...)`, and look at its pictures.
- **Filling a big map with the same few textures and faces.** It is the first thing a player notices. See [Making places different](#making-places-different).
- **Looking only from where the test walks.** A playthrough can pass while the player finds bent and flickering surfaces within minutes. Look from very close, and compare pictures one small step apart.
- **Drawing what could be a photo.** Bottles, windows and lanterns drawn by a script look like another game.
- **Trusting a texture on its own.** Paving that looks fine as a tile becomes asphalt in a street if its joints are too faint. Judge textures in the game.
- **Placing by chance and not looking.** Check each object in the pictures.
- **Repairing one scene by hand.** Put the repair into the tool, so the next scene has it too.
- **Trusting a check that finds nothing.** Test a check with a scene that is known to be bad.
- **Guessing what the style is.** Read the sources first.
- **Making sounds from formulas** when the originals were recordings.
- **One name for two things.** Lapix can't find this before the game runs.
- **Corners the wrong way round** make a surface invisible, without a message.
- **More detail in the picture** when the shape is the problem.

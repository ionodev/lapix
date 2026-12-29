# How the PlayStation look and sound work

What the first PlayStation did, how Lapix copies it, and where it differs. To just use it, read [The PlayStation look](ps1-look.md). To make pictures, models and sounds for it, read [making-ps1-art-and-sound.md](making-ps1-art-and-sound.md).

The numbers in brackets are the [sources](#sources) at the end.

## Graphics

The code is in [ps1.py](../lapix/ps1.py), and the engine's shader [ps1.wgsl](../engine/src/ps1.wgsl).

| The console | What you see | In Lapix |
|---|---|---|
| 320 x 240 was the usual size [1] | Big pixels, 4:3 | `ps1=True` sets the size, fullscreen keeps the shape |
| The geometry chip gives corners as whole pixels [2] | Models tremble when the camera moves | The vertex shader rounds each corner to a pixel |
| Triangles are filled without perspective [1, 4] | Pictures bend on big surfaces | `uv` is multiplied by the depth ratio, which cancels the graphics card's perspective |
| Colour = picture x corner colour / 128, so 128 is normal and 255 almost twice as bright [1] | Strong, warm light near lamps | The same sum, on 5 bit colours |
| A 4 x 4 pattern is added, then each colour is cut to 5 bits [1] | Fine dots in soft shades | The same pattern, in the pixel shader |
| Small pictures of 16 colours from a palette [1] | Few, chosen colours | The pictures are made that way |
| Fog by swapping palettes, 16 steps for a whole surface [3, chapter 9] | Fog that jumps from surface to surface | 16 steps, by the depth of the surface's middle |
| See-through only in fixed ways, such as half and half or added [1] | Flat shadows, glows | `blend="picture"` is half and half, `blend="add"` adds |
| Three lights with one direction each, and a colour all around [2] | Simple shading on people | The three strongest lamps for each person, in the vertex shader |
| Light on scenery was often painted into its corners | Pools of light that cost nothing | Baked when the model is made |

There is no smoothing of pictures and no light for each pixel.

### Everything the chips can do

This is the graphics chip's whole list of drawing commands [1], so every effect of every game is made of these:

- Triangles and surfaces with four corners, in one colour or a colour for each corner, with a picture or without
- Lines, also with a colour at each end
- Rectangles that aren't turned: letters, sprites, menus
- Pictures with 16 colours, 256 colours or 15-bit colours, multiplied by a colour or left as they are, and repeated in a window
- Four ways to see through: half and half, added, **subtracted**, and a quarter added
- A dither pattern, and a mask that protects pixels
- Copying a part of the video memory, filling it, and drawing into any part of it, so a finished picture can be used as a texture
- 256 to 640 pixels across, 240 or 480 down, and 24-bit colours for video

The geometry chip adds three lights, one colour all around and fog [2]. Everything else was the processor moving corners. Lapix can do these:

| Effect | How games did it |
|---|---|
| Light on scenery | Painted into corners and pictures |
| Glows, light cones | Added pictures and shapes that fade by their corner colours |
| Flickering lamps | The added parts, and light on nearby walls, switched together |
| Wet ground | A stretched, added copy of each lamp where a mirror would show it |
| Puddles | Half see-through picture of the sky |
| Highlights on glass and metal | A small added picture halfway between eye and lamp |
| Rain | Lines or thin shapes that repeat around the camera, and splashes of a few pictures |
| Steam, smoke | A few sprites that grow and fade |
| Running water | A picture that slides |
| Cloth, leaves, lanterns | Turned a few degrees, or corners moved |
| Shadows | See [below](#shadows) |
| Eyes and mouths | Small pictures copied over the face's own |
| Changing light, such as a television | Other palettes or corner colours |
| Red lamps on far towers | Sprites switched on and off |
| Fades | A see-through surface over the picture |
| Letters and menus from pixels | See [below](#text-and-menus): `add_textbox`, `add_menu` |

### Look at the real thing first

**Before anything is modelled or gets a texture, find photos of the real thing and look at them.**

1. Find photos from several sides: for a car the side, the front and the back. Choose what really stands in the place where the game plays.
2. Take shape and proportions from the photos: outlines, how round or angular it is, how large its parts are compared with each other. Not from memory. A modern car made from memory came out as a box.
3. Photos that are only looked at may have any licence, but nothing of them goes into the game.
4. Compare the finished model with the photos, side by side, before it goes into the game.

### Making textures

1. **Textures are made from photos.** They may be cut out, combined, straightened, recoloured and edited in any way.
2. **Drawing is only for touch-ups.** A touch-up is a small fix on top of a photo that is already there: hiding a seam, adding dirt, wear or a shadow, cleaning up a cut-out edge, or adjusting colour and light. If you can tell what an object is only because somebody drew it, that is not a touch-up, and the object has to come from a photo.
3. **Lettering on signs and painted lines on the road** may be added by hand.
4. **Every texture that repeats tiles without a visible seam**, in each direction in which it stands beside itself.
5. **A photo keeps its real size.** Never put it on a surface larger than what it shows. Oranges as large as heads and a door photo stretched to a gate look wrong at once. A repeating brick, tile or board has at least 8 dots, and neighbouring walls with the same picture have the same scale.
6. **Single things are cut out.** A tool, a pot or a book comes without the background of its photo, and a round thing gets a round picture.
7. **No photos taken at an angle.** Straighten them, or take another one.

### Before a model goes into the game

- Can one tell in a second what it is? If not, change it or leave it out.
- Does the texture fit this kind of thing? A cardboard box is made of cardboard.
- Has it the parts of the real one? A crate has boards, corners and an inside.
- Does it overlap anything: beams, handrails, doors, notices? Does it float or sink in, also on slopes and stairs? Can one walk through it?
- Does the same thing stand in sight already? The same object or notice twice in one view needs a reason.

### The television

The video cable blurred sideways, colours more than brightness, and the beam drew each pixel as a small soft spot, in lines with dark gaps. `lapix.crt(1)` copies that over the finished picture.

### Shadows

Shadows weren't worked out for the scene. What stands still had its shade painted in. What moved got one of these:

| | Used for | Cost |
|---|---|---|
| A dark, half see-through spot under the feet | Nearly everybody: people, enemies, vehicles, things that are thrown | One surface |
| A picture of the figure lying on the ground | Main people | One surface, and a few small pictures |
| The model drawn again, flat and dark | Main people in games with few of them | A second figure |

Small things, scenery and crowds usually had none.

`figure.posed()` gives a model in any moment of a movement, from which such outlines can be drawn.

### Text and menus

- Letters were pictures drawn pixel by pixel, usually 8 x 8 to 16 x 16, with hard edges. Chinese and Japanese used 12 or 16 pixels. A smooth font made small doesn't look like it: use a real pixel font, at exactly its own size.
- Two or three colours for each letter: the letter, and a hard shadow or outline one pixel away.
- Everything stands on whole pixels of the 320 x 240 picture and is never scaled in between.
- Boxes are flat or shaded from corner to corner, half see-through, with a thin border.
- Text often appeared letter by letter, with a small sound.
- A television hid the edges, so keep text about 16 pixels away from them.
- Western letters were often drawn bold, with lines two pixels wide, because thin ones got lost on a television.
- While a menu was open, the game stood still behind it, darker.

`world.add_textbox()` and `world.add_menu()` do all of this, in every game and not only with `ps1=True`. The font is [Fusion Pixel](https://github.com/TakWolf/fusion-pixel-font), 12 pixels, under the Open Font License. It is a modern font of the right kind, not one from a console: original fonts belong to Sony or the studios, and copies of them can't be shipped. `tools/pack_font.py` makes its Western letters bolder.

### Faces from further away

A console picks one dot of a texture for each pixel and leaves out the rest. A face of 128 dots that covers 18 pixels loses six of every seven rows, and the eyes with them. Smoothing the texture would be modern. Games drew the thing again, simpler, for further away:

| Height of the head on the screen | Face |
| --- | --- |
| over 28 pixels | the full one, 128 x 128 |
| 10 to 28 pixels | 24 x 24 dots, with larger and darker eyes, brows and mouth |
| under 10 pixels | 12 x 12 dots: two eyes and a mouth |

On a screen 240 pixels high, a head 2.6 units tall covers about 430 / distance pixels.

### Why surfaces bend and flicker, and what Lapix does

The console had no depth buffer. A game sorted whole triangles by one depth, usually their middle, and drew from back to front. Sony's manual describes the faults this gives as the "Z-Sort Problem" [3, chapter 10]. A small sign on a big wall is sorted wrongly as soon as the wall's middle is nearer than the sign's. Games hid this by hand, scene by scene.

So that nobody has to repair each scene, [scenery.py](../lapix/scenery.py) does it whenever a game is built:

1. **Sort by pixel.** This is the biggest step away from the console, on purpose. The depth of each corner still comes from the graphics card.
2. **Cut big surfaces** where the player can come close. A picture bends by how much the depth changes within one surface, so small surfaces hardly bend. PlayStation games did this too.
3. **Give neighbours the same corners.** Where a small part ends in the middle of a long edge, rounding to whole pixels moves its corner off that edge, and what is behind flickers through as a line. Lapix finds each such corner and makes it a corner of the neighbour too.
4. **Sort hidden surfaces back.** Paving that goes on under a kerb touches the kerb's front from behind. There both are equally far away, and rounding decides which one shows, as a row of dots. Lapix finds surfaces that end in another's face from behind and that the player never sees, and sorts them one step back. Doing this with visible ones made other places worse.
5. **Use true perspective right next to the camera**, where a game would have cut ever smaller pieces.
6. **Bring what lies on something else forward** by about a pixel of depth. Rounding to whole pixels tilts surfaces a little, so a rug 0.1 above the floor would otherwise flicker.
7. **Look at the result** from many places the player can reach, and again after a tiny step, because flicker only shows in movement. A scene that stays bad isn't built.

The forward step is a constant added to 1 / depth, not to the depth itself. One pixel of slope is a constant in 1 / depth, so the same number fits near and far. A constant in depth was too much near the camera and too little far away.

### Limits of the console

| | Limit |
|---|---|
| Video memory | 1,024 KB [1] |
| Triangles in a picture | 3,000 to 6,000 at 30 pictures a second, from [6] |

## Sound

The code is in [spu.py](../lapix/spu.py). It works out the sound chip number by number and writes `.wav` files, so the game itself only plays files.

| The console [5] | What you hear | In Lapix |
|---|---|---|
| Samples in blocks of 16 bytes for 28 numbers, with 5 filters to choose from | A little grain | Every block is packed with the filter that fits best, and unpacked again |
| 512 KB for all samples and the reverb | Short pieces that repeat | Counted, and an error above it |
| 24 voices at 44,100 Hz | Few sounds at once | Counted, and an error above it |
| Pitch with a 4 point curve from a fixed table | Low samples sound soft and dark | The same table |
| Attack, decay, sustain and release for each voice | One sample serves many notes | Smooth curves instead of the chip's steps |
| One reverb for all voices, at 22,050 Hz | The well-known roomy sound | The same sums, with Sony's "Room", "Studio" and "Hall" settings |

Games of the time used **recordings**: single notes of instruments and short loops, lowered to 11 or 22 kHz to fit. Sounds made from formulas also pass through the chip, but don't sound like those games.

## Not like the PlayStation

- 60 pictures a second.
- Sorting by pixel, and perspective next to the camera, as above.
- Models that move aren't cut or checked, and simple shapes such as `add_box` don't bend.
- Glows are added a little weaker over bright places.
- Volume curves are smooth.
- Finished sounds are `.wav` files, so the 512 KB and 24 voices are checked for each file when it is made, not while playing.

## Sources

1. [psx-spx, Graphics Processing Unit](https://psx-spx.consoledev.net/graphicsprocessingunitgpu/): all drawing commands, colours, dither pattern, palettes, see-through modes, video memory. The most exact source
2. [psx-spx, Geometry Transformation Engine](https://psx-spx.consoledev.net/geometrytransformationenginegte/): corners, lights, fog
3. [Sony, Run-Time Library Overview 4.7](https://psx.arthus.net/sdk/Psy-Q/DOCS/LibOver47.pdf): chapters 8 to 10, how games were meant to use the chips, with fog by palettes and the sorting problem
4. [Rodrigo Copetti, PlayStation Architecture](https://www.copetti.org/writings/consoles/playstation/): the best first read, with pictures
5. [psx-spx, Sound Processing Unit](https://psx-spx.consoledev.net/soundprocessingunitspu/): sample format, pitch table, reverb and its settings
6. [Wikipedia, PlayStation technical specifications](https://en.wikipedia.org/wiki/PlayStation_technical_specifications): 90,000 to 180,000 textured triangles a second
7. [Fabien Sanglard, Doom on the PlayStation](https://fabiensanglard.net/doom_psx/): how one real game got around the bending

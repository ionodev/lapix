# Pictures, models and sounds

For games in the look of the first PlayStation. [Why it looks like that](ps1-style.md).

## Pictures

Free photos for textures: [Poly Haven](https://polyhaven.com), [ambientCG](https://ambientcg.com) and [Wikimedia Commons](https://commons.wikimedia.org). `lapix assets find WORDS` searches Poly Haven and Commons, and notes source and licence.

1. **Turn it to face the viewer.** Mark the four corners of the flat part and undo the perspective.
2. **Cut.** A wall shows 2 to 4 metres. A window, door or shelf fills the picture.
3. **Shrink** to 128 x 128 and sharpen a little.
4. **Grade** all pictures alike: cool dark parts, warm bright ones, less colour everywhere. Photos from different places then belong together.
5. **16 colours** without dots, then 5 bits for each colour. Lapix adds the dots.

```python
import numpy as np
from PIL import Image

W = H = 512
photo = Image.open("wall.jpg").convert("RGB")
corners = (120, 80), (900, 130), (880, 700), (140, 760)           # Top left, top right, bottom right, bottom left
rows, wanted = [], []
for (x, y), (u, v) in zip(corners, ((0, 0), (W, 0), (W, H), (0, H))):
    rows += [[u, v, 1, 0, 0, 0, -x * u, -x * v], [0, 0, 0, u, v, 1, -y * u, -y * v]]
    wanted += [x, y]
flat = photo.transform((W, H), Image.PERSPECTIVE, tuple(np.linalg.solve(np.array(rows, float), wanted)), Image.BICUBIC)
small = flat.resize((128, 128), Image.LANCZOS).quantize(16, Image.MEDIANCUT, dither=Image.NONE).convert("RGB")
Image.fromarray(((np.asarray(small).astype(int) >> 3) * 255 // 31).astype("uint8")).save("wall.png")
```

- Holes, as in leaves, are fully see-through or not at all.
- A photo keeps its real size: a brick is as large on the wall as in life.
- `world.add_sky("sky.png")` shows a photo of the sky all around, 256 x 128. Give the fog the colour of its haze. A skybox of six pictures works too: `sky_front.png`, with `right`, `back`, `left`, `up` and `down` beside it. In a level choose the front one, in Python give `add_sky()` a dictionary of the six.

## Models

Any program that writes `.ply` or `.obj` will do, `.b3d` for those that move. 8 units are a metre. Models for the PlayStation look get their light painted into the corners, which `.ply` keeps. [crocotile/](../crocotile/README.md) makes such models with code.

- About 2,000 triangles in view, and 360 for a person. Round things have 6 to 8 sides.
- Surfaces are drawn from the front only. Close what can be seen from behind or below.
- Neighbours meet exactly, edge on edge. A sign hangs 0.1 in front of its wall, not on it.
- Light only changes from corner to corner, so cut large surfaces to about 3 metres.
- Close every view with something that belongs there. `lapix check` names the places from which one sees past the end of the world, things that nothing holds, and what one could walk through.

## People

- Rings of 8 corners for body, arms and legs, and a shaped head. Corners at elbows and knees follow two bones.
- Standing still moves a little too. Walking is 8 poses, one leg half a turn after the other.
- Blinking and talking are the same face with a part changed: `add_model(looks=[...])` and `paint()`.
- Further away, faces need larger and darker eyes, or they vanish. [How large](ps1-style.md#faces-from-further-away).
- `shadow=0.5` lays their shadow on the ground.

[The example with people](../examples/people) has two figures to look at and to use.

## Sounds

[Freesound](https://freesound.org) has free recordings. `lapix.spu` makes them sound like the console's chip: short samples at 11 or 22 kHz, played at other pitches, with its reverb.

```python
import wave
import numpy as np
from lapix.spu import Spu

with wave.open("note.wav") as file:                      # One recorded note, 16 bits, one channel
    numbers = np.frombuffer(file.readframes(file.getnframes()), "<i2") / 32768
    rate = file.getframerate()
chip = Spu("Hall")
note = chip.sample(numbers, rate=rate, base=62)          # It is a D
chip.play(note, at=0, note=66, volume=0.4, pan=0.3)
chip.play(note, at=0.5, note=69, volume=0.4, pan=-0.3)
chip.write("music.wav", 8)
```

For a background, find an even stretch of 2 to 13 seconds and let its end melt into what came before its start.

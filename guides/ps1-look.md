# The look of the first PlayStation

```python
game = Game("Evening", 960, 720, ps1=True)
```

That is all. 3D worlds are then drawn at 320 x 240 pixels the way the console did it. Take `ps1=True` out, and the same game has 960 x 720 pixels and the modern look.

```python
from lapix import *

game = Game("Evening", 960, 720, ps1=True)
world = World(game.frame, background=(74, 60, 66), fog=(90, 400), far=900)

stone = world.add_material("stone", picture="art/street.png", lit=False)
skin = world.add_material("skin", picture="art/people.png")
street = world.add_model("Street", "models/street.ply", material=stone, solid="models/street.solid")
world.add_model("Seller", "models/seller.b3d", at=(-20, 0, 50), material=skin, animated=True)
world.add_light("Lamp", (0, 40, 20), (255, 180, 100), 90)

world.camera.look((0, 14, -30), (0, 14, 40))
world.first_person(street, height=14, step=4)
```

| In your game | On the PlayStation |
|---|---|
| `lit=False`, a `.ply` model | Scenery with the light painted into its corners, as [crocotile/](../crocotile/README.md) makes it. Cut and checked, see below |
| Other materials | Lit by the three strongest lamps. The first eight `add_light` lamps count |
| `blend="add"` | Glow |
| `blend="picture"` | Half see-through, for shadows |
| `blend="cutout"` | Holes, as in leaves |
| `fog=(start, end)` | Fog in 16 steps, in the background's colour. `add_material(fog=False)` shines through it, for lights far away |
| `add_model(looks=[...])` and `paint()` | Other pictures for the same model, such as closed eyes |
| `add_model(moving=True)` | Cars, and what the player holds: cut, but not checked as scenery and not solid |
| `add_shader`, `add_sky`, `add_panel`, `add_textbox`, `add_menu` | Stay as they are |

Pictures should be small and have 16 colours. Positions on the screen count in the frame's pixels, so take them from `game.size` if a game has both looks.

- [How it works, and where it differs](ps1-style.md), with sources
- [Making pictures, models and sounds for it](making-ps1-art-and-sound.md), also for LLMs

## Surfaces that bend or show through others

On the PlayStation big surfaces near the player bend, and things that lie on others flicker. Lapix prevents this whenever the game is built, for all scenery together:

1. It finds out where the player can walk.
2. It cuts surfaces into parts, smaller where the player comes closer, and gives neighbours the same corners, so that no lines flicker between them.
3. It looks at the scene from many places, also after a tiny step, and compares it with what is really in front.
4. It brings forward what lies on something else, such as signs and rugs. Of two surfaces in the same place the one made later is on top.
5. If too much is still wrong, the game isn't built, and the message says where to look.

This takes a few seconds, or up to half a minute for a whole city, and only after a change. Your models stay as they are.

| Message | What helps |
|---|---|
| surfaces show through others | Surfaces that stand in each other: move them, or leave out the hidden one |
| surfaces lie in exactly the same place | Move one a little, or leave it out |
| pictures bend too much | A picture that repeats many times on one surface: use more surfaces |
| there is no floor under the player's start | `world.camera.look()` has to start above a floor of a `solid` file |
| up to ... triangles in one picture | Only a hint: more than a PlayStation could draw |

`ps1="warn"` builds the game anyway and only tells you. Moving things aren't checked. Scenery with several copies, or turned, is cut but not checked. It needs a C compiler, `sudo apt install gcc`, and NumPy.

## Big worlds

Make a city in parts of about 50 x 50 metres, each a model with its own `.solid` file, and hide those that are far away with `.visible`. Looking at a city from all sides takes minutes. `ps1="draft"` cuts the scenery without that, for trying things. Use `ps1=True` before you publish a game: a draft doesn't tell you about faults in the picture.

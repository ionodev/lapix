# Models from Crocotile 3D, made with code

Crocotile 3D has no commands to call, so this opens your own copy on a hidden screen and works in it through its debugging port.

```bash
./start.sh
```
```python
from crocotile import Model
model = Model("tiles.png", {"brick": (0, 0), "roof": (1, 0)}, tile=64, size=(1024, 1024))
model.quad([(0, 0, 0), (0, 16, 0), (16, 16, 0), (16, 0, 0)], "brick", colour=(1, 0.8, 0.6))
model.build("house", "models")
```

| File | For |
|---|---|
| `house.crocotile` | Opening and changing it by hand in Crocotile 3D |
| `house.obj` | Crocotile's own export |
| `house.ply` | The game: `world.add_model("House", "models/house.ply", solid="models/house.solid", material=...)` |
| `house.solid` | Walking on it and bumping into it with `first_person`. `model.block(at, radius, high)` adds a simple invisible shape for round or detailed things |

- `with model.thing("lamp"):` marks what belongs together. `model.faults()` then names things that stand inside each other, and `model.ends(first, a, b)` ends of cables that touch nothing. `build()` stops if there are any.
- Corners go bottom left, top left, top right, bottom right, seen from the front. x is right, y up, z away.
- `.obj` files have no colours of corners, so `.ply` is written from the export.
- Building opens a fresh scene. **Don't start it with unsaved work open**; `start.sh` refuses while your own Crocotile 3D is running.
- 1,600 tiles take about 10 seconds, 7,800 about 40.

## People and animals

`figure.py` writes `.b3d` files with bones and movements. `save()` needs no Crocotile 3D; `build()` goes through it and leaves a project for changes by hand.

```python
from figure import Figure
man = Figure("man.png")
hip = man.bone("hip", at=(0, 6, 0))
leg = man.bone("leg", hip, at=(0.6, 6, 0))
man.quad(corners, uv, bends=[{leg: 1}, {hip: 0.5, leg: 0.5}, {hip: 0.5, leg: 0.5}, {leg: 1}])
man.action("walk", 1, {leg: {"turn": [(0, (30, 0, 0)), (0.5, (-30, 0, 0)), (1, (30, 0, 0))]}})
man.save("man", "models")
```
- `man.json` has the frames of each action: `world.add_model("Man", "models/man.b3d", animated=True, material=...)`, then `play_frames(first, last, 15)` in the rules.
- After changing `man.crocotile` by hand: `python3 figure.py models/man.crocotile`.
- Here z points **towards you**, the way the figure looks. A corner follows up to four bones.

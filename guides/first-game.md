# Your first game

Open Lapix, press **New game**, and give it a name. **Run application** starts it: walk with W A S D and the mouse, and collect the lights.

## The frame

Press **Frame editor**. Click a crate and drag it, or press **Insert object**, choose a **Ball**, and click where it goes. **Save** with Ctrl+S. A game that is running shows it at once.

- Drag beside things to look around, and fly with W A S D, E and Q.
- **Properties** on the left has the numbers of what you clicked, **Materials** its colour or picture, **Frame** the sky, fog and light.
- **Solid** stops the player.

## The rules

With **Events**, press **Event editor**. The third event reads: *Light is closer than 10 to Player*, and then *Light: Destroy*, *Add 1 to found*. Click the empty square in its row below **Create new objects**, and choose *Create object*. More: [Events](events.md).

With **Python**, open `rules.py`. This makes the lights go up and down:

```python
import lapix

@lapix.every_frame
def float_up_and_down():
    for light in lapix.objects["Light"]:
        light.y = 9 + 2 * (lapix.time() % 2 - 1) ** 2
```

More: [Rules in Python](rules.md).

## Another frame

**New frame** in the **Storyboard editor** makes one. An event of the first frame goes there: *Player is looking at Door closer than 20* and *Upon pressing e*, then *Jump to frame*. In Python:

```python
if lapix.key_pressed("e") and lapix.player.looks_at(lapix.objects["Door"][0]):
    lapix.go_to("cellar")
```

## Give it away

**Export** makes finished games in `export`, for all systems on any of them. They bring everything along.

| | |
|---|---|
| Linux | A folder. `play.sh` starts it |
| Windows | A folder. The program has the name of the game |
| Mac | A `.zip` with the game as an app |
| Browser | A folder for a web server. `play.sh` or `play.bat` tries it on your computer |

Windows and Mac warn about programs from makers they don't know. On Windows choose *More info*, *Run anyway*. On a Mac open it once, then allow it in the settings under *Privacy & Security*.

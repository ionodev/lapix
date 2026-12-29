# The editor and the debugger

```bash
lapix get-monaco         # Once, for the Code page: downloads Monaco, the editor of VS Code (15 MB)
lapix edit my_game       # Or one file: my_game/levels/town.frame3d
```

The editor opens in your browser, but runs on your computer only. Everything is an ordinary file in the game's folder, so you can use VS Code, PyCharm and git next to it. If a file changed elsewhere, the Code page asks before overwriting it.

| Page | Files | For |
|---|---|---|
| Levels | `.frame3d` | Placing models, shapes and lights, seen from above and with a flying camera. |
| Pictures | `.png` `.jpg` `.bmp` | Drawing and changing textures |
| Code | `.py` and other texts | Writing, searching, playing and debugging |

Double-click an object in a frame to jump to the code that uses it; again for the next place.

## Using a level in a game

```python
from lapix import *

game = Game("Town", 1280, 720)
world = game.open_frame("levels/town.frame3d")
world.add_python("Rules", "rules.py")               # A file with the rules, or the rules themselves
```

`lapix try levels/town.frame3d` lets you walk around in a level before any game uses it.

### Moving about in the level editor

It works with a touchpad and one button:

| To do | Touchpad or mouse | Keys |
|---|---|---|
| Look around, or move the flat view | Drag anywhere | Arrow keys, while nothing is chosen |
| Closer and away | Two fingers, pinch, or the wheel | |
| Fly | | W A S D, E up, Q down. Shift: faster |
| Choose | Click | Esc: let go |
| Choose several | Shift and click, or Shift and drag a box | |
| Move what is chosen | Drag it, or an arrow | Arrow keys, Page up and down |

A thing that isn't chosen never moves when you drag, so nothing gets lost by accident. The right button looks around too.

### The library

The Library button in the level editor shows every model and texture of the game. Models wear their pictures, can be turned and play their movements. Search by name or folder, and see what each one is made of and where it is used. New and changed files appear by themselves with a green frame.

A `library.json` in the game's folder can tell what the files alone don't: which pictures an animated model wears, and what the tiles of a sheet are called. The keys are in `get_library()` in [lapix/editor/\_\_init\_\_.py](../lapix/editor/__init__.py).

### Copy for Claude

This button copies what is chosen, an area, lines of code or the game's last mistake as short text: names, places, files and the code behind them. See [guides/reports.md](../guides/reports.md).

### A frame that a script makes

People and a script (or an LLM) can work on the same frame at the same time. The open editor shows every change of the frame, its models and its pictures within two seconds.

1. The script gives each thing a stable `id`, such as `"Bench 36,49"`, and the frame `"made_by": "city.py"`.
2. It keeps what it made last time, and saves `frame3d.merge(last_made, frame_on_disk, new)`. Edits by people stay. Where both changed the same setting, the script wins and `replaced` says what gave way. The editor lists those, and merges changes that aren't saved yet in the same way.
3. After every save the editor runs `python city.py levels/city.frame3d`. The script then works out what follows from the edit, such as light. What it writes to stderr shows up at the bottom of the editor.

A script can give more to its frame: `light` on a thing is its light, and belongs to the script. `fixed` on an object keeps scenery from being moved. Replace files in one step (write another file, then `os.replace`), or the editor reads half of one.

## The Code page

- **F5** saves everything and plays the game, **F6** plays it with the debugger. The same button stops it.
- **Ctrl+S** saves, **Ctrl+Shift+S** saves all files, **Ctrl+Shift+F** searches all scripts.
- Suggestions know Lapix and your own objects, also inside the rules.
- **Features** lists everything a game can do. Search in your own words, such as *jump*, *lamp* or *save game*, and click one to put it into the code with your object's name. It shows what fits at the cursor: making the game, or the rules inside it.
- Mistakes are marked on their line, both while typing and when the game reports them.

## Playing by script

`lapix play GAME.py TEST.py` builds the game and plays it without a window, faster than the clock:

```python
hold("w", 0.5)
expect(ask("lapix.player.position")[2] > -70, "walks")
until("count('Coin') == 0", 10)
picture("end")
```

It reports values, pictures, what the game printed and its mistakes, and exits with 1 if something went wrong. If only the rules changed, it isn't built again and starts in seconds. The top of [lapix/play.py](../lapix/play.py) lists all the words.

`lapix check GAME.py` finds mistakes without building: names and objects that don't exist, wrong keys, missing files. It can't find mistakes that depend on what happens in the game.

While a game runs, saved levels and rules show in it.

## Debugging

`lapix run --debug GAME.py` does the same in a terminal. Type `help` for its commands.

- **Objects**: where everything is. Click one to move, show or hide it.
- **Values**: watch something like `Player.x`, or any Python expression from your rules.
- **Functions**: which functions of the rules ran, with their line. Click one to go there.
- **Pause**, then move on by one tick or ten.

Exported games never contain the debugger, and it doesn't work in the browser.

There are no breakpoints. To stop at a place, pause and step.

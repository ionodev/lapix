# The editor

```bash
lapix                    # Your games
lapix edit my_game       # One game, or one file: my_game/levels/town.frame3d
```

Lapix opens in its own window. On Linux that needs WebKitGTK 4.1 or a Chromium; without them it opens in your browser. `--browser` always uses the browser. It runs on your computer only.

On the left stands the **workspace**: the application, its frames, and the objects in them. Below it are the **properties** of what is chosen there. The bar above leads to the editors of a frame:

| Editor | For |
|---|---|
| Storyboard editor | All frames: their order, title, and how they fade in and out. Drag a picture to move its frame, **New frame** adds one |
| Frame editor | Placing objects, seen from above and with a flying camera |
| [Event editor, Event list editor](events.md) | What happens in the frame, without code |

Double-click a frame or an object in the workspace to edit it. The right button has more: copy, rename, delete, **Run frame**. Pictures and code open from below the storyboard.

| Keys | |
|---|---|
| F5 | Save everything and run the application, or stop |
| F6 | Run it with the debugger |
| Ctrl+P | Open a file |
| Ctrl+S, Ctrl+Shift+S | Save, save everything |
| Ctrl+Tab, Ctrl+W | Next tab, close the tab (in the own window) |

Everything is an ordinary file in the game's folder, so you can use VS Code, PyCharm and git next to it. If a file changed elsewhere, Lapix asks before overwriting it. While a game runs, saved frames and rules show in it. **Export** puts finished games into the folder `export`.

Double-click an object in a level to jump to the code that uses it; again for the next place.

## The application

`game.lapix` has the name, the window and the frames in their order. The script opens it, and can add more:

```python
from lapix import *

game = open_game("game.lapix")
world = game.worlds[0]                              # The World of the first frame
world.add_python("Rules", "rules.py")
```

Its properties are in the workspace: window, icon, keys, score and lives at the start, and global values.

Events of a frame only happen in it, those of the application in all frames. Global values are the same everywhere.

## Using a frame in a game made in code

```python
from lapix import *

game = Game("Town", 1280, 720)
world = game.open_frame("levels/town.frame3d")
world.add_python("Rules", "rules.py")               # A file with the rules, or the rules themselves
```

`lapix try levels/town.frame3d` lets you walk around in a frame before any game uses it.

### The frame editor

**Insert object** shows what there is, with the models of the game's folder. Choose one, then click where it goes. Or drag an object from the list on the left into the frame: another one of the same kind. **Duplicate** does that too, **Clone** makes an object with settings of its own.

**Properties** of an object:

| | |
|---|---|
| Runtime | Visible, and there at all, at the start |
| Movement | How it moves by itself: bouncing ball, path with nodes, mouse, eight directions, race car, platform, circle, straight, or following something. Several, one at a time |
| Physics | It falls, is moved by events, stands still, or only notices. **Force** makes a fan, a magnet or a treadmill of it |
| Alterable values, strings, flags | What each one of it has |
| Animations | Names for the frames of a model |
| Events | Qualifiers, and behaviours: events that belong to the object, for each one of it |

**Preferences**, beside the storyboard, has backups, undo, the order of objects, and what a double-click opens. Ctrl+Shift+F finds words in objects, events and code.

### Moving about in the frame editor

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

The Library button in the frame editor shows every model and texture of the game. Models wear their pictures, can be turned and play their movements. Search by name or folder, and see what each one is made of and where it is used. New and changed files appear by themselves with a green frame.

A `library.json` in the game's folder can tell what the files alone don't: which pictures an animated model wears, and what the tiles of a sheet are called. The keys are in `get_library()` in [lapix/editor/\_\_init\_\_.py](../lapix/editor/__init__.py).

### Copy for Claude

This button copies what is chosen, an area, lines of code or the game's last mistake as short text: names, places, files and the code behind them. See [guides/reports.md](../guides/reports.md).

### A level that a script makes

People and a script (or an LLM) can work on the same frame at the same time. The open editor shows every change of the frame, its models and its pictures within two seconds.

1. The script gives each thing a stable `id`, such as `"Bench 36,49"`, and the frame `"made_by": "city.py"`.
2. It keeps what it made last time, and saves `frame3d.merge(last_made, frame_on_disk, new)`. Edits by people stay. Where both changed the same setting, the script wins and `replaced` says what gave way. The editor lists those, and merges changes that aren't saved yet in the same way.
3. After every save the editor runs `python city.py levels/city.frame3d`. The script then works out what follows from the edit, such as light. What it writes to stderr shows up at the bottom of the editor.

A script can give more to its frame: `light` on a thing is its light, and belongs to the script. `fixed` on an object keeps scenery from being moved. Replace files in one step (write another file, then `os.replace`), or the editor reads half of one.

## The Code page

- **Ctrl+Shift+F** searches all scripts.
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

## Debugging

Press **Debug**. `lapix run --debug GAME.py` does the same in a terminal. Type `help` for its commands.

- **Objects**: where everything is. Click one to move, show or hide it.
- **Values**: watch something like `Player.x`, or any Python expression from your rules.
- **Functions**: which functions of the rules ran, with their line. Click one to go there.
- **Pause**, then move on by one tick or ten.

Exported games never contain the debugger, and it doesn't work in the browser.

There are no breakpoints. To stop at a place, pause and step.

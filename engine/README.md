# Lapix

A 3D game engine by Varden Games. A game is a folder: `game.json` says what is in it, `rules.py` has its rules, and models, pictures and sounds lie beside them. The engine is compiled once and reads any of them.

```python
game = Game("Evening", 960, 720, ps1=True)
```
`lapix run`, `play` and `export` do the rest. They compile the engine when its own code changed. That needs [Rust](https://rustup.rs), and for browsers `rustup target add wasm32-unknown-unknown` and `cargo install wasm-bindgen-cli`.

| File | What it does |
|---|---|
| `src/project.rs` | Reads `game.json`. The names in it are explained there |
| `src/world.rs` | Everything in the game. `access()` answers what the rules ask |
| `src/render.rs` | Draws with wgpu. Only this file and its two shaders know the graphics card: `src/ps1.wgsl` is 320 x 240 dots in the look of the first PlayStation, `src/modern.wgsl` the plain look, with light on every dot and smooth edges |
| `src/own.rs` | A game's own shaders: puts them into ours, and says in plain words what is wrong with them. [How to write one](../guides/shaders.md) |
| `src/attach.rs` | Things that hang on others, on a bone, or on the camera |
| `src/rays.rs` | What is in a straight line, or under the mouse |
| `src/bodies.rs` | Things that fall and push each other, with rapier3d. The cargo feature `bodies` |
| `src/reporter.rs` | The bug reporter: a key keeps a picture with marks, a note and the objects in view as files. [How to use it](../guides/reports.md) |
| `src/particles.rs` | Fire, smoke, sparks, rain: where they come from and how they fly |
| `src/model.rs`, `src/figure.rs` | Models from `.ply`, and people that move from `.b3d` |
| `src/voices.rs`, `src/sound.rs` | What can be heard, from where and how loud, and playing it |
| `src/live.rs`, `python/live.py` | Changes while the game runs, only under `lapix run` |
| `src/debugger.rs` | For `lapix run --debug` and the editor. Only the program `lapix-debug` has it, never a finished game |
| `src/app.rs` | The window, keys, mouse and time |
| `python/fast.py` | What every tick does, with as few questions to the engine as possible: that is what browsers are slow at |
| `src/pads.rs`, `python/pads.py` | Gamepads, with gilrs on the desktop and the browser's own way elsewhere |
| `python/saves.py` | Saved games |
| `python/rules.py`, `python/host.py` | The `lapix` module that the rules use |
| `src/rules.rs` | Runs them, with this computer's Python |
| `src/web.rs`, `web/` | The same in a browser, where Python is Pyodide |
| `src/desktop.rs` | The program and its words |
| `tests/` | `web_test.py` plays in a hidden Firefox, `window_test.sh` in a window on a hidden screen, `debug_test.py` with the debugger. `effects/` has particles, water, words, lamps and sounds in one game, `shaders/` three shaders of a game's own, `bodies/` attaching, rays and bodies, `reporter/` the bug reporter, `saves/` saved games and gamepads |

```bash
lapix FOLDER                               # plays it
lapix FOLDER --speed                       # how long rules and pictures take
lapix FOLDER --pictures OUT 60 200         # pictures after so many ticks, without a window
lapix FOLDER --shaders                     # looks for mistakes in its own shaders
cargo test --lib
```

With `ps1=True`, scenery has its light baked in. `add_light(..., moving=True)` lights it too, such as a lantern that somebody carries.

## Changes while it runs

`lapix run` watches the game's folder. A saved file shows in the running game after about a second.

- Changed functions and values of the rules: the game goes on, with everything it counted.
- Things, places, materials, light, fog: the same. What the rules moved stays there, unless its place in the level changed.
- Anything else, such as bodies, joints or a line that only runs at the start: the game starts again, with the player where they stood.
- A file with a mistake: its line is printed, and the game goes on as it was.

## Levels

```python
yard = World(game.frame)
cellar = World(game.add_level("Cellar"), fog=(40, 160))         # Where the game is built
lapix.go_to("Cellar", at=(0, 14, 5), looking=(90, 0))           # In the rules
```

A level keeps its things, bodies, joints and player while somebody is elsewhere. Things and materials in different levels can have the same name.

## Attaching

```python
lantern.attach_to(lapix.objects["Guard"], "Hand.R", at=(0, -6, 0))       # A bone of an animated model
torch.attach_to(lapix.objects["Camera"], at=(6, -5, 16))                 # To the right, down, ahead
lantern.detach()                                                          # It stays where it is. lantern.attached_to is None now
```

The engine moves it for each picture, so nothing trembles, and the rules don't have to do anything. Its own size stays as it is. If the other thing is destroyed, it stays where it was. A name that no bone has is an error that says which there are.

## Rays and the mouse

```python
hit = lapix.ray(player.position, player.ahead, far=300)
if hit and hit.thing:                                                     # None: a solid part of the level
    print(hit.thing.name, hit.place, hit.facing, hit.far)
hit = lapix.under_mouse()                                                # The middle of the picture while the mouse turns the view
```

They meet the triangles of models, and people as they stand at the moment; not what is hidden, panels, texts, particles or lights. Parts of a level that are larger than 300 KB only count with their `solid=` file. The first ray of a game reads the shapes, a third of a second in a whole city, so ask one while the game starts. Later ones take a fraction of a millisecond. `ignore=` names things that it goes through.

## Bodies

```python
world.add_body("Crate", weight=20)                                        # Where the game is built, for all things of that name
world.add_body("Ball", shape="ball", weight=2, bounce=0.8)
world.add_body("Lift", "moved")                                           # By the rules. It carries and pushes
world.add_body("Goal", "touch")                                           # Stops nothing, and knows what is in it

ball.push(0, 0, 80)                                                       # In the rules
ball.velocity = 0, 20, 90
if ball in goal.touching: ...
lapix.gravity(0, -20, 0)                                                 # -80 is usual
```

- Models with a `solid=` file are floors and walls for bodies by themselves.
- After `first_person()` the player pushes bodies away. One that is given to `first_person()` stops the player instead.
- `attach_to()` picks a body up, and `detach()` lets it fall, as fast as it was moved.
- A hidden body is out of the game until it is shown, except for `"touch"`.
- A position that the rules give a falling body puts it there at once. Its speed stays.

### Joints and touches

```python
world.add_joint("hinge", "Door", at=(-56, 10, 40), limits=(-100, 100), damping=20)     # With the world itself
world.add_joint("ball", "Link#2", "Link#1", at=(0, 36, 0))                             # The second link hangs on the first
rope = lapix.join(crate, hook, kind="rope", length=20)                                  # In the rules
rope.release()

@lapix.when_touching("Ball", "Goal")
def scored(ball, goal): ...
```

A joint is `fixed`, `hinge`, `ball`, `rope` or `spring`. It ends when one of its things is destroyed.

## Saved games

```python
lapix.save("evening", {"lanterns": ["red", "blue"], "place": lapix.player.position})   # True if it is kept
evening = lapix.load("evening", {"lanterns": [], "place": None})                       # The second one if there is none yet
for name, when in lapix.saves().items(): ...                                           # The newest first
lapix.forget("evening")
lapix.was_called("Old name")               # For a game with a new name: takes over what was saved under the old one, once
```

- Numbers, texts, lists, dictionaries with texts as names, True, False and None. Tuples come back as lists. Anything else is an error that says where it is.
- On Linux it is a file that people can read, `~/.local/share/GAME/saves/evening.json`, or in `$XDG_DATA_HOME`. A new one is written completely before it takes the place of the old one, which stays as `evening.before.json`. If a file is damaged, `load()` gives the one before it, and says so where `print()` goes.
- In a browser it is in localStorage, under the name of the game. All games on one address share about 5 MB. The browser itself takes a few seconds until it is on the disk.
- `save()` gives False on a full disk, or where a browser doesn't let pages keep anything. The game goes on, and `load()` still has it until the game ends. Tell the player.
- The folder has the name of the game. After another name, `was_called()` finds the old saves and settings.
- Save when something happened, not on every tick: a disk takes its time.
- Playtests have a folder of their own, and `restart()` starts the game again with what it saved. `--speed` and `--pictures` keep nothing. The player's saves are never touched.

What the player chose in a menu belongs into `lapix.settings()`.

## The player's settings

```python
lapix.crt(chosen["crt"])                   # The picture of an old television, from 0 to 1. 0 is off and costs nothing
lapix.translate = my_function              # Gets every text just before it is drawn, and returns it in the player's language
```

```python
if lapix.any_key(): ...                    # Any key, a button of the mouse or of a gamepad
if lapix.may_sound(): ...                  # Browsers are silent until the player pressed something: a "press any key" can wait for this
```

Offer `crt` as a setting that is off at first: its lines need a window at least three times as high as the picture, and not everybody likes them. The mouse follows the bulge by itself. Screenshots and bug reports stay without it.

## Gamepads

`first_person()` and menus work with a gamepad by themselves: the left stick walks, and runs after it was pressed in, the right one looks around, `a` jumps. In menus the cross or the left stick chooses, `a` confirms, `b` closes, and `start` opens and closes.

```python
if lapix.pad_down("x"): ...                                              # As key_down(), for any pad
right, up = lapix.pad.left                                               # A stick, from -1 to 1. Also .right, .left_trigger, .right_trigger
for pad in lapix.pads:                                                   # Several players: pad.number, pad.name, pad.down("a"), pad.left, pad.is_there
    ...
lapix.player.pad_turning = 160, -110                                     # Degrees a second, to the side and up. The minus turns up and down around
lapix.player.pad_jump, lapix.player.pad_run = "b", "left shoulder"      # None: no button
```

The buttons are `a`, `b`, `x`, `y`, `left shoulder`, `right shoulder`, `left trigger`, `right trigger`, `back`, `start`, `up`, `down`, `left`, `right`, `left stick`, `right stick` and `guide`, by their place on an Xbox pad: `a` is always the lowest one. Pads can be plugged in and pulled out at any time. Near its middle a stick counts as let go. While another window is in front, pads do nothing.

A browser only tells of a pad after one of its buttons was pressed, and still needs a click or a key before it plays sounds. Of a pad that it doesn't know, only the left stick and the first four buttons are used.

Playtests press them without a pad: `press("pad start")`, `hold("pad a", 1)`, `stick("left", 0, 1, 2)`, `unplug()`, and `"pad 2 a"` for a second one.

Not there yet: skyboxes, pasting into a console, and exports to Windows and Mac. A game that uses one of them is not built and says which, except for pasting.

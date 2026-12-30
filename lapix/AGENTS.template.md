# Making this game with Lapix

This game is written in Python for Lapix, an engine for 3D games on Linux, Windows, Mac and in the browser. Lapix is new, so don't rely on what you remember: this file, `features` and `check` tell you what exists.

## Commands

```bash
{lapix} check game.py              # Mistakes with file and line, in a second. Run it after every change
{lapix} play game.py test.py       # Builds the game and plays it on a hidden screen, as test.py says
{lapix} features light             # Searches everything a game can do. --rules: only what the rules can do
{lapix} run game.py                # Opens the game on the user's screen
{lapix} export game.py linux windows mac web   # Finished games in export/
```

`check` and `play` exit with 1 if something is wrong.

## The most important thing: two kinds of code

| | `game.py` | `rules.py` |
|---|---|---|
| Runs | Once, while the game is **built** | **Inside the game**, while it is played |
| Starts with | `from lapix import *` | `import lapix` |
| For | Making the world: ground, things, lights, sounds, words | Everything that happens |
| A thing is | What `world.add_box()` returned | `lapix.objects["Crate"]` |

Never mix them: `game.py` can't read where the player is, and `rules.py` can't add new kinds of things.

## A small game

`x` goes right, `y` **up**, `z` away from the camera; angles are in degrees.

`game.py`:

```python
from lapix import *

game = Game("Yard", 960, 540)
world = World(game.frame, background=(130, 180, 240), ambient=(120, 120, 130))
stone = world.add_material("stone", (150, 150, 150))
gold = world.add_material("gold", (240, 200, 60), glow=(60, 50, 0))
floor = world.add_ground("Floor", 400, 400, material=stone)
wall = world.add_box("Wall", (80, 30, 6), at=(0, 15, 60), material=stone)
world.add_sphere("Coin", 4, at=[(-40, 8, 20), (40, 8, 20)], material=gold)   # Several places make copies
world.add_light("Sun", at=(50, 200, -100))
world.add_textbox("Hint", 16, 16, 200, 24)                                  # Words, see below
world.camera.look((0, 14, -80), (0, 14, 0))                                 # Where the player starts, and looks
world.first_person(floor, wall, speed=40)                                   # Mouse, W A S D and space
world.add_python("Rules", "rules.py")

if __name__ == "__main__":
    game.run()
```

`rules.py`:

```python
import lapix
left = 2

@lapix.at_start
def begin():
    lapix.text("Hint").write("Find the {gold}coins{}")      # Texts are there from at_start on

@lapix.every_frame
def update():                                 # 60 times a second
    global left
    x, y, z = lapix.player.position           # The eyes
    for coin in lapix.objects["Coin"]:        # All that are there now
        coin.yaw += 3
        if abs(coin.x - x) < 10 and abs(coin.z - z) < 10:
            coin.destroy()
            left -= 1
            lapix.text("Hint").write("Left: %d" % left)
```

## Words, menus and pictures on the screen

`world.add_textbox("Talk", 16, 158, 288, 66)` makes a box with pixel letters, `world.add_menu("Menu", 44, 52, 232, 112)` a pause menu. x, y, width and height are pixels of a picture 240 high, from its top left corner. A box needs 15 pixels for each line and 6 more. In the rules, from `at_start` on:

```python
talk = lapix.text("Talk")
talk.say("{gold}Mira{}\nHello!", "Second page")                 # Letter by letter. talk.next() for the talk key
talk.write("{gold}E{} Talk")                                    # At once. talk.hide() hides it
chosen = lapix.settings("My game", music=5, text=30)            # A dictionary that is kept until the next time
menu = lapix.menu("Menu")                                       # Escape and Enter open it by themselves
menu.title, menu.changed = "Menu", apply                        # apply(name, value) after each change
menu.rows = [("Continue", menu.close), ("Music", chosen, "music", range(0, 11)), ("Text", chosen, "text", {15: "Slow", 30: "Normal"})]
```

Colours: white, gold, grey, red, green, blue. The player stands still while a menu is open. Stop the rest yourself: `if lapix.menu("Menu").is_open: return`.

A picture on the screen is a panel: `world.add_panel("Map", 0, 0.3, 0.6, 0.1, "map.png")`. Its x, y, width and height are **not pixels** but parts of the view's height, from the middle. In the rules `lapix.panel("Map").picture = "other.png"` changes it, and `None` hides it. Add files that only the rules name with `game.add_files("text")`.

## More that it can do

- `Game(name, 960, 720, ps1=True)` gives the look of the first PlayStation. guides/art.md in the engine's folder says how its pictures and models are made.
- Models: `world.add_model("Tree", "tree.ply", at=(0, 0, 20), material=bark)`. Figures that move are `.b3d` files, with `animated=True`.
- `world.third_person(man, floor)` instead of `first_person()` shows the player from behind. `world.add_button()`, `add_field()` and `add_list()` put controls on the screen; `lapix.button("Play").pressed` asks them in the rules.
- Sounds: `game.add_sound("bell.wav")`, and in the rules `lapix.sounds["bell"].play()`.
- `lamp.attach_to(person, "Hand.R")` hangs a thing on another or on a bone. `lapix.ray(start, direction, far)` and `lapix.under_mouse()` tell what is there. `world.add_body("Crate", weight=20)` makes things fall, roll and push each other.
- `gate.glide_to(x, y, z, speed)` moves what the player can't walk through. `lapix.player.frozen = True` stops the player, `lapix.player.position = (0, 14, -80)` moves them.
- Saved games: `lapix.save("evening", {"keys": 3})`, `lapix.load("evening", {"keys": 0})`, `lapix.saves()`, `lapix.forget("evening")`.
- Keys: `lapix.key_down("e")`. Gamepads work by themselves for `first_person()` and menus; for the rest `lapix.pad_down("a")` and `lapix.pad.left`.
- Shaders of your own in WGSL: guides/shaders.md in the engine's folder.
- A game made in the editor has `game.lapix` with its frames, their events and transitions: `game = open_game("game.lapix")`, and `game.worlds[0]` is the World of the first frame.
- A place made in the frame editor (`{lapix} edit .`): `world = game.open_frame("levels/yard.frame3d")` and `world["Door"]`. Don't rewrite these files unasked.

While `{lapix} run game.py` is open, saved files show in the running game. `print()` in the rules and mistakes appear in its terminal.

## Events

A game can have its rules as an event list instead of Python, or both: `world.add_events("rules.events")`. The file is JSON with one event in a line; `{lapix} events rules.events` prints the Python that it becomes, and `{lapix} check game.py` names the event with a mistake. All conditions and actions are in `CONDITIONS` and `ACTIONS` of lapix/events.py. Change it carefully: people edit it in the Events tab.

Moments, also for rules in Python: `lapix.key_pressed("e")` is true only when the key goes down, `lapix.every(2, "wave")` once every two seconds, `lapix.after(3, function)` runs it later, `lapix.begins("near")` is true once while something goes on.

## Several levels

`cellar = World(game.add_level("Cellar"))` makes another level, or a second `game.open_frame(...)`. Panels, texts and menus are there in all levels. In the rules:

```python
lapix.go_to("Cellar", at=(0, 14, 5))          # Before the next tick. Without at: where the player was the last time
lapix.level                                   # "Cellar"

@lapix.on_enter("Cellar")
def below(): ...                              # Each time the player comes there
```

A level stays as it was left, and what hangs on the camera comes along. `lapix.objects["Crate"]` finds what is in the level where the player is.

**Bug reports:** F8 in the running game keeps what the user points at. `reports/003.txt` has the note, what is under each mark on `003.png`, everything in view, and the lines with which a playtest comes back to that place. Read the text first, then look at the picture.

## Playing it yourself

Always play the game before you say that it works. `test.py` for the game above:

```python
picture("start")                                  # Look at the pictures in pictures/ afterwards
hold("w", 0.5)
expect(ask("lapix.player.position")[2] > -70, "walks")
set("Camera.place", (-40, 14, 20)); until("count('Coin') == 1", 3)      # The player goes somewhere quickly
expect(ask("left") == 1, "the rules agree")       # Any Python inside rules.py
look(100, 0); picture("turned")                   # 12 degrees to the right
```

- `hold("w", until="ask('left') == 0")` holds a key until something is true, `hold("w")` alone until `release()`. `press(key)` is one short tap.
- The game goes on while `get()`, `ask()` and `picture()` look at it. After `pause()` it only moves during `wait()`, `hold()`, `press()`, `until()` and `step(ticks)`, exactly as long as they say. `go()` ends that.
- `get("Wall.x")` knows x, y, z, place, visible and more. A second copy is `Coin#2.x`. A mistake in the rules stops the test at once and is shown with its line.
- `{lapix} features playtest` lists all the words.

## Common mistakes

- Asking for `lapix.text()` or `lapix.menu()` at the top of `rules.py`. Do it in a function with `@lapix.at_start` above it, or later.
- Keeping a thing after `destroy()`. Ask `thing.exists`, or loop over `lapix.objects[...]` again.
- `while True` or `time.sleep()` in the rules: the game stands still. Count ticks instead.
- Object names longer than 23 characters.
- Python files next to `rules.py` can't be imported in a finished game. Several `add_python()` share their names, as if they were one file.

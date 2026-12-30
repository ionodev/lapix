# Events

A game without code: `lapix new --events my_game`, or **New game** with **Events** as its rules. [Falling stars](../examples/stars) is made of events alone.

An event has conditions and actions. It is asked 60 times a second, from top to bottom.

- **Event editor**: conditions on the left, a column for each object, and a mark where an event has actions for it. Click an empty square for the actions of that object, a mark to edit them.
- **Event list editor**: the same events with all their actions written out.
- **New condition** shows the objects. Click one and choose from its menu.
- Drag a mark, a condition or a column to another place. With Ctrl a copy goes there.
- A **child event** only happens when its parent does, with the objects that its parent picked.
- **Else** is the first condition of an event. It is true when the event before it wasn't. With more conditions after it, several events in a row are one choice.
- **Repeat** lets an event happen so many times in a frame.
- **Close window has been selected** keeps the window open until the events end the application.
- The timer counts from the start of the frame.
- **ƒ** beside a value opens the expression editor: functions, the values of every object, and whether it is valid.
- **OR operator** in the menu of a condition: one of the parts is enough. *Filtered*: actions act on what the true part picked. *Logical*: on all of an object that no true part picked.
- The right button on a condition, a number, a square or an object shows what can be done with it.

- **Conditions pick objects, actions act on them.** *Light is closer than 10 to Player* picks the lights that are near, and *Light: Destroy* removes only those. If no condition picks a thing, all of its copies are meant.
- **What was just created is picked**, so the next actions change only the new one.
- **Values change once for each event**, however many things were picked. `picked(Light)` says how many.
- **Collision between** is true once, when two begin to touch. **Is overlapping** is true as long as they do.
- **Only one action when event loops** keeps an event from happening 60 times a second. **Run this event once** is for each time in a frame, **Restrict actions** for a time.
- **Restart the current frame** brings back its objects and the player. Global values stay.
- **Wait** makes the actions below it come later.
- **Groups** can be switched on and off. *Fast loop* groups wait for the action *Start loop*, any number of times; `loop` counts them. **On loop** makes a single event wait for it. What a group *takes*, such as `speed, height`, are values that the action gives it.
- **For each** makes a group belong to a thing: its events happen for every bat by itself, with clocks of its own.
- **Qualifiers** give one name to several objects. *Enemy is closer than 10 to Player* then means bats and rats.
- **Buttons, fields, lists and menus** are made on the left. While one is shown, the mouse is free and the player stands still. A row of a menu such as `Music = music 0-10` is a bar for the value `music`.

## Objects of an event list

They are made in the properties, while an event list is open.

| | |
|---|---|
| **Texts** | Words on the screen, with paragraphs to show one after the other |
| **Pictures** | On the screen, in front of the world |
| **Counters** | A number or a bar: a value of its own, the score or the lives |
| **Hi-scores** | A table of the best, which keeps itself. It can ask for the name |
| **Buttons, check boxes, radio buttons, fields, lists, combo boxes** | What the player clicks and types |
| **Menus** | With a *correct* row a menu is a question |
| **Arrays** | Many numbers or texts, by up to three positions |
| **INI files** | Values that stay: file, group, item. They need no making |

## Players

Score, lives, name and keys belong to players 1 to 4. A movement that keys steer says in its properties which player it listens to. Each player has a gamepad, in the order they were plugged in.

| Player | Moves with | Jumps with |
|---|---|---|
| 1 | Arrow keys | Space |
| 2 | W A S D | Q |
| 3 | I J K L | U |
| 4 | T F G H | R |

The application's properties, or **Set key**, change them.

**Font**, below each text, control and menu, has the letters: the pixel font in sizes 12, 24, 36 and so on, or any `.ttf` or `.otf` file in the game's folder at any size. Sizes are in pixels of a picture 240 high. **Tooltip** has words that appear while the mouse rests over a control.

In a field, text is selected with the mouse, with Shift, or with Ctrl+A. Ctrl+C, Ctrl+X and Ctrl+V copy, cut and paste.

## Particles

| Condition | |
|---|---|
| **Has a particle hit something?**, **Has a particle hit an object?** | In the moment when it happens |
| **Has a particle left a zone?** | In the moment when it leaves |

**Stop**, **Bounce** and **Destroy** then mean those particles, and `particle_x(Fire)`, `particle_y(Fire)` and `particle_z(Fire)` say where the first one is.

## Calculations

| Write | Means |
|---|---|
| `found * 2 + 1` | A value |
| `Crate.x` `Crate.y` `Crate.z` `Crate.yaw` | Of the picked crate. `Big_Crate.x` for *Big Crate* |
| `Crate.health` | A value of its own: each crate has another one |
| `Player.x` `Player.speed` `Mouse.x` | |
| `random(1, 6)` `count(Crate)` `picked(Crate)` `distance(Crate, Player)` | |
| `typed(Name)` `chosen(Choices)` `row(Choices)` | What is in a field, and which row of a list is chosen: its words, or its number from 1 |
| `min` `max` `abs` `round` `int` `floor` `ceil` `sqrt` `exp` `log` `sin` `cos` `tan` `asin` `acos` `atan2` `pi` `time` | Angles are in degrees |
| `text(5)` `number("5")` `left("Hello", 2)` `mid("Hello", 1, 3)` `right("Hello", 2)` `length("Hello")` `upper("a")` `lower("A")` | |

Texts show a calculation in curly brackets: `Found: {found} of 3`. `{gold}` and `{}` change the colour.

## Keys

| | |
|---|---|
| Drag the number, or Alt+↑ ↓ | Move |
| Ctrl+C X V D | Copy, cut, paste, double |
| Insert, Delete | New, remove |
| O | Off and on |

## With Python

**Python** shows what the events become, and `lapix events rules.events` prints it. Both can be used together. Python sees the values of the events, and the action *Python* calls its functions:

```python
world.add_python("Rules", "rules.py")
world.add_events("rules.events")
```

## The file

One event in a line, so that git, scripts and language models can work with it. The names of all conditions and actions are in [lapix/events.py](../lapix/events.py).

```json
{"if": [{"is": "near", "thing": "Light", "far": "10", "to": "Player"}], "do": [{"do": "destroy", "thing": "Light"}]}
```

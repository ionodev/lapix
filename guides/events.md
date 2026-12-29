# Events

A game without code: `lapix new --events my_game`, or **New game** with **Events** as its rules. [Falling stars](../examples/stars) is made of events alone.

An event has conditions on the left and actions on the right. It is asked 60 times a second, from top to bottom.

- **Conditions pick things, actions act on them.** *Light is closer than 10 to Player* picks the lights that are near, and *Destroy Light* removes only those. If no condition picks a thing, all of its copies are meant.
- **What was just created is picked**, so the next actions change only the new one.
- **Values change once for each event**, however many things were picked. `picked(Light)` says how many.
- **Only once while the rest is true** keeps an event from happening 60 times a second.
- **Wait** makes the actions below it come later.
- **Groups** can be switched on and off. *Only when done* groups wait for the action *Do the group*, any number of times; `loop` counts them. What a group *takes*, such as `speed, height`, are values that the action gives it.
- **For each** makes a group belong to a thing: its events happen for every bat by itself, with clocks of its own.
- **Several things** gives one name to a few of them. *Enemy is closer than 10 to Player* then means bats and rats.
- **Buttons, fields, lists and menus** are made on the left. While one is shown, the mouse is free and the player stands still. A row of a menu such as `Music = music 0-10` is a bar for the value `music`.

## Calculations

| Write | Means |
|---|---|
| `found * 2 + 1` | A value |
| `Crate.x` `Crate.y` `Crate.z` `Crate.yaw` | Of the picked crate. `Big_Crate.x` for *Big Crate* |
| `Crate.health` | A value of its own: each crate has another one |
| `Player.x` `Player.speed` `Mouse.x` | |
| `random(1, 6)` `count(Crate)` `picked(Crate)` `distance(Crate, Player)` | |
| `typed(Name)` `chosen(Choices)` `row(Choices)` | What is in a field, and which row of a list is chosen: its words, or its number from 1 |
| `min` `max` `abs` `round` `int` `sin` `cos` `sqrt` `time` | |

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

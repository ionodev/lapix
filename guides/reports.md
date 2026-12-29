# Pointing at things: bug reports and references

Pointing is quicker than describing. Both parts make plain text and pictures that people and every AI program can read. Nothing is sent anywhere: you decide what to do with them.

## The bug reporter

Press **F8** in a running game for Lapix. The game stands still, and its picture appears with room for a note below it.

| To do | |
|---|---|
| Mark a point | Click it |
| Mark an area | Drag a box |
| Take the last mark away | Right click |
| Write a note | Type |
| Keep the report and play on | Enter, or F8 again |
| Play on without it | Esc |

The line above the note says what the mouse points at. You can keep as many reports as you like while you play.

Each report is two files with a number, in the folder `reports/` of the project: `003.png` is the picture with the numbered marks, and `003.txt` says

- the note, the time, where the camera is and which way it looks, and the two lines with which a playtest comes back to that place,
- what is under each mark, and what a box was drawn around: names, numbers, places, sizes, materials, how far away, and the line of code or the level that each thing comes from,
- everything else in view, the nearest first. What is hidden behind something isn't in the list.

```
NOTE
The second cup floats

MARKS, with what is under them, the nearest first. Places in the picture are (from the left, from the top)
1. A point at (480, 302.4), which meets Cup#2 at (0, 25.03, 58)
    Cup#2: number 5, at (0, 24.5, 60), size (4, 6, 4), 52 away; model shape box.ply, material blue; made in game.py:13
```

`Cup#2` is the second thing called Cup: `lapix.objects["Cup"][1]` in the rules, and `get("Cup#2.place")` in a playtest. Tell Claude *look at reports/003* and it knows what you mean.

In a browser, reports are collected while you play, also when the page is loaded again. When you are done, press **F8** and then **Tab**: all of them are offered as one download, a `.zip`. If you wrote or marked something on that page, it is in there too. The next report begins a new collection.

### Another key, or none

```python
game.add_reporter("F9")                 # Another key. None takes the reporter away
game.add_reporter(finished=True)        # Exported games have it too, for people who try them out
```

Without these lines it is F8 in games that you run, play or debug, and exported games don't have it. The key can be F1 to F12, Insert, Home, End, Page up, Page down or the key left of 1. The rules don't hear of it, and `check` warns if they use the same one. An exported Linux game keeps its reports in `reports/` beside itself.

While it is closed, a game only looks whether a key is this one: it doesn't read its picture back or look for objects. The engine for browsers is 75 KB larger to load with it.

### In a playtest

The page shows the game's picture at four fifths of its size, at the top and in the middle. So the place (x, y) of the picture is at (0.1 * width + 0.8 * x, 0.8 * y):

```python
press("f8"); type("This one floats"); click(0.1 * 960 + 0.8 * 480, 0.8 * 300); press("enter")
```

## References in the editor

**Copy for Claude** puts a few lines of text into the clipboard, to paste where you talk with Claude:

| Where | What it copies |
|---|---|
| 3D frame, one thing chosen | Its name, place, settings and material, the script that makes it, and the code that has to do with it |
| 3D frame, several things chosen | The area around them, these things, and what else stands there |
| 3D frame, nothing chosen | The area that the flat view shows, with everything in it |
| Code | The chosen lines, or the one with the cursor: file, numbers, function, and mistakes that are marked there |
| Code, Output | The last mistake of the game, and the code around it |
| Code, Objects | A thing of the running game: its place and values now, and the code that has to do with it |

```
Crate#2 in levels/town.frame3d
at (50, 2, 10), turned (0, 45, 0)
Crate: box, size (4, 4, 4)
material Wood: picture wood.png
Code that has to do with it:
  game.py:6: crate = lapix.objects["Crate"]
The frame is opened in:
  game.py:3: world = game.open_frame("levels/town.frame3d")
```

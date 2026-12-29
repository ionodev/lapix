"""lapix play game.py reporter_play.py: finds a fault, marks it, writes a note, and reads the files"""
import glob
import os
import re

from PIL import Image

NAME = os.environ.get("LOOK", "plain")
WIDE, HIGH = (320, 240) if NAME == "ps1" else (960, 720)
FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")
for old in glob.glob(os.path.join(FOLDER, "0*")):
    os.remove(old)


def spot(x, y):
    """Where the mouse has to be for a place in the game's picture, in parts of it: the page shows it at four fifths of its size."""
    return WIDE * (0.1 + 0.8 * x), HIGH * 0.8 * y


def report(number):
    with open(os.path.join(FOLDER, "%03d.txt" % number), encoding="utf-8") as file:
        return file.read()


wait(0.5)
if NAME == "ps1":
    ask("lapix.text('Words').write('A panel with words')")
    wait(0.1)
hold("w", 0.2)
picture(NAME + "_before")
place, before = ask("lapix.player.position"), ask("ticks")
press("f8")
wait(1)
expect(ask("ticks") <= before + 2, "the game waits: %s" % (ask("ticks") - before))
type("The second cup floats: wa")
press("backspace"); press("backspace")
type("\u00c5se, please look")
click(*spot(0.5, 0.42))                                   # The cup in the middle
picture(NAME + "_a_point")
drag(*spot(0.7, 0.4), *spot(0.98, 0.85))                  # And a box around the ball
drag(*spot(0.1, 0.1), *spot(0.2, 0.2)); click(1, 1, "right")            # The last mark goes away again
if NAME == "ps1":
    click(*spot(0.2, 0.89))                               # On the words
picture(NAME + "_page")
press("enter")
expect(ask("taps") == 0, "the game doesn't hear of the keys that were for the page")
one, now = report(1), ask("ticks")
wait(0.5)
expect(ask("ticks") > now + 20, "the game goes on")
print(one)
expect(one.startswith("Reporter: report 001\n") and "NOTE\nThe second cup floats: \u00c5se, please look\n" in one, "the note")
marks = one[one.index("MARKS"):one.index("IN VIEW")]
expect(re.search(r"1\. A point at \(480, 302\.4\), which meets Cup#2 at \(.+\)\n    Cup#2: number \d+, at \(0, 24\.5, 60\), size \(4, 6, 4\), .* away; model .*made in game\.py:13\n", marks), "the point is on the second cup")
expect(re.search(r"2\. A box from \(672, 288\) to \(940\.8, 612\), around Ball\n(    .*\n)*    Ball: .*fills [\d.]+ %", marks), "the box is around the ball")
expect(("3. A point" in marks) == (NAME == "ps1") and (NAME != "ps1" or re.search(r"3\. A point .*\n    Words: .*; panel", marks)), "a mark that was taken away isn't there, and words can be marked")
view = one[one.index("IN VIEW"):]
expect(all(name + ":" in view for name in ("Table", "Cup#1", "Cup#2", "Cup#3", "Ball", "Floor", "Lamp")) and "Hidden:" not in view, "everything in view, and nothing that is hidden")
far = [float(n) for n in re.findall(r", ([\d.]+) away", view)]
expect(far == sorted(far) and len(far) >= 7, "the nearest first: %s" % far)
with Image.open(os.path.join(FOLDER, "001.png")) as shot:
    shot = shot.convert("RGB")
    yellow = [(x, y) for x in range(470, 491) for y in range(290, 315) if shot.getpixel((x, y)) == (255, 220, 40)]
    expect(shot.size == (960, 720) and yellow and shot.getpixel((480, 302)) != (255, 220, 40), "the marks are on the picture, and leave their middle free")

# Several while playing, each with a place to come back to
hold("d", 0.4); look(200, 60)
press("f8"); wait(0.1); type("again"); press("f8", 1.5)
expect(ask("ticks") > 0 and "NOTE\nagain\n" in report(2), "the same key keeps it too, also when it is held for long")
press("f8"); wait(0.1); type("not this one"); press("escape"); wait(0.2)
expect(not os.path.exists(os.path.join(FOLDER, "003.txt")) and ask("taps") == 0, "Escape drops it")
there, heading = ask("lapix.player.position"), ask("lapix.player.heading")
set("Camera.place", (0, 25, 0)); ask("lapix.player.heading = (0, 0)"); wait(0.1)
for line in re.findall(r"^    ((?:set|ask)\(.*\))$", report(2), re.M):
    eval(line)
wait(0.1)
back = ask("lapix.player.position"), ask("lapix.player.heading")
expect(all(abs(a - b) < 0.02 for a, b in zip([*there, *heading], [*back[0], *back[1]])), "a report brings a playtest back: %s" % (back,))
picture(NAME + "_after")

"""Saved games and gamepads in one small room. NAME=... gives the game another name, for two games on one address. QUITS=1 saves, says what it has and ends, see window_test.sh"""
import os

from lapix import *

game = Game(os.environ.get("NAME", "Saves test"), 640, 480)
world = World(game.frame, background=(120, 170, 220))
world.add_material("floor", (120, 120, 110))
world.add_material("blue", (60, 90, 200))
floor = world.add_ground("Floor", 400, 400, material="floor")
world.add_box("Box", (10, 10, 10), (0, 5, 60), "blue")
world.camera.look((0, 14, -80), (0, 14, 0))
world.first_person(floor, speed=40, run=80, jump=60, height=14, ghosts=True, unfinished=True)
world.add_menu("Menu", 44, 52, 232, 112)
world.add_python("Rules", """
import lapix

chosen = lapix.settings("Lapix test of saves", music=5)
done, seen = [], set()
evening = lapix.load("evening", {"lanterns": [], "place": None})


def wrong(does):
    try:
        does()
    except (lapix.LapixError, ValueError) as problem:
        return str(problem)
    return "nothing was wrong"


def collect(name):
    evening["lanterns"].append(name)
    evening["place"] = lapix.player.position
    return lapix.save("evening", evening)


@lapix.at_start
def begin():
    menu = lapix.menu("Menu")
    menu.title = "Menu"
    menu.rows = [("Continue", menu.close), ("Music", chosen, "music", range(0, 11)), ("Lantern", lambda: done.append("lantern"))]


@lapix.every_frame
def update():
    if lapix.pad_down("x"):
        seen.add("x")
    for pad in lapix.pads:
        if pad.down("y"):
            seen.add(pad.number)
""" + """

clock = 0


@lapix.every_frame
def quits():
    global clock
    clock += 1
    if clock == 30:
        print("kept: %s, all: %s" % (collect("l%d" % len(evening["lanterns"])), evening["lanterns"]))
    if clock == 40:
        lapix.quit()
""" * (os.environ.get("QUITS") == "1"))

if __name__ == "__main__":
    game.run()

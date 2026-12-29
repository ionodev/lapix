"""Catch the falling stars. The whole game is in rules.events and levels/meadow.frame3d."""
from lapix import *

game = Game("Falling stars", 960, 720, ps1=True)
world = game.open_frame("levels/meadow.frame3d")
world.add_events("rules.events")

if __name__ == "__main__":
    game.run()

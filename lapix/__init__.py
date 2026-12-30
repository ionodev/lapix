"""Make 3D games for the engine Lapix in Python. This is what the script that makes a game uses:

    from lapix import *

    game = Game("My game", 960, 540)
    world = World(game.frame)
    ...
    game.run()                       # Builds the game and opens it
    game.export("linux", "web")      # Finished games in the folder "export"

The rules, which run inside the game, use  import lapix  too. There it is another module, with lapix.objects, lapix.player, lapix.every_frame
and so on: engine/python/rules.py."""
from .build import BuildError
from .game import Game, NotYet, World, picture
from .project import open_game

__all__ = ["Game", "World", "open_game", "picture", "BuildError", "NotYet"]


def __getattr__(name):
    if not name.startswith("__"):
        from .editor import code
        if name in code.RULES:
            raise AttributeError("lapix.%s only works in the rules, which run inside the game: put it into rules.py" % name)
    raise AttributeError("lapix has no %s. The script that makes a game uses %s" % (name, ", ".join(__all__)))

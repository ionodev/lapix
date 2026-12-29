"""lapix play game.py screen_play.py"""
wait(0.5); picture("start")
dot = lambda x, y: (x * 3, y * 3)                              # From a picture 240 high into 720
expect(ask("lapix.player.frozen"), "the player waits while there are buttons")
click(*dot(160, 102)); type("Ada!"); press("backspace"); press("left"); press("left"); type("x"); wait(0.1)
expect(ask("lapix.field('Name').value") == "Axda", "typed, with the cursor in between: %r" % ask("lapix.field('Name').value")); press("enter"); wait(0.1); expect(ask("log") == ["entered"], "Enter is told")
click(*dot(160, 146)); wait(0.1); expect(ask("log")[-1] == "Green" and ask("lapix.list('Colours').chosen") == 1, "a row: %s" % ask("log")); picture("chosen")
press("tab"); wait(0.1); press("tab"); wait(0.1); picture("focus")
ask("setattr(lapix.list('Colours'), 'rows', ['a', 'b'])"); expect(ask("lapix.list('Colours').value") == "b", "other rows")
ask("setattr(lapix.button('Play'), 'enabled', False)"); click(*dot(160, 72)); wait(0.1); expect("play" not in "".join(ask("log")), "one that is off does nothing")
ask("setattr(lapix.button('Play'), 'enabled', True)"); click(*dot(160, 72)); wait(0.2)
expect(ask("log")[-1] == "play Axda" and not ask("lapix.button('Play').shown") and not ask("lapix.player.frozen"), "the button: %s" % ask("log"))

picture("behind"); camera = get("Camera.place"); player = ask("lapix.player.position")
expect(20 < player[2] - camera[2] < 34, "the wall behind keeps the camera near: %s" % (camera,)); expect(abs(get("Man.y")) < 0.2 and abs(get("Man.z") - player[2]) < 0.5, "the figure stands there")
hold("w", 0.8); expect(ask("lapix.player.position")[2] > 25, "walks"); expect(ask("lapix.player._doing") in ("stand", "walk"), "its frames"); hold("w", 0.7); picture("pushed")
expect(get("Ball.z") > 43, "the figure pushes, not the camera: %s" % get("Ball.z")); expect(ask("lapix.player.position")[2] - get("Camera.z") > 40, "far enough from the wall")
hold("s", 0.4); wait(0.2); expect(abs(abs(ask("lapix.player.facing") % 360) - 180) < 30, "it turns towards the camera: %s" % ask("lapix.player.facing"))
look(700, 0); wait(0.3); picture("turned")

press("escape"); wait(0.3); expect(ask("lapix.menu('Pause').is_open"), "the menu"); picture("menu"); press("down"); wait(0.1); press("enter"); wait(0.2)
expect(ask("log")[-1] == "Quit" and not ask("lapix.menu('Pause').is_open"), "a plain row is told: %s" % ask("log")); n = len(ask("log")); wait(0.3); expect(len(ask("log")) == n, "once")

ask("lapix.go_to('Cellar', fade=0.5)"); wait(0.25); expect(ask("lapix.level") == "Yard", "first it gets dark"); picture("fading"); wait(0.5); expect(ask("lapix.level") == "Cellar", "then the other level"); wait(0.6)
picture("cellar"); ask("lapix.go_to('Yard')"); wait(0.3); expect(ask("lapix.player.figure.name") == "Man", "back behind the figure"); picture("back")

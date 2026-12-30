# Everything there is

Made by `tools/reference.py`. In a terminal: `lapix features WORDS`.

- [Beginning a game](#beginning-a-game)
- [The game](#the-game)
- [Making the world](#making-the-world)
- [The camera](#the-camera)
- [The frame](#the-frame)
- [In the rules: general](#in-the-rules-general)
- [In the rules: objects](#in-the-rules-objects)
- [In the rules: the player](#in-the-rules-the-player)
- [In the rules: mouse](#in-the-rules-mouse)
- [In the rules: gamepads](#in-the-rules-gamepads)
- [In the rules: sounds](#in-the-rules-sounds)
- [Conditions of events](#conditions-of-events)
- [Actions of events](#actions-of-events)

## Beginning a game

| | |
|---|---|
| `Game(name, width=640, height=480, level='Level 1', folder=None, ps1=False)` | A game: its window, its level, its files and sounds. run() plays it, export() makes finished games. |
| `World(frame, background=(120, 170, 230), ambient=(110, 110, 110), fog=None, smooth_edges=0, far=5000, fog_changes=False)` | The world of a game: a camera, materials and everything that is in it. x goes right, y up, z away; angles are in degrees. |
| `picture(size, colour, round=False)` | A picture of one colour, to try things before there are real ones: a box, or a circle with round=True. |

## The game

| | |
|---|---|
| `add_files(*paths)` | Files or folders that the running game reads, from the game's folder. Models, pictures and sounds that were added are there by themselves. |
| `add_level(name)` | Another level: World(game.add\_level("Cellar")). In the rules, lapix.go\_to("Cellar") brings the player there. Panels, texts and menus of any world are there in all levels. Things in different levels can have the same name. |
| `add_reporter(key='F8', finished=False)` | The bug reporter: this key stops the running game, and marks on its picture and a note are kept in the folder reports/. It is there without this line, but not in games that were exported. finished=True gives it to them too. key=None takes it away. See guides/reports.md. |
| `add_sound(path, name=None)` | A sound file. Gives a sound: .play() |
| `export(*targets, to=None)` | Finished games for "linux", "windows", "mac" and "web", in the folder `to` (normally "export"). Returns their folders. |
| `frame` | What the World is made in: World(game.frame). |
| `open_frame(path, name=None)` | Loads a level that was made in the level editor (lapix edit), from the game's folder. Gives its World. |
| `run(wait=True, debug=False)` | Starts the game. While it runs, files that you save show in it. debug: with a debugger that takes commands in the terminal, see lapix/debug.py. Finished games never have it. |

## Making the world

| | |
|---|---|
| `add_billboard(name, width, height, at=(0, 0, 0), material=None)` | A flat picture that always faces the camera. |
| `add_body(name, kind='falls', shape='box', weight=1, bounce=0, grip=0.5)` | From now on all things of this name are bodies: they fall, roll, stack and push each other. The solid files of the level's models are floors and walls for them by themselves. |
| `add_box(name, size=(10, 10, 10), at=(0, 0, 0), material=None, turned=(0, 0, 0))` | size: width, height, depth. at: its middle. Several places make copies: at=[(0, 5, 0), (20, 5, 0)]. That goes for everything here. |
| `add_button(name, words, x, y, width, height=24, shown=True)` | A button, in pixels of a picture 240 high as add\_textbox(). It is pressed with the mouse, or chosen with Tab or the arrow keys and pressed with Enter. While a button, field or list is shown, the mouse is free and the player stands still. In the rules: lapix.button(name).pressed, .words, .show() and .hide(). |
| `add_cone(name, width=10, height=10, at=(0, 0, 0), material=None, turned=(0, 0, 0), detail=24)` | at: the middle of its lower end. |
| `add_cylinder(name, width=10, height=10, at=(0, 0, 0), material=None, turned=(0, 0, 0), detail=24)` | at: the middle of its lower end. |
| `add_empty(name, at=(0, 0, 0))` | Something that is only a place, for the rules to find, or to attach things to. |
| `add_events(*files)` | What happens in the game, from event lists: files that end in .events, which the editor makes. Text boxes, sounds and levels that they use and the game doesn't have yet are added. Rules in Python can stand beside them: add\_python(). |
| `add_field(name, x, y, width, height=24, value='', hint='', most=40, shown=True)` | A line to type in. hint: grey words while it is empty. most: how many letters. In the rules: lapix.field(name).value and .entered. |
| `add_ground(name, width, depth, at=(0, 0, 0), material=None, repeat=1, tiles=20)` | A flat floor. repeat: how many times the material's picture fits across. For hills there is add\_terrain(). |
| `add_joint(kind, thing, other=None, at=None, to=None, axis=(0, 1, 0), limits=None, length=None, stiffness=200, damping=None)` | Holds a body to another one, or to the world without other. thing and other are names; "Plank#2" is the second plank. |
| `add_light(name, at=(0, 100, 0), colour=(255, 255, 255), reach=500, direction=None, cone=0, sun=False, moving=False)` | A lamp. Eight shine at a time: those that reach nearest to the camera. |
| `add_list(name, x, y, width, height, rows=(), shown=True)` | Rows to choose from, 15 pixels each and 6 more. It scrolls if there are more. In the rules: lapix.list(name).rows, .chosen, .value, .pressed and .add(). |
| `add_material(name, colour=(255, 255, 255), picture=None, shiny=0, glow=None, lit=True, blend=None, repeat=True, pixels=False, both_sides=False, fog=True, flow=None, shader=None, values=None)` | What a surface looks like. picture: a file, or a picture made with PIL. |
| `add_menu(name, x, y, width, height, tab=None)` | A menu, for pauses and settings. Give it one line for the title and one for each row. While it is open, the world is darker and the player stands still. In the rules: lapix.menu(name).open(title, rows), .close() and .is\_open. |
| `add_model(name, path, at=(0, 0, 0), material=None, turned=(0, 0, 0), scale=1, box=(0, 0, 0), animated=False, solid=None, looks=(), still=False, moving=False, swing=None, within=None, shadow=None)` | A model from a file in the game's folder: .ply or .obj, and .b3d for people and animals that move, with animated=True. |
| `add_panel(name, x, y, width, height, picture=None)` | A picture that stays in front of the camera, for messages, menus and scores. Everything is in parts of the view's height: x and y are the middle, from the middle of the view. picture: a file in the game's folder. In the rules, .picture changes it and None hides it. |
| `add_particles(name, at=(0, 0, 0), material=None, amount=50, seconds=(0.5, 1), speed=20, direction=(0, 1, 0), spread=15, size=(2, 4), colours=((255, 255, 255), (255, 255, 255)), area=None, gravity=0, fade=0.3, source=None, grow=1, turn=0, pull=None)` | Fire, smoke, sparks, rain, snow... amount: new ones per second. seconds and size: between these two. speed: units per second. |
| `add_python(name='Rules', script='')` | What happens in the game: a file with the rules, or the rules themselves. Several share their names, as if they were one. |
| `add_sky(picture)` | A picture all around: the left and right edges meet behind the player, the middle row is the horizon. Or the six pictures of a skybox, as {"front": ..., "right": ..., "back": ..., "left": ..., "up": ..., "down": ...}: the player looks to the front first. |
| `add_sphere(name, radius=5, at=(0, 0, 0), material=None, detail=24)` | A ball. detail: how round it is. |
| `add_sun(name='Sun', direction=(1, -2, 1), colour=(255, 255, 255))` | Light from one direction for the whole world. |
| `add_terrain(name, heights, width, depth, height, at=(0, 0, 0), material=None, repeat=1, detail=64, file=None)` | A landscape. heights: a picture (black is low, white is high) or a function of x and z, from 0 to 1, giving 0 to 1. |
| `add_text(name, words, at=(0, 0, 0), size=20, colour=(255, 255, 255), bold=True, font=None, letters='')` | Text at a place in the world, such as a name above a head. It faces the camera and doesn't get smaller with distance. |
| `add_textbox(name, x, y, width, height, box=True, tab=None)` | Words in pixel letters in front of the camera, as console games had. Everything is in pixels of a picture 240 high: x and y are the top left corner, from the picture's own corner. A line needs 15 pixels, and the border 6 more. box: a dark, half see-through box behind them; False for none. tab: where the words after a tab start. In the rules: lapix.text(name).write("..."), .say("...", "..."), .next() and .hide(). |
| `add_water(name, width, depth, at=(0, 0, 0), material=None, waves=1, tiles=30, length=60, seconds=2, repeat=1)` | Water with moving waves. waves: how high they are. length: from one to the next. seconds: until the next one has come. repeat: how often its picture is there in each direction. For clear water use a see-through picture and blend="picture". |
| `add_wet_ground(lights, kinds, ground, corner, cell, near=90, metal=(), metal_things=('', ''))` | The ground mirrors lamps: each one near the camera shows as a long streak where a mirror would show it. |
| `first_person(*solid, speed=30, run=None, jump=60, gravity=150, height=14, step=4, turning=0.12, keys=('w', 's', 'a', 'd', 'space'), ghosts=False, unfinished=False)` | Look around with the mouse and walk with the keys. Escape lets go of the mouse, and catches it again. |
| `set_gravity(x=0, y=-80, z=0)` | How much faster bodies fall each second. A person is 14 units high, so -80 is about as on earth. lapix.gravity() changes it later. |
| `third_person(figure, *solid, distance=45, aside=0, above=4, moves=None, frames_a_second=25, **how)` | The same as first\_person(), seen from behind: the camera follows a figure, and never goes through walls. figure: a model of this world. distance, aside, above: where the camera is, from the eyes. moves: which frames an animated model plays, {"stand": (0, 60), "walk": (61, 90), "run": (91, 110), "jump": (111, 130)}. A file of the same name that ends in .json, as crocotile/figure.py writes, is read for them. how: everything that first\_person() knows. |

## The camera

| | |
|---|---|
| `ground` | The file with its floors and walls, or "". |
| `look(from_, at)` | Where the camera is when the game starts, and the point it looks at. |

## The frame

| | |
|---|---|
| `add_fullscreen(key='F11', at_start=True)` | The game fills the screen. key: what switches between that and a window. at\_start: whether it begins that way. |

## In the rules: general

| | |
|---|---|
| `objects` | Every object of a name: lapix.objects["Coin"]. Loop over it, or use it like a single one. |
| `materials` | lapix.materials["Water"].speed = 2 changes a value of the shader that the game gave a material. |
| `sounds` | lapix.sounds["name"].play() |
| `mouse` | .x .y .left .right |
| `player` | The one who walks, after first\_person(). |
| `panel(name, x=None, y=None, picture=None)` | A picture in front of the 3D world: lapix.panel("Message").picture = "text/2.png" |
| `text(name)` | Words from add\_textbox(): lapix.text("Talk").say("Hello!") |
| `menu(name)` | A menu from add\_menu(): .title, .rows, .open() and .close(). |
| `settings(game, **start)` | What the player chose, kept until the next time: lapix.settings("My game", music=5) |
| `key_down(key)` | While a key is held down. |
| `at_start` | @lapix.at\_start above a function: it runs once, when the frame starts. |
| `every_frame` | @lapix.every\_frame above a function: it runs on every tick, usually 60 times a second. |
| `time()` | Seconds since the game started. |
| `frame_size()` | (width, height) |
| `shared()` | A dict that all frames share, for things to remember. |
| `typed(on=True)` | What was typed since the last time, with the player's own keyboard: ["H", "i", "enter"]. Letters and signs come as they are; the others are backspace, delete, enter, tab, escape, left, right, up, down, home, end, page up, page down, wheel up and wheel down. The first time starts to listen, and typed(False) stops. |
| `view(angle=72)` | How many degrees the camera sees from top to bottom: 72 at first, less is like a telescope. |
| `see_far(distance)` | How far the camera sees. World(far=...) is what it starts with. |
| `wet_ground(wet)` | How wet the ground is that World.add\_wet\_ground() made, from 0 to 1. |
| `draw_reach(much)` | How much further than usual models with within= are drawn. 1 is usual. |
| `ray(start, direction, far=1000, ignore=None)` | What is in a straight line from a place, as a Hit, or None: hit.thing (None for scenery), hit.place, hit.facing and hit.far. |
| `under_mouse(far=100000, ignore=None)` | What the mouse points at, as from ray(), or None. While the mouse turns the view, that is the middle of the picture. |
| `gravity(x=0, y=-80, z=0)` | How much faster bodies fall each second, and where to. (0, 0, 0) lets them float. |
| `go_to(level, at=None, looking=None, fade=0)` | To another level, before the next tick. Everything there is as it was left, and what the player carries with attach\_to() comes along. |
| `restart()` | This level from its beginning, before the next tick: its things, the player and all that waits are as at the start. What the rules remember stays, such as a score, and so do texts and menus. |
| `on_enter(level)` | @lapix.on\_enter("Cellar") above a function: it runs each time when the player comes to this level. For the first level also when the game starts. |
| `key_pressed(key)` | Only in the moment when a key goes down. key\_down() is true as long as it is held. |
| `mouse_pressed(button='left')` | Only in the moment when a button of the mouse goes down: "left", "right" or "middle". |
| `pad_pressed(button)` | Only in the moment when a button of any gamepad goes down. lapix.pad.down() has their names. |
| `every(seconds, name='every')` | True once in so many seconds: if lapix.every(2, "wave"): ... name: another one for each place in the rules that asks. |
| `after(seconds, function, *given)` | Runs a function later, once: lapix.after(3, open\_gate). |
| `begins(name)` | For what shall happen once while something goes on: if near and lapix.begins("near"): ... True in the first tick, and again after a break. |
| `just_started()` | Only in the first tick of the game. |
| `just_entered(level=None)` | Only in the moment when the player comes to a level, or to this one. For the first level also when the game starts. |
| `as_text(value)` | How a text shows a value: 3 instead of 3.0, and 0.33 instead of 0.3333333. |
| `fade(much=1.0, seconds=0.5, colour=(0, 0, 0), then=None)` | Lets the picture disappear behind a colour, 1 is all of it, and 0 brings it back. then: a function that runs when it is done. |
| `all_of(*names)` | Every object of several names, as one list: lapix.all\_of("Bat", "Rat"). |
| `button(name)` | A button, field or list of the game: .show(), .hide(), .shown, .enabled, .pressed. |
| `field(name)` | A button, field or list of the game: .show(), .hide(), .shown, .enabled, .pressed. |
| `list(name)` | A button, field or list of the game: .show(), .hide(), .shown, .enabled, .pressed. |
| `level()` | The name of the level where the player is. |
| `join(thing, other=None, kind='fixed', at=None, to=None, axis=(0, 1, 0), limits=None, length=None, stiffness=200, damping=None)` | Holds a body to another one, or to the world with None: kind is "fixed", "hinge", "ball", "rope" or "spring". Gives a Joint: joint.release() lets go. |
| `when_touching(one, other, ended=False)` | @lapix.when\_touching("Ball", "Goal") above a function: it runs once each time when they begin to touch, with the two as its arguments. ended=True: when they stop. The first one is a body, or a "touch" zone. |
| `fog(much=1.0)` | 0: no fog. 1: as World(fog=...) says. 2: twice as near. Only in a world with fog\_changes=True. |
| `lines(lines)` | Lines in the world, until the next call: [((x, y, z), (x, y, z), (red, green, blue)), ...]. For finding faults. |
| `screenshot(path)` | Keeps the next picture as a PNG file. |
| `arguments()` | What was written after the game's name when it was started: ./play.sh -console gives ["-console"]. |
| `quit()` | Ends the game. |
| `letters()` | The pixel font of add\_textbox(), for rules that draw words themselves: letters()["A"] is (width, 14 rows of bits), the highest of 16 bits on the left. |
| `save(name, data)` | lapix.save("evening", {"place": (1, 2, 3)}): keeps numbers, texts, lists, dictionaries, True, False and None under a name, also after the game has ended. |
| `load(name, default=None)` | What save() kept under this name, or default. Tuples come back as lists. If the save is damaged, it is the one before it. |
| `saves()` | All saves that load() can read, the newest first: {name: when it was made}, in seconds as time.time() counts them. |
| `forget(name)` | Removes a save, and the one before it. True if it is gone. |
| `was_called(*names)` | lapix.was\_called("Old name"): for a game that has another name now. If it has no saves or settings yet, it takes over those from under its old name, or the first of several that has some. They also stay where they were. Ask before the first load() and settings(). |
| `translate()` | Your function that gets every text before it is drawn, and returns what is drawn. For games in several languages. |
| `crt(much=1.0)` | The picture looks like an old television's: bulging glass, lines, glow. From 0, which is off and costs nothing, to 1. For a setting of the player's: not everybody likes it. Screenshots stay without it. |
| `any_key()` | Whether anything is pressed: a key, a button of the mouse or of a gamepad. For "press any key". |
| `may_sound()` | Whether sounds can be heard yet. In a browser only after the player pressed a key or clicked, and Escape doesn't count. |
| `pad_down(button)` | While a button of any gamepad is held, as key\_down() for keys: lapix.pad\_down("a"). lapix.pad.down() has their names. |
| `pad` | All gamepads together, for one player: lapix.pad.left is the left stick, lapix.pad.down("a") a button. |
| `pads` | The gamepads that are plugged in, for several players. |

## In the rules: objects

| | |
|---|---|
| `name` | The name of the object. |
| `exists` | False when it was destroyed. |
| `destroy()` | Removes it. |
| `hit` | What it touched since the last tick, following real shapes, or None. Needs let\_collide(). |
| `glide_to(x, y, z, speed)` | Moves by itself. speed: units per second. It goes on until it arrives, or until halt(). |
| `follow_path(places, speed)` | Glides past all these (x, y, z) places. |
| `halt()` | Stops gliding. |
| `gliding` | While glide\_to() or follow\_path() moves it. |
| `height_at(x, z)` | How high a landscape is at a place, or None beside it. |
| `text` | What a String shows. Change it to show something else. |
| `emit(amount)` | How many particles per second it makes from now on. 0 stops it. |
| `refresh()` | Look again where it is. Needed when the engine moves something that the rules have moved too. |
| `x` | Where it is, to the right. |
| `y` | Where it is, upwards. |
| `z` | Where it is, away from the camera. |
| `pitch` | Nodding, in degrees. |
| `yaw` | Turning, in degrees. |
| `roll` | Tilting, in degrees. |
| `position` | (x, y, z) |
| `rotation` | (pitch, yaw, roll): nodding, turning and tilting |
| `scale` | 1 is normal. |
| `target` | Only for a camera: the point it looks at |
| `move_to(x, y, z)` | Puts it somewhere in the world. |
| `look_at(x, y, z)` | Points a camera at a place. |
| `move_forward(distance)` | Moves over the ground, the way it is turned. |
| `face(x, z)` | Turns towards a place on the ground. |
| `distance_to(other)` | How far it is from another object. |
| `box` | Its (width, height, depth) in the world, without counting how it is turned. |
| `touches(other)` | Whether the boxes around two objects overlap. |
| `visible` | Change it to show or hide. |
| `paint(material)` | material: the name it got when the game was built. |
| `play_frames(first, last, speed=25)` | Plays a part of an animated model's frames. |
| `colour` | The light of a lamp: (red, green, blue), 0 to 255 |
| `reach` | The light of a lamp: (red, green, blue), 0 to 255 |
| `cone` | The light of a lamp: (red, green, blue), 0 to 255 |
| `burst(count)` | So many particles at once, such as an explosion. emit() makes them all the time. |
| `attach_to(other, bone=None, at=(0, 0, 0), turned=(0, 0, 0))` | From now on it goes where the other object goes, turned like it, until detach(). The engine does that for each picture. |
| `detach()` | It stays where it is now. |
| `attached_to` | What it is attached to, or None. |
| `velocity` | How fast a body goes: (x, y, z) units per second. Setting it throws one that falls. |
| `spin` | How fast a body turns around x, y and z, in degrees per second. |
| `push(x, y, z, at=None)` | A knock for a body that falls. One that weighs 1 gets faster by (x, y, z) units per second, one that weighs 10 by a tenth of that. |
| `touching` | Everything that a body touches now, or that is in a "touch" zone: a list of objects. |
| `create(*place)` | place: x, y, or x, y, z in a 3D world. |

## In the rules: the player

| | |
|---|---|
| `run` | Its speed while shift is held, or None. |
| `flying` | True: through walls and up into the air, for looking at a level. |
| `frozen` | True stops walking and looking, for a conversation or a menu. |
| `escapes` | Whether Escape lets go of the mouse. A menu does that by itself. |
| `walked` | How far it has walked, for footsteps. |
| `solid` | The names of what it walks on and bumps into. |
| `camera` | The name of its camera. |
| `speed` | How fast it walks, in units per second. |
| `jump` | How fast it goes up when it jumps. 0: it can't jump. |
| `gravity` | How much faster it falls each second. |
| `height` | How high its eyes are. |
| `step` | How high a step it still walks up. |
| `keys` | The keys for forward, back, left, right and jump. |
| `turning` | Degrees for each pixel of the mouse. |
| `falling` | How fast it falls now. |
| `standing_on` | What it stands on, or None. |
| `bodies` | People and animals it can't walk through: {name: (half the width, height)}. |
| `on_ground` | Whether it stands on something. |
| `pace` | How fast it walks now. |
| `position` | (x, y, z) of the eyes. Changing it puts the player somewhere else at once. |
| `heading` | (turn, tilt) in degrees: 0, 0 looks along z, 90, 0 along x. |
| `ahead` | (x, y, z): one step in the direction it looks. |
| `looks_at(thing, far=20, angle=25)` | Whether something is close and in the middle of the view. From behind: close, and in front of the figure. |
| `ground_below()` | How high the ground is under the feet, or None if there is none. Looks from as high as the eyes. |
| `inside()` | The name of a box the eyes are in, which should never happen. |
| `free_pointer(free=True)` | Lets go of the mouse, for a menu, or catches it again. |
| `solid_lines(far=80)` | The edges of everything it can stand on or bump into nearby, for lapix.lines(): floors green, walls red, bodies yellow. |
| `pad_turning` | Degrees a second when the right stick is all the way: to the side, up and down. A minus turns it around. |
| `pad_jump` | The button of a gamepad for jumping, or None. |
| `pad_run` | The button of a gamepad that switches running on and off, or None. |
| `pad_sink` | The button of a gamepad that goes down while flying, or None. |
| `touches(thing)` | Whether the player's body overlaps the box around a thing. |

## In the rules: mouse

| | |
|---|---|
| `x` | Where the mouse is, from the left. |
| `y` | Where the mouse is, from the top. |
| `left` | Whether the left button is held. |
| `right` | Whether the right button is held. |

## In the rules: gamepads

| | |
|---|---|
| `number` | 1 for the first one. A pad keeps it while it is plugged in. |
| `down(button)` | While a button is held: a, b, x, y, left shoulder, right shoulder, left trigger, right trigger, back, start, up, down, left, right, guide, and left stick or right stick when it is pressed in. |
| `left` | The left stick: (to the right, up), from -1 to 1. (0, 0) in the middle, and without a pad. |
| `right` | The right stick, as left. |
| `left_trigger` | How far it is pulled, from 0 to 1. |
| `right_trigger` | How far it is pulled, from 0 to 1. |
| `is_there` | Whether it is plugged in. Browsers only tell after a button was pressed. |
| `name` | What the pad says it is, or "" if it isn't there. |

## In the rules: sounds

| | |
|---|---|
| `play(channel=None, times=1, volume=None, pan=0, speed=1.0, start=0.0, at=None, reach=200)` | channel: 1 or more, for a sound that changes later. times: 0 plays it again and again. volume: 0 to 100. |
| `stop()` | Stops this sound. |
| `set_volume(channel, volume)` | volume: 0 to 100. |
| `set_pan(channel, pan)` | -100 for the left side, 0 for the middle, 100 for the right side. |
| `set_speed(channel, speed)` | 2 is twice as fast and an octave higher, 0.5 half as fast and an octave lower. |
| `pause(channel=None)` | One channel, or everything that plays now. |
| `resume(channel=None)` | Goes on after pause(). |
| `stop(channel=None)` | One channel, or everything. |
| `position(channel)` | How many seconds of its sound were played, or None if the channel is silent. |
| `go_to(channel, seconds)` | Plays on from there. |
| `is_playing(channel)` | Whether a channel plays something now. |

## Conditions of events

| In the editor | In the file |
|---|---|
| Always | `always` |
| Never | `never` |
| *percent* chances out of 100 at random | `chance`, `percent` |
| *value* *how* *number* | `value`, `value`, `how`, `number` |
| *value* = *words* | `string`, `value`, `words` |
| *number* *how* *other* | `compare`, `number`, `how`, `other` |
| Run this event once | `one time` |
| Only one action when event loops | `once` |
| Restrict actions for *seconds* seconds | `restrict`, `seconds` |
| Group *group* is activated | `group on`, `group` |
| On loop *loop* | `on loop`, `loop` |
| Python: *code* | `python`, `code` |
| Start of frame | `frame starts` |
| Start of application | `start` |
| Start of frame *level* | `enters`, `level` |
| Current frame is *level* | `in level`, `level` |
| Every *seconds* seconds | `every`, `seconds` |
| Timer equals *seconds* seconds | `after`, `seconds` |
| Timer is less than *seconds* seconds | `timer less`, `seconds` |
| Timer is greater than *seconds* seconds | `timer greater`, `seconds` |
| Upon pressing *key* | `pressed`, `key` |
| Repeat while *key* is pressed | `held`, `key` |
| Mouse pointer is over *thing* | `clicked`, `thing` |
| User clicks with *button* button | `click`, `button` |
| User clicks with *button* button on *thing* | `clicks on`, `button`, `thing` |
| Upon pressing *button* on a gamepad | `pad pressed`, `button` |
| Repeat while *button* is pressed on a gamepad | `pad held`, `button` |
| Player is on the ground | `on ground` |
| Player is standing on *thing* | `stands on`, `thing` |
| Player is looking at *thing* closer than *far* | `looked at`, `thing`, `far` |
| *part* of Player *how* *number* | `player place`, `part`, `how`, `number` |
| Collision between *thing* and *to* | `collides`, `thing`, `to` |
| *thing* is overlapping *to* | `touches`, `thing`, `to` |
| *thing* is moving to a position | `gliding`, `thing` |
| *thing* is closer than *far* to *to* | `near`, `thing`, `far`, `to` |
| *part* of *thing* *how* *number* | `place`, `thing`, `part`, `how`, `number` |
| Pick *thing* at random | `random one`, `thing` |
| Pick *thing* closest to *to* | `closest`, `thing`, `to` |
| Number of *thing* *how* *number* | `count`, `thing`, `how`, `number` |
| *thing* is visible | `visible`, `thing` |
| *value* of *thing* *how* *number* | `own`, `thing`, `value`, `how`, `number` |
| *value* of *thing* = *words* | `own string`, `thing`, `value`, `words` |
| Flag *value* of *thing* is on | `flag`, `thing`, `value` |
| *text* is still writing | `says`, `text` |
| Button *control* clicked | `button`, `control` |
| Enter pressed in *control* | `entered`, `control` |
| Line selected in *control* | `listed`, `control` |
| *control* is visible | `shown`, `control` |
| Option *row* of *menu* selected | `picked`, `menu`, `row` |
| *menu* is open | `menu open`, `menu` |

## Actions of events

| In the editor | In the file |
|---|---|
| Set *value* to *number* | `set`, `value`, `number` |
| Add *number* to *value* | `add`, `value`, `number` |
| Subtract *number* from *value* | `subtract`, `value`, `number` |
| Set *value* to *words* | `set string`, `value`, `words` |
| Activate group *group* | `group on`, `group` |
| Deactivate group *group* | `group off`, `group` |
| Start loop *group* *number* times | `run`, `group`, `number` |
| Python: *code* | `python`, `code` |
| Play sample *sound* | `sound`, `sound` |
| Play and loop sample *sound* | `loop`, `sound` |
| Play sample *sound* at *to* | `sound at`, `sound`, `to` |
| Stop sample *sound* | `silence`, `sound` |
| Next frame | `next frame` |
| Previous frame | `previous frame` |
| Jump to frame *level*, fade *fade* seconds | `level`, `level`, `fade` |
| Restart the current frame | `restart` |
| End the application | `quit` |
| Fade out in *seconds* seconds to *colour* | `fade out`, `seconds`, `colour` |
| Fade in in *seconds* seconds | `fade in`, `seconds` |
| Save the global values | `save` |
| Load the global values | `load` |
| Wait *seconds* seconds | `wait`, `seconds` |
| Create *thing* at (*x*, *y*, *z*) | `create`, `thing`, `x`, `y`, `z` |
| Create *thing* at *to* | `create at`, `thing`, `to` |
| Set position at (*x*, *y*, *z*) | `put player`, `x`, `y`, `z` |
| Set speed to *number* | `player speed`, `number` |
| Set jump strength to *number* | `player jump`, `number` |
| Ignore control | `freeze` |
| Restore control | `unfreeze` |
| *thing*: Stop | `halt`, `thing` |
| *thing*: Move to (*x*, *y*, *z*) with speed *speed* | `glide`, `thing`, `x`, `y`, `z`, `speed` |
| *thing*: Move to *to* with speed *speed* | `glide to`, `thing`, `to`, `speed` |
| *thing*: Move *way* by *speed* per second | `move`, `thing`, `way`, `speed` |
| *thing*: Move forward by *speed* per second | `forward`, `thing`, `speed` |
| *thing*: Apply impulse *way* of *speed* | `push`, `thing`, `way`, `speed` |
| *thing*: Launch where Player looks with speed *speed* | `throw`, `thing`, `speed` |
| *thing*: Attach to Player | `hold`, `thing` |
| *thing*: Detach | `let go`, `thing` |
| *thing*: Set position at (*x*, *y*, *z*) | `put`, `thing`, `x`, `y`, `z` |
| *thing*: Set position at *to* | `put at`, `thing`, `to` |
| *thing*: Set *part* to *number* | `set part`, `thing`, `part`, `number` |
| *thing*: Look in the direction of *to* | `face`, `thing`, `to` |
| *thing*: Rotate by *speed* degrees per second | `turn`, `thing`, `speed` |
| *thing*: Play animation frames *first* to *last* | `frames`, `thing`, `first`, `last` |
| *thing*: Make invisible | `hide`, `thing` |
| *thing*: Make reappear | `show`, `thing` |
| *thing*: Set material to *material* | `paint`, `thing`, `material` |
| *thing*: Emit *number* particles | `burst`, `thing`, `number` |
| *thing*: Set light colour to *colour* | `light`, `thing`, `colour` |
| *thing*: Set light reach to *number* | `reach`, `thing`, `number` |
| *thing*: Set *value* to *number* | `set own`, `thing`, `value`, `number` |
| *thing*: Add *number* to *value* | `add own`, `thing`, `value`, `number` |
| *thing*: Subtract *number* from *value* | `subtract own`, `thing`, `value`, `number` |
| *thing*: Set *value* to *words* | `set own string`, `thing`, `value`, `words` |
| *thing*: Set flag *value* on | `flag on`, `thing`, `value` |
| *thing*: Set flag *value* off | `flag off`, `thing`, `value` |
| *thing*: Toggle flag *value* | `toggle`, `thing`, `value` |
| *thing*: Multiply scale by *number* | `size`, `thing`, `number` |
| *thing*: Destroy | `destroy`, `thing` |
| *text*: Set text to *words* | `write`, `text`, `words` |
| *text*: Write *words* letter by letter | `say`, `text`, `words` |
| *text*: Clear | `clear`, `text` |
| *control*: Change text to *words* | `words`, `control`, `words` |
| *control*: Set text to *words* | `fill`, `control`, `words` |
| *control*: Add line *words* | `add row`, `control`, `words` |
| *control*: Reset | `clear list`, `control` |
| *control*: Make visible | `show control`, `control` |
| *control*: Make invisible | `hide control`, `control` |
| *menu*: Open | `open menu`, `menu` |
| *menu*: Close | `close menu`, `menu` |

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
| `add_check(name, words, x, y, width, height=24, checked=False, shown=True)` | A box to tick, with words beside it. In the rules: lapix.button(name).checked |
| `add_combo(name, x, y, width, height=24, rows=(), shown=True)` | A button that opens a list, and shows what was chosen. In the rules: lapix.button(name).value, .chosen, .rows and .changed |
| `add_cone(name, width=10, height=10, at=(0, 0, 0), material=None, turned=(0, 0, 0), detail=24)` | at: the middle of its lower end. |
| `add_counter(name, x, y, width=60, height=24, value=0, low=0, high=999999, look='number', of='', digits=0, places=0, colour=(248, 200, 88), second=None, words='', shown=True, player=1)` | A number on the screen. look: "number", "bar right", "bar left", "bar up", "bar down" or "hidden". of: "score" or "lives" of a player instead of a value of its own. digits: so many at least. places: after the point. colour, second: of the bar, from one to the other. In the rules: lapix.counter(name).value |
| `add_cylinder(name, width=10, height=10, at=(0, 0, 0), material=None, turned=(0, 0, 0), detail=24)` | at: the middle of its lower end. |
| `add_empty(name, at=(0, 0, 0))` | Something that is only a place, for the rules to find, or to attach things to. |
| `add_events(*files)` | What happens in the game, from event lists: files that end in .events, which the editor makes. Text boxes, sounds and levels that they use and the game doesn't have yet are added. Rules in Python can stand beside them: add\_python(). |
| `add_field(name, x, y, width, height=24, value='', hint='', most=40, shown=True)` | A line to type in. hint: grey words while it is empty. most: how many letters. In the rules: lapix.field(name).value and .entered. |
| `add_ground(name, width, depth, at=(0, 0, 0), material=None, repeat=1, tiles=20)` | A flat floor. repeat: how many times the material's picture fits across. For hills there is add\_terrain(). |
| `add_high_scores(name, x, y, width=200, height=126, rows=(), count=8, shown=True)` | A table of the best scores, which keeps itself. rows: [(score, name), ...] at first. In the rules: lapix.counter(name).add(score, name), .is\_high(score), .ask(score, field) |
| `add_joint(kind, thing, other=None, at=None, to=None, axis=(0, 1, 0), limits=None, length=None, stiffness=200, damping=None)` | Holds a body to another one, or to the world without other. thing and other are names; "Plank#2" is the second plank. |
| `add_light(name, at=(0, 100, 0), colour=(255, 255, 255), reach=500, direction=None, cone=0, sun=False, moving=False)` | A lamp. Eight shine at a time: those that reach nearest to the camera. |
| `add_list(name, x, y, width, height, rows=(), shown=True)` | Rows to choose from, 15 pixels each and 6 more. It scrolls if there are more. In the rules: lapix.list(name).rows, .chosen, .value, .pressed and .add(). |
| `add_material(name, colour=(255, 255, 255), picture=None, shiny=0, glow=None, lit=True, blend=None, repeat=True, pixels=False, both_sides=False, fog=True, flow=None, shader=None, values=None)` | What a surface looks like. picture: a file, or a picture made with PIL. |
| `add_menu(name, x, y, width, height, tab=None)` | A menu, for pauses and settings. Give it one line for the title and one for each row. While it is open, the world is darker and the player stands still. In the rules: lapix.menu(name).open(title, rows), .close() and .is\_open. |
| `add_model(name, path, at=(0, 0, 0), material=None, turned=(0, 0, 0), scale=1, box=(0, 0, 0), animated=False, solid=None, looks=(), still=False, moving=False, swing=None, within=None, shadow=None)` | A model from a file in the game's folder: .ply or .obj, and .b3d for people and animals that move, with animated=True. |
| `add_panel(name, x, y, width, height, picture=None)` | A picture that stays in front of the camera, for messages, menus and scores. Everything is in parts of the view's height: x and y are the middle, from the middle of the view. picture: a file in the game's folder. In the rules, .picture changes it and None hides it. |
| `add_particles(name, at=(0, 0, 0), material=None, amount=50, seconds=(0.5, 1), speed=20, direction=(0, 1, 0), spread=15, size=(2, 4), colours=((255, 255, 255), (255, 255, 255)), area=None, gravity=0, fade=0.3, source=None, grow=1, turn=0, pull=None)` | Fire, smoke, sparks, rain, snow... amount: new ones per second. seconds and size: between these two. speed: units per second. |
| `add_picture(name, x, y, width, height, picture, shown=True)` | A picture on the screen, in pixels of a picture 240 high as add\_textbox(). In the rules: lapix.button(name).picture = "art/two.png", .show(), .hide() and .put(x, y) |
| `add_python(name='Rules', script='')` | What happens in the game: a file with the rules, or the rules themselves. Several share their names, as if they were one. |
| `add_radio(name, x, y, width, height, rows=(), shown=True)` | Rows of which one is chosen, with a mark before each. In the rules: lapix.button(name).chosen, .value and .pressed |
| `add_sky(picture)` | A picture all around: the left and right edges meet behind the player, the middle row is the horizon. Or the six pictures of a skybox, as {"front": ..., "right": ..., "back": ..., "left": ..., "up": ..., "down": ...}: the player looks to the front first. |
| `add_sphere(name, radius=5, at=(0, 0, 0), material=None, detail=24)` | A ball. detail: how round it is. |
| `add_sun(name='Sun', direction=(1, -2, 1), colour=(255, 255, 255))` | Light from one direction for the whole world. |
| `add_terrain(name, heights, width, depth, height, at=(0, 0, 0), material=None, repeat=1, detail=64, file=None)` | A landscape. heights: a picture (black is low, white is high) or a function of x and z, from 0 to 1, giving 0 to 1. |
| `add_text(name, words, at=(0, 0, 0), size=20, colour=(255, 255, 255), bold=True, font=None, letters='')` | Text at a place in the world, such as a name above a head. It faces the camera and doesn't get smaller with distance. |
| `add_textbox(name, x, y, width, height, box=True, tab=None)` | Words in pixel letters in front of the camera, as console games had. Everything is in pixels of a picture 240 high: x and y are the top left corner, from the picture's own corner. A line needs 15 pixels, and the border 6 more. box: a dark, half see-through box behind them; False for none. tab: where the words after a tab start. In the rules: lapix.text(name).write("..."), .say("...", "..."), .next() and .hide(). |
| `add_tooltip(name, words)` | Words that appear while the mouse rests over a button, field, list or another control. In the rules: lapix.button(name).tooltip |
| `add_water(name, width, depth, at=(0, 0, 0), material=None, waves=1, tiles=30, length=60, seconds=2, repeat=1)` | Water with moving waves. waves: how high they are. length: from one to the next. seconds: until the next one has come. repeat: how often its picture is there in each direction. For clear water use a see-through picture and blend="picture". |
| `add_wet_ground(lights, kinds, ground, corner, cell, near=90, metal=(), metal_things=('', ''))` | The ground mirrors lamps: each one near the camera shows as a long streak where a mirror would show it. |
| `first_person(*solid, speed=30, run=None, jump=60, gravity=150, height=14, step=4, turning=0.12, keys=('w', 's', 'a', 'd', 'space'), ghosts=False, unfinished=False)` | Look around with the mouse and walk with the keys. Escape lets go of the mouse, and catches it again. |
| `set_font(name, font='', size=12, bold=False, italic=False)` | The letters of a text, button, field, list or menu. font: a .ttf or .otf file in the game's folder, "" for the pixel font. size: in pixels of a picture 240 high. The pixel font has 12, 24, 36 and so on. What doesn't fit into the box is cut off. In the rules: lapix.text(name).set\_font(font, size, bold, italic) |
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
| `typed(on=True)` | What was typed since the last time, with the player's own keyboard: ["H", "i", "enter"]. Letters and signs come as they are; the others are ctrl a, ctrl c, ctrl v, ctrl x, backspace, delete, enter, tab, escape, left, right, up, down, home, end, page up, page down, wheel up and wheel down. The first time starts to listen, and typed(False) stops. |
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
| `button(name)` | Something on the screen of the game, such as a button, a field, a list, a check box or a counter: .show(), .hide(), .shown, .enabled, .pressed. |
| `field(name)` | Something on the screen of the game, such as a button, a field, a list, a check box or a counter: .show(), .hide(), .shown, .enabled, .pressed. |
| `list(name)` | Something on the screen of the game, such as a button, a field, a list, a check box or a counter: .show(), .hide(), .shown, .enabled, .pressed. |
| `level()` | The name of the level where the player is. |
| `join(thing, other=None, kind='fixed', at=None, to=None, axis=(0, 1, 0), limits=None, length=None, stiffness=200, damping=None)` | Holds a body to another one, or to the world with None: kind is "fixed", "hinge", "ball", "rope" or "spring". Gives a Joint: joint.release() lets go. |
| `when_touching(one, other, ended=False)` | @lapix.when\_touching("Ball", "Goal") above a function: it runs once each time when they begin to touch, with the two as its arguments. ended=True: when they stop. The first one is a body, or a "touch" zone. |
| `fog(much=1.0)` | 0: no fog. 1: as World(fog=...) says. 2: twice as near. Only in a world with fog\_changes=True. |
| `lines(lines)` | Lines in the world, until the next call: [((x, y, z), (x, y, z), (red, green, blue)), ...]. For finding faults. |
| `screenshot(path)` | Keeps the next picture as a PNG file. |
| `arguments()` | What was written after the game's name when it was started: ./play.sh -console gives ["-console"]. |
| `quit(_before=_quit)` | Ends the game. |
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
| `movement(thing)` | How this thing moves, see \_Mover: .speed, .stop(), .go(), .reverse(), .bounce(), .choose(1), .stopped, ... |
| `pointer_shown()` | Whether the pointer of the mouse can be seen. |
| `players()` | Scores and lives: lapix.players[1].score, .lives and .name. .ignored = True: the keys of movements do nothing. |
| `pause_ended()` | Only in the moment when pause\_game() is over. |
| `frame_loaded()` | Only in the moment when load\_frame() has brought everything back. |
| `demo_plays()` | Whether play\_demo() plays now. |
| `paragraph_of(name)` | Which paragraph a text shows, from 1. |
| `paragraphs(name)` | All paragraphs of a text. |
| `all_gone(name, now)` | Only in the moment when the last one is destroyed. name: another one for each place that asks. |
| `mouse_down(button='left')` | While a button of the mouse is held. |
| `moment(tick)` | Whether something that \_Mover wrote down happened just now. |
| `randomize(number)` | The same number gives the same random ones after it. |
| `run_program(words)` | Starts another program of the computer. Not in browsers. |
| `set_loop(name, index)` | For loops of events: which number comes next. None ends the loop. |
| `next_loop(name, now)` | Which number of a loop comes after this one, see set\_loop(). |
| `set_player_key(way, key, player=1)` | Another key for a player: "forward", "back", "left", "right" or "jump". Also for movements that keys steer. |
| `look_from_player(x, y, z)` | Turns the player to a place. |
| `high_score(table, place, what=0)` | The score at a place of a table, from 1, or with what=1 the name. |
| `each_one()` | The object that a loop for each one of the events is at. |
| `group_switched_on(name, on)` | Only in the moment when a group of events is switched on. |
| `frame_time()` | Seconds since this level began, or the player came to it. |
| `set_frame_time(seconds)` | Sets the clock of frame\_time(). |
| `on_leave(level=None)` | @lapix.on\_leave("Cellar") above a function: it runs just before the player goes to another level. Without a name: from any. |
| `on_end(function)` | @lapix.on\_end above a function: it runs when the rules end the game. |
| `idle()` | For how many seconds the player has touched nothing. |
| `fire(name, delay=0, times=1, between=0)` | Lets lapix.fired(name) be true for one tick, after delay seconds, and so many times. |
| `fired(name)` | Only in the tick for which fire() asked. |
| `any_key_pressed()` | Only in the moment when any key goes down. |
| `double_clicked(button='left')` | Only in the moment when a button of the mouse goes down for the second time quickly. |
| `pointer_in(x, y, width, height)` | Whether the mouse is in this part of the picture, which is 240 high. |
| `pointer_at()` | (x, y): where the mouse is, in pixels of a picture 240 high, as for add\_textbox(). |
| `wheel()` | How far the wheel of the mouse was turned in this tick: 1 is one step up, -1 one down. |
| `show_pointer(on=True)` | Shows or hides the pointer of the mouse. |
| `pause_game(key='')` | Everything stands still until this key is pressed, or any. |
| `go_on()` | Ends pause\_game(). |
| `restart_game()` | The whole game from its beginning, as if it was started again. |
| `save_frame(name, values=None)` | Keeps where everything in this level is, under a name, together with values: {"score": 3}. |
| `load_frame(name)` | Brings back what save\_frame() kept. Gives its values, or None if there is none. |
| `record_demo(name)` | Writes down every key and movement of the mouse until stop\_demo(), under a name. |
| `play_demo(name)` | Plays what record\_demo() wrote down, instead of the player's own keys and mouse. False if there is none. |
| `stop_demo()` | Ends recording or playing. |
| `play_sample(name, channel=None, times=1)` | Plays a sound on a channel from 1 to 32, or on one that is free and not locked. times: 0 is again and again. Gives the channel. |
| `change_sound(sound, what, number=0)` | Changes a sound while it plays, by its name or its channel, 0 for all: "volume" 0 to 100, "pan" -100 to 100, "position" in seconds, "frequency" 1 is as recorded, "pause", "resume", "stop". |
| `lock_channel(channel, on=True)` | A locked channel is left out when play\_sample() looks for a free one. |
| `is_playing(sound=None)` | Whether this sound plays, by its name or channel. Without one: any. |
| `sound_is_paused(sound)` | Whether this sound waits, by its name or channel. |
| `sound_position(sound)` | Where a sound is, in seconds, or 0. |
| `launch(name, from_, speed, up=0)` | Creates an object where another one is, and lets it fly the way that one is turned. |
| `all_objects()` | How many objects there are in this level. |
| `array(name)` | An array of the game: .read(), .write(), .size, .clear(), .save() and .load(). |
| `ini(name='settings')` | A file of groups and items, by its name. |
| `counter(name)` | A counter or a table of high scores of the game. |
| `paragraph(name, number)` | Shows a paragraph of a text, from 1. Gives which one it is. |
| `background(red, green, blue)` | Another colour behind everything, each part from 0 to 255. |
| `full_screen(on=True)` | The game fills the screen, or is in a window again. |
| `close_wanted()` | Only in the moment when somebody closes the window. Where rules ask this, it stays open until they end the game. |
| `dropped_files()` | Only in the moment when files are dropped on the window: where they are. |
| `clipboard()` | The text in the clipboard of the computer. In browsers only what the game put there. |
| `to_clipboard(words='')` | Puts a text into the clipboard, or empties it. |
| `system()` | What the game runs on: "Linux", "Windows", "Mac" or "Browser". |
| `frame_rate(most=None)` | How many pictures a second the game draws at most, 0 for as many as the screen shows. The rules always run 60 times a second. |
| `vsync(on=None)` | Whether pictures wait for the screen. Without it they may be torn, but come sooner. |
| `debugger_pause()` | Stands still in "lapix run --debug", until somebody goes on there. Does nothing in a finished game. |
| `profile(on=True)` | Whether the profiler of the event editor counts from now on. |
| `up_to(name, times)` | True only so many times in a frame. name: another one for each place that asks. |
| `frame_saved()` | Only in the moment after save\_frame(). |
| `force_of(thing)` | What thing.blow(), .pull() or .carry() made of it, or None. |
| `sound_is(sound, what)` | The "volume", "pan" or "frequency" of a sound, by its name or channel, 0 for all. |
| `player_key(way, player=1)` | Which key a player has for "forward", "back", "left", "right" or "jump". |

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
| `animate(name, speed=None, times=0)` | Plays an animation by the name it has in the properties of the object. times: 1 stops at its last frame, 0 goes on. |
| `animation` | The name of the animation that animate() started. |
| `frame` | Which frame of its animation it shows. |
| `frame_speed` | How many frames it plays in a second. 0 stops it. |
| `animation_over` | Whether an animation that plays once is at its end. |
| `transparency` | How much one can see through it: 0 it is solid, 1 it can't be seen. |
| `flash(seconds)` | Shows and hides it in turn, each for so many seconds. 0 ends it. |
| `swap(other)` | Changes places with another object. |
| `is_in(x, y, z, width, height, depth)` | Whether it is inside this box: its middle, and how wide, high and deep it is. |
| `is_on_line(start, end)` | Whether a straight line between two places goes through its box. |
| `blow(strength, reach=60, way='up')` | It becomes a fan: bodies that fall are pushed away, less the farther they are. way: "up", "to the right" and so on. |
| `pull(strength, reach=60)` | It becomes a magnet for bodies that fall. Below 0 it pushes them away. |
| `carry(speed, way='to the right')` | It becomes a treadmill: what lies on it, and the player, go along with it. |
| `switch_force(on=True)` | Switches off what blow(), pull() or carry() did, or on again. |
| `on_screen` | Whether its middle is in the picture. Something else can still be in front of it. |
| `particles_hit(name='')` | Whether particles of it just hit something, or a thing of this name. Then stop\_particles(), destroy\_particles() and bounce\_particles() mean those. |
| `particles_leave(x, y, z, width, height, depth)` | Whether particles of it just left this box: its middle, and how wide, high and deep it is. |
| `particles` | How many particles of it there are now. |
| `particle_place` | Where the particle is that the last question was true for, the first one of several. |
| `stop_particles()` | They stay where they hit, until their time is over. |
| `destroy_particles()` | They are gone at once. |
| `bounce_particles(keeps=0.5)` | They fly back from what they hit. keeps: how much of their speed is left. |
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
| Else | `else` |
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
| End of frame | `frame ends` |
| Answer to *menu* is correct | `answer right`, `menu` |
| Answer to *menu* is false | `answer wrong`, `menu` |
| End of application | `game ends` |
| On each *thing* of loop *loop* | `on each`, `thing`, `loop` |
| Group *group* has just been activated | `group begins`, `group` |
| Command line contains *words* | `command line`, `words` |
| End of pause | `pause ends` |
| Frame position has just been loaded | `frame loaded` |
| A demo is playing | `demo plays` |
| Number of the frame *how* *number* | `frame number`, `how`, `number` |
| On event *words* | `on event`, `words` |
| User has left the computer for *seconds* seconds | `idle`, `seconds` |
| Upon pressing any key | `any key` |
| Mouse pointer lays within zone (*x*, *y*), *width* x *height* | `in spot`, `x`, `y`, `width`, `height` |
| User clicks with *button* button within zone (*x*, *y*), *width* x *height* | `clicks in`, `button`, `x`, `y`, `width`, `height` |
| User double-clicks with *button* button | `clicks twice`, `button` |
| Repeat while *button* mouse-key is pressed | `mouse held`, `button` |
| Mouse wheel is moved up | `wheel up` |
| Mouse wheel is moved down | `wheel down` |
| Mouse cursor is displayed | `pointer shown` |
| Score of player *player* *how* *number* | `score`, `player`, `how`, `number` |
| Number of lives of player *player* *how* *number* | `lives`, `player`, `how`, `number` |
| Number of lives of player *player* reaches 0 | `no lives`, `player` |
| Total number of objects *how* *number* | `total`, `how`, `number` |
| No sample is playing | `no sound` |
| Sample *sound* is not playing | `sound over`, `sound` |
| Channel *channel* is not playing | `channel over`, `channel` |
| Sample *sound* is paused | `sound paused`, `sound` |
| Channel *channel* is paused | `channel paused`, `channel` |
| *thing* is stopped | `stopped`, `thing` |
| *thing* is bouncing | `bounces`, `thing` |
| Speed of *thing* *how* *number* | `speed`, `thing`, `how`, `number` |
| Acceleration of *thing* *how* *number* | `gain`, `thing`, `how`, `number` |
| Deceleration of *thing* *how* *number* | `loss`, `thing`, `how`, `number` |
| Movement of *thing* *how* *number* | `movement`, `thing`, `how`, `number` |
| *thing* has reached a node in the path | `node`, `thing` |
| *thing* has reached node *words* | `named node`, `thing`, `words` |
| *thing* has reached the end of its path | `path over`, `thing` |
| *thing* is in zone (*x*, *y*, *z*), *width* x *height* x *depth* | `in zone`, `thing`, `x`, `y`, `z`, `width`, `height`, `depth` |
| *thing* is on the line from (*x*, *y*, *z*) to (*a*, *b*, *c*) | `on line`, `thing`, `x`, `y`, `z`, `a`, `b`, `c` |
| Fixed value of *thing* = *number* | `fixed`, `thing`, `number` |
| Number of *thing* in zone (*x*, *y*, *z*), *width* x *height* x *depth* *how* *number* | `count in zone`, `thing`, `x`, `y`, `z`, `width`, `height`, `depth`, `how`, `number` |
| No *thing* in zone (*x*, *y*, *z*), *width* x *height* x *depth* | `none in zone`, `thing`, `x`, `y`, `z`, `width`, `height`, `depth` |
| All *thing* have been destroyed | `all gone`, `thing` |
| Animation *animation* of *thing* is playing | `animation`, `thing`, `animation` |
| Animation *animation* of *thing* has finished | `animation over`, `thing`, `animation` |
| Animation frame of *thing* *how* *number* | `animation frame`, `thing`, `how`, `number` |
| *thing* is attached | `attached`, `thing` |
| Text of *text* = *words* | `text is`, `text`, `words` |
| Paragraph of *text* *how* *number* | `paragraph`, `text`, `how`, `number` |
| *counter* *how* *number* | `counter`, `counter`, `how`, `number` |
| *number* is a hi-score in *best* | `high score`, `best`, `number` |
| *control* is enabled | `enabled`, `control` |
| *control* has focus | `focused`, `control` |
| *control* is checked | `checked`, `control` |
| Selection of *control* has changed | `combo changed`, `control` |
| List of *control* is dropped | `combo open`, `control` |
| Selection of *control* has changed | `radio changed`, `control` |
| Text of *control* = *words* | `field text`, `control`, `words` |
| Index *axis* of *array* is at end | `array end`, `array`, `axis` |
| Repeat *times* times | `repeat`, `times` |
| Is running as *system* | `runs on`, `system` |
| Close window has been selected | `closes` |
| Files have been dropped | `dropped` |
| Text is available in clipboard | `clipboard` |
| Frame position has just been saved | `frame saved` |
| V-Sync is enabled | `vsync` |
| *thing* is in the picture | `on screen`, `thing` |
| Force of *thing* is active | `force on`, `thing` |
| *control* has been modified | `edited`, `control` |
| Text of *control* is a number | `is number`, `control` |
| *control* is double-clicked | `listed twice`, `control` |
| A particle of *thing* hits something | `particle hits`, `thing` |
| A particle of *thing* hits *what* | `particle hits one`, `thing`, `what` |
| A particle of *thing* leaves zone (*x*, *y*, *z*), *width* x *height* x *depth* | `particle leaves`, `thing`, `x`, `y`, `z`, `width`, `height`, `depth` |
| Number of particles of *thing* *how* *number* | `particle count`, `thing`, `how`, `number` |
| Text of *control* is selected | `text selected`, `control` |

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
| Ignore control of player *player* | `freeze`, `player` |
| Restore control of player *player* | `unfreeze`, `player` |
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
| *thing*: Start loop *group* for each one | `each`, `thing`, `group` |
| Randomize with seed *number* | `random seed`, `number` |
| Execute program *words* | `program`, `words` |
| Stop loop *group* | `stop loop`, `group` |
| Set index of loop *group* to *number* | `loop index`, `group`, `number` |
| Set timer to *seconds* seconds | `set timer`, `seconds` |
| Fire event *words* after *seconds* seconds | `fire`, `words`, `seconds` |
| Fire event *words* *number* times, after *seconds* seconds, every *between* seconds | `fire often`, `words`, `number`, `seconds`, `between` |
| Hide mouse pointer | `hide pointer` |
| Show mouse pointer | `show pointer` |
| Restart the application | `restart game` |
| Pause and resume when *key* is pressed | `pause`, `key` |
| Pause and resume when any key is pressed | `pause any` |
| Save frame position *words* | `save frame`, `words` |
| Load frame position *words* | `load frame`, `words` |
| Record demo *words* | `record demo`, `words` |
| Play demo *words* | `play demo`, `words` |
| Stop demo | `stop demo` |
| Set background colour to *colour* | `background`, `colour` |
| Full screen mode | `full screen` |
| Windowed mode | `window` |
| Set fog to *number* times | `fog`, `number` |
| See as far as *number* | `see far`, `number` |
| Set angle of view to *number* | `view`, `number` |
| Set gravity to (*x*, *y*, *z*) | `gravity`, `x`, `y`, `z` |
| Save a picture as *words* | `screenshot`, `words` |
| Jump to frame number *number* | `frame number`, `number` |
| Jump to the frame with password *words* | `password`, `words` |
| Set score of player *player* to *number* | `set score`, `player`, `number` |
| Add *number* to score of player *player* | `add score`, `player`, `number` |
| Subtract *number* from score of player *player* | `subtract score`, `player`, `number` |
| Set number of lives of player *player* to *number* | `set lives`, `player`, `number` |
| Add *number* to number of lives of player *player* | `add lives`, `player`, `number` |
| Subtract *number* from number of lives of player *player* | `subtract lives`, `player`, `number` |
| Set name of player *player* to *words* | `player name`, `player`, `words` |
| Set key of player *player* for *way* to *key* | `player key`, `player`, `way`, `key` |
| Look in the direction of (*x*, *y*, *z*) | `player looks`, `x`, `y`, `z` |
| Play sample *sound* on channel *channel* | `sound on`, `sound`, `channel` |
| Play sample *sound* on channel *channel*, *number* times | `loop on`, `sound`, `channel`, `number` |
| Pause sample *sound* | `sound pause`, `sound` |
| Pause channel *channel* | `channel pause`, `channel` |
| Pause all sounds | `all pause` |
| Resume sample *sound* | `sound resume`, `sound` |
| Resume channel *channel* | `channel resume`, `channel` |
| Resume all sounds | `all resume` |
| Stop channel *channel* | `channel stop`, `channel` |
| Stop any sample | `all stop` |
| Set volume of all samples to *number* | `main volume`, `number` |
| Set pan of all samples to *number* | `main pan`, `number` |
| Set volume of *sound* to *number* | `sound volume`, `sound`, `number` |
| Set pan of *sound* to *number* | `sound pan`, `sound`, `number` |
| Set position of *sound* to *number* seconds | `sound position`, `sound`, `number` |
| Set frequency of *sound* to *number* times | `sound frequency`, `sound`, `number` |
| Set volume of channel *channel* to *number* | `channel volume`, `channel`, `number` |
| Set pan of channel *channel* to *number* | `channel pan`, `channel`, `number` |
| Set position of channel *channel* to *number* seconds | `channel position`, `channel`, `number` |
| Set frequency of channel *channel* to *number* times | `channel frequency`, `channel`, `number` |
| Lock channel *channel* | `lock channel`, `channel` |
| Unlock channel *channel* | `unlock channel`, `channel` |
| Create object named *words* at (*x*, *y*, *z*) | `create named`, `words`, `x`, `y`, `z` |
| *thing*: Stop movement | `movement stop`, `thing` |
| *thing*: Start movement | `movement start`, `thing` |
| *thing*: Bounce | `bounce`, `thing` |
| *thing*: Reverse | `reverse`, `thing` |
| *thing*: Set speed to *number* | `speed`, `thing`, `number` |
| *thing*: Set maximum speed to *number* | `top speed`, `thing`, `number` |
| *thing*: Set acceleration to *number* | `gain`, `thing`, `number` |
| *thing*: Set deceleration to *number* | `loss`, `thing`, `number` |
| *thing*: Set rotating speed to *number* | `turning`, `thing`, `number` |
| *thing*: Set gravity to *number* | `movement gravity`, `thing`, `number` |
| *thing*: Go to node *words* | `to node`, `thing`, `words` |
| *thing*: Branch node *words* | `branch node`, `thing`, `words` |
| *thing*: Next movement | `next movement`, `thing` |
| *thing*: Previous movement | `previous movement`, `thing` |
| *thing*: Select movement *number* | `select movement`, `thing`, `number` |
| *thing*: Set velocity to (*x*, *y*, *z*) | `body speed`, `thing`, `x`, `y`, `z` |
| *thing*: Set angular velocity to (*x*, *y*, *z*) | `body spin`, `thing`, `x`, `y`, `z` |
| *thing*: Join to *to* with *joint* | `join`, `thing`, `to`, `joint` |
| *thing*: Attach to *to* at (*x*, *y*, *z*) | `attach`, `thing`, `to`, `x`, `y`, `z` |
| *thing*: Swap position with *to* | `swap`, `thing`, `to` |
| *thing*: Set direction to *number* | `direction`, `thing`, `number` |
| *thing*: Launch *what* with speed *speed* | `launch`, `thing`, `what`, `speed` |
| *thing*: Change animation to *animation* | `animate`, `thing`, `animation` |
| *thing*: Play animation *animation* once | `animate once`, `thing`, `animation` |
| *thing*: Set animation speed to *number* | `animation speed`, `thing`, `number` |
| *thing*: Set animation frame to *number* | `animation frame`, `thing`, `number` |
| *thing*: Stop animation | `animation stop`, `thing` |
| *thing*: Start animation | `animation start`, `thing` |
| *thing*: Flash every *seconds* seconds | `flash`, `thing`, `seconds` |
| *thing*: Set scale to *number* | `scale`, `thing`, `number` |
| *thing*: Set *axis* scale to *number* | `scale axis`, `thing`, `axis`, `number` |
| Set *value* of material *material* to *number* | `shader`, `material`, `value`, `number` |
| *thing*: Set transparency to *number* % | `transparency`, `thing`, `number` |
| *thing*: Emit *number* particles per second | `emit`, `thing`, `number` |
| *thing*: Set text to *words* | `words of`, `thing`, `words` |
| *thing*: Spread *number* in *value* | `spread`, `thing`, `number`, `value` |
| *text*: Display paragraph *number* | `paragraph`, `text`, `number` |
| *text*: Next paragraph | `next paragraph`, `text` |
| *text*: Previous paragraph | `previous paragraph`, `text` |
| *counter*: Set counter to *number* | `set counter`, `counter`, `number` |
| *counter*: Add *number* to counter | `add counter`, `counter`, `number` |
| *counter*: Subtract *number* from counter | `subtract counter`, `counter`, `number` |
| *counter*: Set minimum value to *number* | `counter low`, `counter`, `number` |
| *counter*: Set maximum value to *number* | `counter high`, `counter`, `number` |
| *counter*: Set colour to *colour* | `counter colour`, `counter`, `colour` |
| *counter*: Set colour 2 to *colour* | `counter second`, `counter`, `colour` |
| *best*: Insert score *number* of *words* | `insert score`, `best`, `number`, `words` |
| *best*: Ask for the name in *field* if *number* is a hi-score | `ask name`, `best`, `field`, `number` |
| *best*: Reset | `reset scores`, `best` |
| *best*: Change score *place* to *number* | `change score`, `best`, `place`, `number` |
| *best*: Change name *place* to *words* | `change name`, `best`, `place`, `words` |
| *control*: Load picture *picture* | `picture`, `control`, `picture` |
| *control*: Set position at (*x*, *y*) | `place control`, `control`, `x`, `y` |
| *text*: Set position at (*x*, *y*) | `place text`, `text`, `x`, `y` |
| *control*: Enable | `enable`, `control` |
| *control*: Disable | `disable`, `control` |
| *control*: Set focus | `focus`, `control` |
| *control*: Lose focus | `lose focus`, `control` |
| *control*: Check | `check`, `control` |
| *control*: Uncheck | `uncheck`, `control` |
| *control*: Set limit to *number* letters | `field limit`, `control`, `number` |
| *control*: Insert line *words* before *place* | `insert row`, `control`, `words`, `place` |
| *control*: Change line *place* to *words* | `change row`, `control`, `place`, `words` |
| *control*: Delete line *place* | `delete row`, `control`, `place` |
| *control*: Set current line to *place* | `choose row`, `control`, `place` |
| *control*: Scroll to line *place* | `scroll row`, `control`, `place` |
| *control*: Set current line to *place* | `combo choose`, `control`, `place` |
| *control*: Select radio button *place* | `radio choose`, `control`, `place` |
| *array*: Write *number* to (*x*, *y*, *z*) | `array write`, `array`, `number`, `x`, `y`, `z` |
| *array*: Write string *words* to (*x*, *y*, *z*) | `array write string`, `array`, `words`, `x`, `y`, `z` |
| *array*: Write *number* to current position | `array write here`, `array`, `number` |
| *array*: Set index *axis* to *number* | `array index`, `array`, `axis`, `number` |
| *array*: Add 1 to index *axis* | `array on`, `array`, `axis` |
| *array*: Clear | `array clear`, `array` |
| *array*: Save to file *words* | `array save`, `array`, `words` |
| *array*: Load from file *words* | `array load`, `array`, `words` |
| Set *item* in group *place* of file *words* to *number* | `ini set`, `words`, `place`, `item`, `number` |
| Set *item* in group *place* of file *words* to string *text* | `ini string`, `words`, `place`, `item`, `text` |
| Delete *item* in group *place* of file *words* | `ini delete`, `words`, `place`, `item` |
| Delete group *place* of file *words* | `ini delete group`, `words`, `place` |
| Send *words* to clipboard | `to clipboard`, `words` |
| Clear clipboard | `clear clipboard` |
| Output *words* | `output`, `words` |
| Pause in the debugger | `debugger pause` |
| Start profiling | `profile` |
| Stop profiling | `profile off` |
| Set frame rate to *number* | `frame rate`, `number` |
| V-Sync on | `vsync on` |
| V-Sync off | `vsync off` |
| *thing*: Blow *way* with strength *strength*, as far as *reach* | `blow`, `thing`, `strength`, `reach`, `way` |
| *thing*: Pull with strength *strength*, from *reach* around | `pull`, `thing`, `strength`, `reach` |
| *thing*: Carry *way* with speed *speed* | `carry`, `thing`, `way`, `speed` |
| *thing*: Set its force on | `force on`, `thing` |
| *thing*: Set its force off | `force off`, `thing` |
| *text*: Set color *colour* | `text colour`, `text`, `colour` |
| *text*: Flash every *seconds* seconds | `flash text`, `text`, `seconds` |
| *control*: Copy | `copy field`, `control` |
| *control*: Paste | `paste field`, `control` |
| *control*: Clear | `clear field`, `control` |
| *control*: Read only | `read only`, `control` |
| *control*: Not read only | `not read only`, `control` |
| *control*: Save as *words* | `save field`, `control`, `words` |
| *control*: Load *words* | `load field`, `control`, `words` |
| *control*: Save as *words* | `save list`, `control`, `words` |
| *control*: Load *words* | `load list`, `control`, `words` |
| *text*: Set font *font* | `text font`, `text`, `font` |
| *text*: Set font size *number* | `text size`, `text`, `number` |
| *text*: Set bold *on* | `text bold`, `text`, `on` |
| *text*: Set italic *on* | `text italic`, `text`, `on` |
| *control*: Set font *font* | `control font`, `control`, `font` |
| *control*: Set font size *number* | `control size`, `control`, `number` |
| *control*: Set bold *on* | `control bold`, `control`, `on` |
| *control*: Set italic *on* | `control italic`, `control`, `on` |
| *control*: Change tooltip to *words* | `tooltip`, `control`, `words` |
| *control*: Select *count* letters from number *first* | `select text`, `control`, `first`, `count` |
| *control*: Select all | `select all`, `control` |
| *control*: Replace the selected text by *words* | `replace selected`, `control`, `words` |
| *control*: Cut | `cut field`, `control` |
| *thing*: Stop these particles | `stop particles`, `thing` |
| *thing*: Bounce these particles, *percent* % of their speed is left | `bounce particles`, `thing`, `percent` |
| *thing*: Destroy these particles | `destroy particles`, `thing` |

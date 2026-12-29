import lapix

FPS = 15
FRAMES = {"man": {"idle": (0, 60), "walk": (61, 77), "talk": (78, 126)}, "woman": {"idle": (0, 60), "walk": (61, 76), "talk": (77, 125)}}
WALKING = 10                                        # Units a second, as fast as their feet move
held = False


class Person:
    def __init__(self, name):
        self.name, self.thing, self.doing, self.face, self.ticks = name.lower(), lapix.objects[name], None, "", len(name) * 37

    def do(self, what):
        if what != self.doing:
            self.doing = what
            self.thing.play_frames(*FRAMES[self.name][what], FPS)

    def look(self):
        self.ticks += 1
        speaking = self.doing == "talk" and self.ticks // 7 % 2
        face = "_talk" if speaking else "_blink" if self.ticks % 190 < 8 else ""
        if face != self.face:
            self.face = face
            self.thing.paint(self.name + face)


@lapix.at_start
def begin():
    global man, woman, to
    man, woman, to = Person("Man"), Person("Woman"), -40
    woman.do("idle")


@lapix.every_frame
def update():
    global to, held
    man.look()
    woman.look()
    if not man.thing.gliding:
        to = -40 if to == -10 else -10
        man.do("walk")
        man.thing.face(to, 40)
        man.thing.glide_to(to, 0, 40, WALKING)

    talk, x, _, z = lapix.text("Talk"), *lapix.player.position
    near = (woman.thing.x - x) ** 2 + (woman.thing.z - z) ** 2 < 22 ** 2
    pressed, held = lapix.key_down("e") and not held, lapix.key_down("e")
    if woman.doing == "talk":
        if pressed and not talk.next() or not near:
            talk.hide()
            woman.do("idle")
    elif near and pressed:
        woman.do("talk")
        woman.thing.face(x, z)
        talk.say("Hello!", "Nice weather for a walk.")
    if near and woman.doing == "idle":
        lapix.text("Hint").write("{gold}E{} Talk")
    else:
        lapix.text("Hint").hide()

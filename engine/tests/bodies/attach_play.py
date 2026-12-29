"""lapix play game.py attach_play.py: things in hands, rays and the mouse"""
import math
import os
NAME = os.environ.get("LOOK", "plain")
O = "lapix.objects['%s']"


def near(a, b, far=0.05): return math.dist(a, b) <= far


wait(0.3)
ask(O % "Torch" + ".attach_to(lapix.objects['Arm'], 'Hand', at=(0, 12, 0))")
ask(O % "Flame" + ".attach_to(lapix.objects['Torch'], at=(0, 5.5, 0))")
ask(O % "Tool" + ".attach_to(lapix.objects['Camera'], at=(6, -5, 16))")
wait(0.1); picture(NAME + "_arm_down")
expect(near(ask("%s.position" % O % "Torch"), (-40, 22, 40)), "it is in the hand: %s" % (ask("%s.position" % O % "Torch"),))
expect(near(ask("%s.position" % O % "Flame"), (-40, 27.5, 40)), "and carries another one: %s" % (ask("%s.position" % O % "Flame"),))
ask(O % "Arm" + ".play_frames(30, 30.001, 0)"); wait(0.1); picture(NAME + "_arm_up")
place, turned = ask("%s.position" % O % "Torch"), ask("%s.rotation" % O % "Torch")
expect(near((place[0], place[1]), (-40, 10), 0.2) and abs(abs(place[2] - 40) - 12) < 0.2, "the bone turned, and it went along: %s" % (place,))
expect(abs(abs(turned[0]) - 90) < 1, "turned like the bone: %s" % (turned,))
ask("setattr(lapix.objects['Arm'][0], 'position', (-60, 0, 40))"); wait(0.1)
expect(abs(ask("%s.x" % O % "Flame") + 60) < 0.2, "the whole chain follows")
expect(ask("%s.attached_to.name" % O % "Flame") == "Torch", "it knows to whom")
ask(O % "Torch" + ".detach()"); ask("setattr(lapix.objects['Arm'][0], 'position', (-40, 0, 40))"); wait(0.1)
expect(abs(ask("%s.x" % O % "Torch") + 60) < 0.2 and ask("%s.attached_to" % O % "Torch") is None, "let go, it stays")
for wrong, what in ((".attach_to(lapix.objects['Arm'], 'Tail')", "has no bone \"Tail\", only: Arm, Shoulder, Hand"), (".attach_to(lapix.objects['Floor'], 'Hand')", "only animated models have bones"), (".attach_to(lapix.objects['Flame'])", "hang on each other")):
    said = ask("wrong(lambda: %s%s)" % (O % "Torch", wrong))
    expect(what in said, said)

# Rays
expect(ask("lapix.ray((40, 30, -50), (0, 0, 1), 60)") is None, "nothing there")
expect(ask("lapix.ray((40, 5, -50), (0, 0, 5)).thing.name") == "Target", "a ray meets a box")
far = ask("lapix.ray((40, 5, -50), (0, 0, 1)).far"); expect(103 < far < 106, "its turned side: %s" % far)
hit = ask("(lambda h: (h.thing, h.name, h.place, h.facing))(lapix.ray((40, 5, -50), (0, 0, 1), ignore=lapix.objects['Target']))")
expect(hit[0] is None and hit[1] == "Floor" and near(hit[2], (40, 5, 150)) and near(hit[3], (0, 0, -1)), "through it, the wall: %s" % (hit,))
expect(near(ask("lapix.ray((0, 50, 0), (0, -1, 0)).place"), (0, 0, 0)), "down to the floor")
expect(ask("lapix.ray((-40, 15, 0), (0, 0, 1)).name") == "Floor" and ask("lapix.ray((-40, 5, 0), (0, 0, 1)).thing.name") == "Arm", "an animated model as it stands now")

# The mouse: the target is at (40, 5, 60), seen from (0, 40, -70) towards (0, 10, 40)
def on_picture(place, eye=(0, 40, -70), at=(0, 10, 40), size=(320, 240) if NAME == "ps1" else (960, 720)):
    sub = lambda a, b: [p - q for p, q in zip(a, b)]; dot = lambda a, b: sum(p * q for p, q in zip(a, b))
    ahead = sub(at, eye); long = math.hypot(*ahead); ahead = [v / long for v in ahead]
    side = [ahead[2], 0, -ahead[0]]; long = math.hypot(*side); side = [v / long for v in side]
    up = [ahead[1] * side[2] - ahead[2] * side[1], ahead[2] * side[0] - ahead[0] * side[2], ahead[0] * side[1] - ahead[1] * side[0]]
    way = sub(place, eye); deep = dot(way, ahead) * math.tan(math.radians(36)) / (size[1] / 2)
    return size[0] / 2 + dot(way, side) / deep, size[1] / 2 - dot(way, up) / deep


for place, name in (((40, 5, 60), "Target"), ((-60, 27.5, 28), None), ((-40, 5, 40), "Arm")):
    if name:
        mouse(*on_picture(place)); wait(0.05)
        expect(ask("(lambda h: h.thing and h.thing.name)(lapix.under_mouse())") == name, "the mouse is on " + name)

"""lapix play game.py effects_play.py"""
import os
NAME = os.environ.get("LOOK", "plain")

def about(a, b, far=0.05): return abs(float(a) - b) <= far
O = "lapix.objects['%s']."; SO = "lapix.sounds."
wait(1.5); picture(NAME + "_1")
expect(ask(O % "Lamp" + "colour == (255, 150, 60)"), "a lamp tells its colour")
for order in ["setattr(lapix.objects['Lamp'][0], 'x', 20)", "setattr(lapix.objects['Lamp'][0], 'colour', (80, 255, 80))", "setattr(lapix.objects['Torch'][0], 'yaw', 0)", "setattr(lapix.objects['Torch'][0], 'pitch', 60)",
              "setattr(lapix.objects['Sign'][0], 'text', 'It was changed')", O % "Sparks" + "burst(150)", O % "Fire" + "emit(0)"]:
    ask(order)
expect(ask(O % "Sign" + "text") == "It was changed", "text changes")
wait(0.3); picture(NAME + "_2")
ask(SO.rstrip(".") + "['beep'].play(channel=3, at=lapix.objects['Ball'], reach=100)")
wait(1); expect(about(ask(SO + "position(3)"), 1.0), "a sound has its position")
ask(SO + "pause(3)"); wait(0.5); expect(about(ask(SO + "position(3)"), 1.0), "it can be paused")
ask(SO + "resume(3)"); ask(SO + "set_speed(3, 2)"); wait(0.25); expect(about(ask(SO + "position(3)"), 1.5), "and played faster")
ask(SO + "go_to(3, 0)"); expect(ask(SO + "is_playing(3)"), "it plays")
wait(1.2); expect(not ask(SO + "is_playing(3)"), "and ends")
ask(SO.rstrip(".") + "['beep'].play(channel=4, times=0)"); wait(5); expect(ask(SO + "is_playing(4)"), "and again and again")
ask(SO + "stop()"); expect(ask(SO + "position(4)") is None, "until all is stopped")

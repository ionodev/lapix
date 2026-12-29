"""lapix play game.py bodies_play.py: bodies that fall, roll, are carried, pushed, held and thrown"""
import os
NAME = os.environ.get("LOOK", "plain")
O = "lapix.objects['%s'][%d]."
crate = lambda n: O % ("Crate", n)
picture(NAME + "_falling"); wait(4); picture(NAME + "_lying")
places = [ask(crate(n) + "position") for n in range(6)]
expect(all(-0.5 < y - 4 < 30 for _, y, _ in places) and sum(abs(y - 4) < 0.3 for _, y, _ in places) >= 2, "the crates lie on the floor and on each other: %s" % [round(y, 1) for _, y, _ in places])
expect(max(sum(v * v for v in ask(crate(n) + "velocity")) for n in range(6)) < 0.5, "and are still")
expect("Ball" in ask("inside"), "the ball was seen in the zone: %s" % ask("inside"))
expect(ask("[t.name for t in %stouching]" % crate(0)).count("Floor") <= 1, "it knows what it touches")

# A push, and gravity
before = ask(O % ("Ball", 0) + "position"); ask(O % ("Ball", 0) + "push(80, 0, 0)")
expect(abs(ask(O % ("Ball", 0) + "velocity")[0] - 40) < 1, "a ball of 2 that is pushed by 80 is 40 fast"); wait(1)
expect(ask(O % ("Ball", 0) + "x") > before[0] + 15, "it rolls away")
expect(ask("wrong(lambda: setattr(lapix.objects['Lift'][0], 'velocity', (1, 0, 0)))").startswith("Lift can't do that: only bodies that fall"), "a lift can't be thrown")
expect("it is no body" in ask("wrong(lambda: lapix.objects['Target'].touching)"), "and what is no body says so")

# The lift carries
ask("setattr(lapix.objects['Crate'][0], 'position', (-90, 6.1, 60))"); ask("setattr(lapix.objects['Crate'][0], 'velocity', (0, 0, 0))"); wait(0.5)
ask("lapix.objects['Lift'].glide_to(-90, 31, 60, 15)"); wait(2.6)
expect(abs(ask(crate(0) + "y") - 36) < 0.6, "the lift carries a crate: %s" % ask(crate(0) + "y")); picture(NAME + "_lifted")

# Down the slope
ask("setattr(lapix.objects['Crate'][1], 'position', (90, 26, 70))"); wait(2.5)
expect(ask(crate(1) + "y") < 6 and ask(crate(1) + "z") < 50, "a crate slides down the slope: %s" % (ask(crate(1) + "position"),))

# Held by the camera, and thrown
ask(crate(2) + "attach_to(lapix.objects['Camera'], at=(0, -4, 25))"); wait(0.5); picture(NAME + "_held")
at = ask(crate(2) + "position"); expect(at[1] > 15, "it hangs before the camera: %s" % (at,))
ask(crate(2) + "detach()"); ask("setattr(lapix.objects['Crate'][2], 'velocity', (0, 20, 90))"); wait(0.3)
expect(ask(crate(2) + "z") > at[2] + 15, "and flies"); wait(2)
expect(ask(crate(2) + "z") < 147 and ask(crate(2) + "y") > 3, "until the wall stops it: %s" % (ask(crate(2) + "position"),))

# New ones, and no gravity
ask("lapix.objects['Ball'].create(0, 40, 0)"); wait(0.5); expect(ask(O % ("Ball", 1) + "y") < 40, "a new ball falls too")
ask("lapix.gravity(0, 0, 0)"); ask("setattr(lapix.objects['Ball'][1], 'position', (0, 40, 0))"); ask("setattr(lapix.objects['Ball'][1], 'velocity', (0, 0, 0))"); wait(1)
expect(abs(ask(O % ("Ball", 1) + "y") - 40) < 0.1, "without gravity it floats")
expect(abs(ask("lapix.ray((0, 80, 0), (0, -1, 0)).far") - 36) < 0.2, "and a ray finds it there")

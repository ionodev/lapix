"""lapix play game.py joints_play.py: a door on its hinge, a chain, a bridge that carries, a spring, and touches"""
wait(3); picture("start")
door, weight, crate, bob = (get(name + ".place") for name in ("Door", "Weight", "Crate", "Bob"))
expect(abs(door[1] - 10.5) < 0.6 and abs(door[0] + 50) < 0.6, "the door hangs on its hinge: %s" % (door,))
expect(16 < weight[1] < 19, "the chain holds the weight: %s" % (weight,))
expect(8 < crate[1] < 16 and "landed" in ask("log"), "the bridge carries the crate, and that was noticed: %s" % (crate,))
expect(28 < bob[1] < 36, "the spring holds the ball: %s" % (bob,))
expect(ask("log").count("landed") < 12, "one touch is told once: %s" % ask("log"))

ask("lapix.objects['Door'][0].push(0, 0, 600)"); wait(1)
expect(abs(get("Door.yaw")) > 15 and abs(get("Door.x") + 56) < 6.7, "the door turned around its edge: %s, %s" % (get("Door.yaw"), get("Door.place")))
picture("door")

ask("exec('rope = lapix.join(\"Weight\" and lapix.objects[\"Weight\"], kind=\"rope\", to=(-20, 40, 40), length=5)', globals())"); wait(1)
expect(get("Weight.y") > 24, "a short rope pulls it up: %s" % get("Weight.y"))
expect(ask("rope.exists"), "the joint is there"); ask("rope.release()"); expect(not ask("rope.exists"), "and gone"); wait(4)
expect(16 < get("Weight.y") < 24, "it swings on its chain again")

ask("lapix.objects['Link'][2].destroy()"); wait(2); picture("broken")
expect(get("Weight.y") < 5, "without a link the weight falls: %s" % get("Weight.y"))
expect(ask("log").count("down") >= 1 and ask("log")[-1] == "down", "and that was noticed: %s" % ask("log"))
ask("setattr(lapix.objects['Weight'][0], 'velocity', (0, 60, 0))"); wait(0.3); expect(ask("log")[-1] == "up", "also when it leaves the floor")

"""lapix play examples/stars/game.py tests/stars_play.py"""
wait(0.5); picture("start")
wait(6); expect(count("Star") >= 4, "stars fall: %s" % count("Star")); picture("falling")
ask("setattr(lapix.player, 'position', (*lapix.objects['Star'][0].position[:1], 14, lapix.objects['Star'][0].position[2]))"); wait(0.3)
expect(ask("stars") >= 1, "caught"); expect("%d{} stars" % ask("stars") in ask("lapix.text('Score').said"), "shown: %s" % ask("lapix.text('Score').said"))
wait(20); expect(count("Star") < 14, "they fade: %s" % count("Star")); expect(28 < ask("left") < 36, "the time runs: %s" % ask("left"))
until("ask('left') <= 0", 60); wait(0.2); expect("You caught" in ask("lapix.text('Middle').said") and ask("lapix.player.frozen"), "the end"); picture("end")
best = ask("best"); press("r"); wait(0.5); expect(ask("left") == 60 and ask("stars") == 0 and not ask("lapix.player.frozen"), "again")
restart(); wait(0.5); expect(ask("best") == best and ask("stars") == 0, "the best is kept")

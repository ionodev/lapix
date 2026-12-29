"""bin/lapix play game.py pads_play.py: walking, looking, jumping and menus with a gamepad that nobody has"""
def me(): return ask("lapix.player.position")
def heading(): return ask("lapix.player.heading")
def place(x=0, z=-80): ask("setattr(lapix.player, 'position', (%r, 14, %r))" % (x, z)); ask("setattr(lapix.player, 'heading', (0, 0))"); wait(0.1)

expect(ask("(lapix.pad.is_there, len(lapix.pads), lapix.pad.left, lapix.pad_down('a'), lapix.pad.name)") == (False, 0, (0.0, 0.0), False, ""), "no pad")
hold("w", 1); key = me()[2]
place(); stick("left", 0, 1, 1); full = me()[2]
expect(abs(full - key) < 0.01, "the stick walks as fast as the key: %s %s" % (full, key))
place(); stick("left", 0, 0.575, 1); half = me()[2]
expect(abs((half + 80) / (full + 80) - 0.5) < 0.02, "halfway is half as fast: %s" % half)
place(); stick("left", 1, 1, 1); x, _, z = me()
expect(abs(((x ** 2 + (z + 80) ** 2) ** 0.5) / (full + 80) - 1) < 0.02 and abs(x - z - 80) < 0.1, "a corner isn't faster")
place(); stick("left", 0.15, 0.1, 1); expect(me()[0] == 0 and me()[2] == -80, "near the middle is the middle")
place(); hold("w"); stick("left", 0, 1, 1); release(); expect(abs(me()[2] - full) < 1, "both together aren't faster")
place(); stick("left", 0, 1); press("pad left stick"); wait(0.88); release(); wait(0.1); fast = me()[2]
expect(fast > full + 30, "one press of the stick runs: %s" % fast)
stick("left", 0, 1, 1); expect(abs(me()[2] - fast - (full + 80)) < 2, "until it is let go")

place(); stick("right", 1, 0, 1); expect(abs(heading()[0] - 160) < 4 and heading()[1] == 0, "the right stick turns: %s" % (heading(),))
stick("right", 0, 1, 5); expect(heading()[1] == 85, "and looks up, but not over the back"); stick("right", 0, -1, 0.5); expect(heading()[1] < 40, "and down")
place(); press("pad a"); wait(0.1); expect(me()[1] > 16, "a jumps"); wait(2); expect(abs(me()[1] - 14) < 0.1, "and lands")
ask("setattr(lapix.player, 'flying', True)"); hold("pad a", 1); up = me()[1]; hold("pad b", 0.5); expect(up > 40 and me()[1] < up - 15, "up and down while flying"); ask("setattr(lapix.player, 'flying', False)"); wait(2)

menu = "lapix.menu('Menu')."
press("pad start"); expect(ask(menu + "is_open"), "start opens the menu"); place()
stick("left", 0, 1, 0.2); expect(ask(menu + "chosen") == 2, "the stick chooses, and goes around"); expect(me()[2] == -80, "nobody walks meanwhile")
press("pad down"); press("pad down"); expect(ask(menu + "chosen") == 1, "so does the cross")
press("pad right"); stick("left", 1, 0, 0.1); expect(ask("chosen['music']") == 7, "and changes a value")
press("pad down"); press("pad a"); expect(ask("done") == ["lantern"] and ask(menu + "is_open"), "a confirms")
press("pad b"); expect(not ask(menu + "is_open"), "b closes it"); press("pad b"); expect(not ask(menu + "is_open"), "but doesn't open it")
press("pad start"); press("pad start"); expect(not ask(menu + "is_open"), "start closes it, too")
press("pad start"); hold("pad a", 0.5); expect(not ask(menu + "is_open") and abs(me()[1] - 14) < 0.1, "what chose something in the menu isn't a jump"); press("pad a"); expect(me()[1] > 14.5, "the next one is"); wait(2)

press("pad x"); press("pad 2 y"); expect(ask("seen") == {"x", 2}, "the rules know the pads apart")
expect(ask("[(p.number, p.name) for p in lapix.pads]") == [(1, "playtest"), (2, "playtest")], "two pads")
stick("left trigger", 1); stick("right", -1, 0.2, pad=2)
expect(ask("lapix.pad.left_trigger") == 1 and ask("lapix.pad_down('left trigger')") and ask("lapix.pads[0].right") == (0, 0) and ask("lapix.pads[1].right[0]") < -0.9, "triggers and sticks of each")
wait(0.1); unplug(); expect(ask("lapix.pads[0].number") == 2 and not ask("lapix.pad_down('left trigger')"), "one is pulled out"); unplug(2); expect(not ask("lapix.pad.is_there"), "both are")
turned = heading(); wait(0.2); expect(heading() == turned, "and the view stands still")
expect("has no button" in ask("wrong(lambda: lapix.pad_down('q'))"), "a button that no pad has")

press("escape"); wait(0.2)
if not ask(menu + "is_open"): press("escape"); wait(0.2)
def at(row, part=0.1):
    """Where a row of the menu is, in the game's pixels."""
    return ask("(lambda m, size: (size[0] / 2 + (m.x_on_view * 240 - m.size[0] / 2 + m.size[0] * %r) * size[1] / 240, (120 - m.y_on_view * 240 - m.size[1] / 2 + m.inside[1] + m.LINE * %r) * size[1] / 240))(lapix.menu('Menu'), lapix.frame_size())" % (part, row + 1.5))
mouse(5, 5); wait(0.1); mouse(*at(1)); wait(0.1); expect(ask(menu + "chosen") == 1, "the mouse chooses a row")
before = ask("chosen['music']"); mouse(*at(0, 0.62)); wait(0.1); expect(ask(menu + "chosen") == 0, "and another one")
rows = ask("len(%srows)" % menu); print("rows", rows, "music", before)


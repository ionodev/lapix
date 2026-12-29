"""debug_test.py GAME.py: plays a game in a window on a hidden screen, without sound, and pauses, steps, changes and watches it with the debugger."""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "..")]
SCREEN = ":78"


def main(path):
    screen = subprocess.Popen(["Xvfb", SCREEN, "-screen", "0", "1280x800x24"], stderr=subprocess.DEVNULL)
    with tempfile.TemporaryDirectory() as own:
        with open(os.path.join(own, "quiet"), "w") as file:
            file.write("pcm.!default { type null }\nctl.!default { type null }\n")
        os.environ.update(DISPLAY=SCREEN, ALSA_CONFIG_PATH=os.path.join(own, "quiet"), XDG_CONFIG_HOME=own)
        os.environ.pop("WAYLAND_DISPLAY", None)
        try:
            time.sleep(1)
            check(path)
        finally:
            screen.terminate()


def check(path):
    from lapix import debug
    from lapix.__main__ import game_in
    program, game = debug.start(game_in(path))
    try:
        end = time.monotonic() + 20
        while (state := game.state())["tick"] < 120 and time.monotonic() < end:       # A busy computer takes longer
            time.sleep(0.2)
        print("%d things, %d FPS, tick %d" % (state["count"], state["fps"], state["tick"]))
        assert state["fps"] > 5 and state["tick"] >= 120, "it runs"
        for one in state["objects"][:4]:
            print("  " + debug.line_of(one, state))
        game.pause()
        before = game.state()
        time.sleep(0.3)
        assert game.state()["tick"] == before["tick"] and before["paused"], "it stands still"
        game.step(5)
        time.sleep(0.5)
        after = game.state()
        assert after["tick"] == before["tick"] + 5 and after["paused"], "it does five ticks"
        name = state["objects"][-1]["name"]
        game.set(name + ".y", 123.5)
        game.set(name + ".turned[1]", 45)
        assert game.get(name + ".y") == 123.5 and game.get(name + ".turned[1]") == 45, "things can be moved"
        assert game.python("6 * 7") == "42", "Python answers"
        try:
            game.python("nobody")
            raise SystemExit("FAILED: a mistake has to be told")
        except debug.DebugError as problem:
            print("  a mistake says: %s" % problem)
        game.watch_events()
        game.go()
        time.sleep(0.5)
        game.state()
        time.sleep(0.3)
        fired = game.state()["fired"]
        print("\n".join(debug.event_line(one) for one in fired[:5]) or "  no functions ran")
        assert game.state()["tick"] > after["tick"], "it goes on"
        game.close()
        time.sleep(0.3)
        assert program.poll() is None, "it plays on without the debugger"
        print("Everything went well")
    finally:
        program.terminate()
        program.wait()


main(sys.argv[1])

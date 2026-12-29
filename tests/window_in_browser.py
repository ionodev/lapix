"""The whole window in a hidden Firefox: a new game, playing it, changing it meanwhile, a mistake, a picture, an export.
python3 window_in_browser.py [FOLDER_FOR_PICTURES]. The games play on a hidden screen, which needs Xvfb."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]
place = tempfile.mkdtemp(prefix="lapix-window")
os.environ["XDG_CONFIG_HOME"] = os.path.join(place, "config")                # Not the list of the games of whoever tests
from firefox import Browser  # noqa: E402
from lapix import editor, pythons  # noqa: E402


def main(pictures):
    os.makedirs(pictures, exist_ok=True)
    screen = subprocess.Popen(["Xvfb", ":98", "-screen", "0", "1280x800x24"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    browser = Browser()                                                     # Before DISPLAY changes
    os.environ.update(DISPLAY=":98", XDG_SESSION_TYPE="x11")
    os.environ.pop("WAYLAND_DISPLAY", None)
    server, address = editor.serve()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    run, until = browser.run, browser.until

    def shot(name): browser.picture(os.path.join(pictures, name + ".png"))

    def dialog(name, *values):
        until("document.querySelector('dialog[open] input, dialog[open] .choose')")
        for n, value in enumerate(values):
            run("document.querySelectorAll('dialog input')[%d].value = %s" % (n, json.dumps(value)))
        assert run("return document.querySelector('dialog h2').textContent") == name
        run("document.querySelector('dialog footer .on').click()")

    def said(): return run("return shell.now().text")
    try:
        # -- A new game
        browser.do("WebDriver:Navigate", url=address + "?k=" + server.editor.key)
        until("document.querySelector('.first')")
        shot("start")
        browser.press("New game")
        dialog("New game", "castle", place)
        until("window.shell && document.querySelector('h1')?.textContent === 'castle'")
        folder = os.path.join(place, "castle")
        assert os.path.exists(os.path.join(folder, "levels", "start.frame3d"))
        shot("home")
        # -- Its level, and playing while it is changed
        run("shell.open_file('levels/start.frame3d')")
        page = "document.querySelector('iframe:not([hidden])').contentWindow"
        until(page + ".editor?.renderer")
        assert run("return shell.what().script") == "game.py", "the level's own game is played"
        run("document.getElementById('play').click()")
        until("shell.now().playing && shell.now().text.includes('ready')")
        time.sleep(2)
        run("const w = %s, d = w.editor.work.data; d.things.find(t => t.object === 'House').at = [30, 18, 90]; w.editor.work.done()" % page)
        until("document.querySelector('#tabs').textContent.includes('•')")
        run("document.activeElement.blur(); %s.page.save_all()" % page)
        until("shell.now().text.includes('the change is in the game')")
        shot("level")
        # -- A mistake in the code is shown where it is
        run("shell.open_file('rules.py')")
        until(page + ".editor?.open?.has('rules.py')")
        run("const e = %s.editor.editor, m = e.getModel(); m.setValue(m.getValue().replace('light.yaw += 2', 'light.yaw += wrong'))" % page)
        until("document.querySelector('#tabs').textContent.includes('•')")
        run("shell.save_all()")
        until("shell.now().problems.length")
        problem = run("return shell.now().problems[0]")
        assert problem["file"] == "rules.py" and "wrong" in problem["message"], problem
        assert run("return shell.now().high"), "the output is open"
        shot("mistake")
        run("document.getElementById('play').click()")
        until("!shell.now().playing")
        run("const e = %s.editor.editor, m = e.getModel(); m.setValue(m.getValue().replace('+= wrong', '+= 2'))" % page)
        # -- The debugger, from a picture's tab, with what isn't saved yet
        run("shell.show('')")
        run("[...document.querySelectorAll('#home h2')].find(h => h.textContent.startsWith('Pictures')).querySelector('button').click()")
        dialog("New picture", "textures/wall")
        until("shell.shown === 'textures/wall.png'")
        run("document.getElementById('debug').click()")
        until("shell.now().state?.count > 5")
        with open(os.path.join(folder, "rules.py")) as file:
            assert "wrong" not in file.read(), "playing saves everything"
        shot("debug")
        run("document.getElementById('play').click()")
        until("!shell.now().playing")
        # -- An export
        if pythons.ready("linux"):
            browser.press("Export")
            until("document.querySelector('dialog[open]')")
            shot("export")
            run("document.querySelectorAll('dialog input')[1].checked = false; document.querySelectorAll('dialog input')[1].onchange()")
            dialog("Export")
            until("shell.now().text.includes('Show folder')")
            assert os.path.exists(os.path.join(folder, "export", "linux", "play.sh")), said()
        # -- Another game, and back
        run("shell.show('')")
        browser.press("Games")
        until("document.querySelector('.first')")
        assert "castle" in run("return document.querySelector('.files').textContent")
        shot("games")
        browser.press("Open folder")
        until("document.querySelector('.choose button')")
        run("document.querySelector('dialog').close(); document.querySelector('.files button').click()")
        until("window.shell && document.querySelector('h1')?.textContent === 'castle'")
        print("Everything went well")
    except BaseException:
        shot("failed")
        print(run("return JSON.stringify([window.shell?.now?.(), document.querySelector('.toast, .wrong')?.textContent])"), server.editor.lines[-5:])
        raise
    finally:
        browser.close()
        server.editor.do_stop()
        server.shutdown()
        screen.terminate()
        shutil.rmtree(place, True)


main(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())

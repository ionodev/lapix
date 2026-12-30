"""The workspace in a hidden Firefox: the tree, properties, the storyboard and the frame editor, with real clicks, and a game of several frames.
python3 workspace_in_browser.py [FOLDER_FOR_PICTURES]. The games play on a hidden screen, which needs Xvfb."""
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
place = tempfile.mkdtemp(prefix="lapix-workspace")
os.environ["XDG_CONFIG_HOME"], os.environ["XDG_CACHE_HOME"] = os.path.join(place, "config"), os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))
from firefox import Browser  # noqa: E402
from lapix import editor, events, frame3d, project, starter  # noqa: E402


def main(pictures):
    os.makedirs(pictures, exist_ok=True)
    folder = os.path.join(place, "hall")
    starter.make(folder, events=True)
    screen = subprocess.Popen(["Xvfb", ":95", "-screen", "0", "1280x800x24"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    browser = Browser()
    os.environ.update(DISPLAY=":95", XDG_SESSION_TYPE="x11")
    os.environ.pop("WAYLAND_DISPLAY", None)
    server, address = editor.serve(folder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    run, until = browser.run, browser.until

    def shot(name): browser.picture(os.path.join(pictures, name + ".png"))
    def app(): return project.load(os.path.join(folder, "game.lapix"))
    def titles(): return [frame["title"] for frame in app()["frames"]]
    def spot(css, nth=0): return run("const r = document.querySelectorAll(%s)[%d].getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]" % (json.dumps(css), nth))
    def leaf(name): return run("return [...document.querySelectorAll('.leaf')].findIndex(l => l.querySelector('.name').textContent === %s)" % json.dumps(name))
    def click(css, nth=0): browser.drag(spot(css, nth))
    def pick(label): run("[...document.querySelectorAll('.menu .entry > button')].find(b => b.textContent === %s).click()" % json.dumps(label))
    def told(): return run("return document.querySelector('#about').textContent")
    page = "document.querySelector('iframe:not([hidden])').contentWindow"

    def put(label, value):
        run("const i = document.querySelector('#about [aria-label=\"%s\"]'); i.value = %s; i.onchange()" % (label, json.dumps(value)))
        time.sleep(0.4)
    try:
        browser.do("WebDriver:Navigate", url=address + "?k=" + server.editor.key)
        until("document.querySelectorAll('.leaf').length === 7 && document.querySelector('.board')")
        # -- The application
        put("Name", "Great Hall")
        put("Width", "1200")
        assert (app()["name"], app()["window"]) == ("Great Hall", [1200, 540])
        # -- The storyboard: a new frame, its title, its place and its transitions
        click("#new_frame")
        until("document.querySelectorAll('.board[data-file]').length === 2")
        assert app()["frames"][1]["events"] == ["levels/frame_2.events"] and os.path.exists(os.path.join(folder, "levels", "frame_2.events"))
        put("Title", "Cellar")
        put("Fade in", "0.3")
        assert titles() == ["Start", "Cellar"] and app()["frames"][1]["fade in"] == 0.3
        shot("storyboard")
        time.sleep(0.3)
        first, second = spot(".board .small", 0), spot(".board .small", 1)
        browser.drag(second, [second[0], second[1] - 20], [first[0], first[1] - 20])
        time.sleep(0.5)
        assert titles() == ["Cellar", "Start"], titles()
        first, second = spot(".board .small", 0), spot(".board .small", 1)
        browser.drag(first, [first[0], first[1] + 20], [second[0], second[1] + 25])
        time.sleep(0.5)
        assert titles() == ["Start", "Cellar"], titles()
        # -- An object in the tree shows its properties, whatever editor is open
        click(".leaf .name", leaf("House"))
        until("document.querySelector('#properties_of').textContent === 'House' && document.querySelector('#about [aria-label=Name]')?.value === 'House'")
        assert run("return shell.shown") == "" and "brick" in told()
        put("Size across", "70")
        until("document.querySelector('#tabs').textContent.includes('•')")
        run("shell.save_all()")
        time.sleep(0.6)
        assert frame3d.load(os.path.join(folder, "levels", "start.frame3d"))["objects"]["House"]["size"][0] == 70
        # -- What an object has besides: a value, a movement with a node, a qualifier, a behaviour
        run("window.prompt = (_, usual) => usual; document.querySelectorAll('iframe').forEach(f => f.contentWindow.prompt = window.prompt)")
        plus = lambda label: run("document.querySelector('#about [aria-label=\"%s\"]').click()" % label)
        plus("New: Alterable values")
        put("health", "7")
        plus("New: Flags")
        plus("New movement")
        run("const s = document.querySelector('#about [aria-label=\"Type of movement\"]'); s.selectedIndex = [...s.options].findIndex(o => o.textContent === 'Path'); s.onchange()")
        time.sleep(0.3)
        plus("New node")
        put("Node 1 x", "12")
        put("Qualifiers", "Good, Tall")
        run("const s = document.querySelector('#about [aria-label=Force]'); s.selectedIndex = [...s.options].findIndex(o => o.textContent === 'Treadmill'); s.onchange()")
        time.sleep(0.3)
        put("Strength", "35")
        plus("New behaviour")
        until("shell.shown === 'behaviours/house.events'")
        run("shell.save_all()")
        time.sleep(0.8)
        house = frame3d.load(os.path.join(folder, "levels", "start.frame3d"))["objects"]["House"]
        assert house["values"] == {"health": 7, "awake": False} and house["qualifiers"] == ["Good", "Tall"] and house["events"] == ["behaviours/house.events"], house
        assert house["force"] == {"strength": 35, "way": "to the right", "kind": "carry"}, house
        assert house["movements"][0]["kind"] == "path" and house["movements"][0]["nodes"] == [{"at": [12, 0, 30]}], house["movements"]
        run("shell.show('')")
        # -- The application: a value for all frames, a key, the window
        click(".leaf .name", 0)
        time.sleep(0.4)
        plus("New global value")
        time.sleep(0.4)
        put("score", "25")
        put("Key jump", "e")
        put("Key up of player 2", "o")
        put("Frame rate", "30")
        run("const c = document.querySelector('#about [aria-label=Resizable]'); c.checked = false; c.onchange()")
        time.sleep(0.4)
        assert app()["values"] == {"score": 25} and app()["keys"] == {"jump": "e"} and app()["resizable"] is False and app()["keys of others"] == {"2": {"up": "o"}} and app()["frame rate"] == 30, app()
        # -- Find all, and what somebody prefers
        run("shell.pressed({key: 'F', ctrlKey: true, shiftKey: true, preventDefault() {}, stopPropagation() {}})")
        run("const i = document.querySelector('dialog[open] input'); i.value = 'light'; i.oninput()")
        until("document.querySelectorAll('dialog[open] .choose button').length > 3")
        assert "Event 3" in run("return document.querySelector('dialog[open] .choose').textContent"), run("return document.querySelector('dialog[open] .choose').textContent")
        shot("find")
        run("document.querySelector('dialog[open]').close()")
        browser.press("Preferences")
        run("const s = document.querySelector('dialog[open] [aria-label=\"Order of objects\"]'); s.value = 'name'")
        shot("preferences")
        run("document.querySelector('dialog[open] footer .on').click()")
        until("document.querySelectorAll('.leaf .name')[2].textContent === 'Crate'")
        assert server.editor.get_preferences()["sort"] == "name"
        # -- The frame editor: Insert object, one click for what and one for where
        click("#to_frame")
        until(page + ".editor?.renderer")
        assert run("return shell.shown") == "levels/start.frame3d"
        time.sleep(1.5)
        inner = lambda css: run("const f = document.querySelector('iframe:not([hidden])').getBoundingClientRect(), r = [...%s.document.querySelectorAll('button')].find(b => b.textContent.trim() === %s).getBoundingClientRect(); return [f.x + r.x + r.width / 2, f.y + r.y + r.height / 2]" % (page, json.dumps(css)))
        browser.drag(inner("Insert object"))
        until(page + ".document.querySelector('#insert_box[open]')")
        shot("insert")
        browser.drag(inner("Cone"))
        x, y, w, h = run("const f = document.querySelector('iframe:not([hidden])').getBoundingClientRect(), r = %s.document.getElementById('over').getBoundingClientRect(); return [f.x + r.x, f.y + r.y, r.width, r.height]" % page)
        browser.drag([x + w * .8, y + h * .6])
        until("document.querySelector('#properties_of').textContent === 'Cone'")
        shot("frame")
        run("shell.save_all()")
        time.sleep(1.2)
        assert "Cone" in frame3d.load(os.path.join(folder, "levels", "start.frame3d"))["objects"]
        until("[...document.querySelectorAll('.leaf .name')].some(l => l.textContent === 'Cone')")
        # -- The bar goes to the events of the same frame, back, and to the next frame
        click("#to_grid")
        until("shell.shown === 'rules.events'")
        until(page + ".document.querySelector('.grid .head')")
        assert "Cone" in run("return %s.document.querySelector('.grid .head').textContent" % page)
        run("document.querySelector('#bar [aria-label=Back]').click()")
        until("shell.shown === 'levels/start.frame3d'")
        run("document.querySelector('#bar [aria-label=\"Next frame\"]').click()")
        until("shell.shown === 'levels/frame_2.frame3d'")
        until("document.querySelector('#properties_of').textContent === 'Cellar'")
        # -- A copy of a frame, from its menu, and taking it out again
        run("shell.show('')")
        time.sleep(0.3)
        run("const l = [...document.querySelectorAll('.leaf')].find(l => l.querySelector('.name').textContent === 'Start'), r = l.getBoundingClientRect(); l.dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: r.x + 40, clientY: r.y + 8}))")
        shot("menu")
        pick("Clone")
        until("document.querySelectorAll('.board[data-file]').length === 3")
        assert titles() == ["Start", "Start 2", "Cellar"] and app()["frames"][1]["events"] == ["levels/start_2.events"], app()
        run("window.confirm = () => true; const l = [...document.querySelectorAll('.leaf')].find(l => l.querySelector('.name').textContent === 'Start 2'), r = l.getBoundingClientRect(); l.dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: r.x + 40, clientY: r.y + 8}))")
        pick("Delete")
        until("document.querySelectorAll('.board[data-file]').length === 2")
        assert os.path.exists(os.path.join(folder, "levels", "start_2.frame3d")), "its files stay"
        # -- Playing: from the first frame to the next one, each with its own events, and a frame alone
        lists = events.load(os.path.join(folder, "rules.events"))
        lists["values"]["here"] = 0
        lists["events"] += [{"if": [{"is": "after", "seconds": "1"}], "do": [{"do": "next frame"}]}, {"if": [{"is": "always"}], "do": [{"do": "add", "value": "here", "number": "1"}]}]
        other = events.new()
        other["values"]["there"] = 0
        other["events"] = [{"if": [{"is": "always"}], "do": [{"do": "add", "value": "there", "number": "1"}, {"do": "add", "value": "found", "number": "1"}]}]
        for path, data in ("rules.events", lists), ("levels/frame_2.events", other):
            with open(os.path.join(folder, path), "w") as file:
                file.write(events.text(data))
        run("document.getElementById('debug').click()")
        until("shell.now().state?.count && !shell.now().state.objects.some(o => o.name === 'House')")
        assert not run("return shell.now().problems.length"), run("return shell.now().text")
        shot("playing")
        run("document.getElementById('play').click()")
        until("!shell.now().playing")
        run("shell.run_frame('levels/frame_2.frame3d')")
        until("shell.now().playing && shell.now().text.includes('ready')")
        time.sleep(1)
        assert not run("return shell.now().problems.length"), run("return shell.now().text")
        run("document.getElementById('play').click()")
        until("!shell.now().playing")
        print("Everything went well")
    except BaseException:
        shot("failed")
        print(run("return JSON.stringify([window.shell?.now?.().text, document.querySelector('.toast, .wrong')?.textContent])")[-900:])
        raise
    finally:
        browser.close()
        server.editor.do_stop()
        server.shutdown()
        screen.terminate()
        shutil.rmtree(place, True)


main(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())

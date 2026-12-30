"""The Events tab in a hidden Firefox: a new game without code, events made with real clicks and keys, played and changed meanwhile.
python3 events_in_browser.py [FOLDER_FOR_PICTURES]. The games play on a hidden screen, which needs Xvfb."""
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
place = tempfile.mkdtemp(prefix="lapix-events")
os.environ["XDG_CONFIG_HOME"] = os.path.join(place, "config")
from firefox import Browser  # noqa: E402
from lapix import editor, events  # noqa: E402
CTRL, ALT, DELETE, UP, ENTER = "\ue009", "\ue00a", "\ue017", "\ue013", "\ue007"


def main(pictures):
    os.makedirs(pictures, exist_ok=True)
    screen = subprocess.Popen(["Xvfb", ":96", "-screen", "0", "1280x800x24"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    browser = Browser()
    os.environ.update(DISPLAY=":96", XDG_SESSION_TYPE="x11")
    os.environ.pop("WAYLAND_DISPLAY", None)
    server, address = editor.serve()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    run, until = browser.run, browser.until
    path = os.path.join(place, "quiet", "rules.events")

    def shot(name): browser.picture(os.path.join(pictures, name + ".png"))
    def page(code): return run("const w = document.querySelector('iframe:not([hidden])').contentWindow, document_ = w.document; " + code)
    def soon(code): until("(() => { const w = document.querySelector('iframe:not([hidden])').contentWindow; return %s; })()" % code)
    def data(): return page("return JSON.parse(JSON.stringify(w.editor.work.data))")

    def click(css, nth=0):
        """A real click on something in the tab."""
        x, y = page("const f = document.querySelector('iframe:not([hidden])').getBoundingClientRect(), all = document_.querySelectorAll(%s), one = all[%d < 0 ? all.length + %d : %d]; one.scrollIntoView({block: 'nearest'}); const r = one.getBoundingClientRect(); return [f.x + r.x + r.width / 2, f.y + r.y + r.height / 2]" % (json.dumps(css), nth, nth, nth))
        browser.drag((x, y))

    def chord(modifier, key):
        browser.do("WebDriver:PerformActions", actions=[{"type": "key", "id": "keys", "actions": [{"type": "keyDown", "value": modifier}, {"type": "keyDown", "value": key}, {"type": "keyUp", "value": key}, {"type": "keyUp", "value": modifier}]}])
    try:
        browser.do("WebDriver:Navigate", url=address + "?k=" + server.editor.key)
        until("document.querySelector('.first')")
        browser.press("New game")
        run("const i = document.querySelectorAll('dialog input, dialog select'); i[0].value = 'quiet'; i[1].value = arguments[0]; i[2].value = '1'", place)
        shot("new")
        run("document.querySelector('dialog footer .on').click()")
        until("window.shell && document.querySelector('h1')?.textContent === 'quiet'")
        assert not any(name.endswith(".py") and name != "game.py" for name in os.listdir(os.path.join(place, "quiet")))
        run("shell.open_file('rules.events')")
        soon("w.editor?.read.python")
        assert page("return w.editor.read.mistakes.length") == 0
        # -- The grid: a new condition from the menu of an object, and an action in the column of another one
        def pick(*labels):
            # All in one go: the pointer lies somewhere over the menu, and would close a submenu in between
            page("for (const label of %s) [...document_.querySelectorAll('.menu .entry > button')].filter(b => b.offsetParent).find(b => b.textContent === label).click()" % json.dumps(labels))
        def chosen(name): page("[...document_.querySelectorAll('#kinds.objects button')].find(b => b.lastChild.textContent === %s).click()" % json.dumps(name))
        first = data()
        assert page("return document_.querySelectorAll('.grid .cell.has').length") > 3
        shot("grid")
        click(".grid .new")
        soon("w.document.querySelector('#choose[open] .objects button')")
        shot("objects")
        chosen("Mouse and keyboard")
        pick("The keyboard")
        shot("menu")
        pick("Upon pressing a key")
        soon("w.editor.work.data.events.at(-1).if?.[0]?.is === 'pressed'")
        number = page("return w.editor.chosen[0]")
        page("document_.querySelector('[data-key=\"%d.Object:Light\"]').click()" % number)
        pick("Visibility", "Make object invisible")
        soon("w.editor.work.data.events.at(-1).do.length === 1")
        assert data()["events"][-1]["do"] == [{"do": "hide", "thing": "Light"}]
        page("document_.querySelector('[data-key=\"%d.Object:Light\"]').click()" % number)
        soon("w.document.querySelector('#actions[open] .line')")
        shot("actions")
        page("document_.querySelector('#actions footer button').click()")
        page("const l = document_.querySelector('.grid .erow.on .line'), r = l.getBoundingClientRect(); l.dispatchEvent(new w.MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: r.x + 20, clientY: r.y + 10}))")
        shot("condition")
        pick("Negate")
        soon("w.editor.work.data.events.at(-1).if[0].not")
        page("const l = document_.querySelector('.grid .erow.on .line'), r = l.getBoundingClientRect(); l.dispatchEvent(new w.MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: r.x + 20, clientY: r.y + 10}))")
        pick("OR operator (filtered)")
        soon("w.document.querySelector('#choose[open] .objects button')")
        chosen("Light")
        pick("Position", "Compare distance to another object")
        soon("w.editor.work.data.events.at(-1).if.length === 3")
        assert [one["is"] for one in data()["events"][-1]["if"]] == ["pressed", "or", "near"]
        # -- The expression editor: a wrong one says so, objects and functions put their words in
        page("const c = document_.querySelector('.grid .erow.on [data-key$=far]').parentElement.querySelector('.sum'); c.click()")
        soon("w.document.querySelector('#sum .valid')?.textContent === 'Valid expression'")
        page("const i = document_.querySelector('#sum textarea'); i.value = 'Ligt.x'; i.oninput()")
        soon("w.document.querySelector('#sum .valid.bad')")
        page("const i = document_.querySelector('#sum textarea'); i.value = ''; [...document_.querySelectorAll('#sum .functions button')].find(b => b.textContent === 'Max').click()")
        assert page("const i = document_.querySelector('#sum textarea'); return i.value.slice(i.selectionStart, i.selectionEnd)") == "0"
        page("[...document_.querySelectorAll('#sum #kinds button')].find(b => b.textContent.endsWith('Crate')).click()")
        shot("expression")
        pick("Position", "Y coordinate")
        soon("w.document.querySelector('#sum .valid')?.textContent === 'Valid expression'")
        page("document_.querySelector('#sum .on').click()")
        soon("w.editor.work.data.events.at(-1).if[2].far === 'max(Crate.y, 1)'")
        click(".grid .new")
        soon("w.document.querySelector('#choose[open]')")
        page("document_.querySelector('#choose').close()")
        time.sleep(0.2)
        assert len(data()["events"]) == len(first["events"]) + 1, "nothing chosen leaves no empty event"
        # -- Marks, conditions and columns are dragged
        def at(css): return page("const f = document.querySelector('iframe:not([hidden])').getBoundingClientRect(), one = document_.querySelector(%s); one.scrollIntoView({block: 'nearest', inline: 'nearest'}); const r = one.getBoundingClientRect(); return [f.x + r.x + r.width / 2, f.y + r.y + r.height / 2]" % json.dumps(css))
        def pull(one, other): browser.drag(at(one), [at(one)[0] + 9, at(one)[1] + 3], at(other), at(other)); time.sleep(0.4)
        turns = data()["events"][1]["do"]
        pull('[data-key="2.Object:Light"]', '[data-key="1.Object:Light"]')
        now = data()
        assert turns[0] in now["events"][0]["do"] and now["events"][1]["do"] == [], now["events"][:2]
        pull('[data-key="1.Object:Light"]', '[data-key="2.Object:Crate"]')
        assert data()["events"][1]["do"] == [{**turns[0], "thing": "Crate"}], "it belongs to another object now"
        chord(CTRL, "z")
        chord(CTRL, "z")
        assert data()["events"][1]["do"] == turns, data()["events"][:2]
        order = page("return [...document_.querySelectorAll('.column')].map(c => c.dataset.id)")
        pull('[data-id="Object:Light"]', '[data-id="Object:Crate"]')
        moved = page("return [...document_.querySelectorAll('.column')].map(c => c.dataset.id)")
        assert moved.index("Object:Light") == order.index("Object:Crate"), moved
        # -- A folder, a filter, a child event, and another object that takes over
        page("const c = document_.querySelector('[data-id=\"Object:Lamp\"]'), r = c.getBoundingClientRect(); c.dispatchEvent(new w.MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: r.x + 5, clientY: r.y + 60}))")
        pick("Insert object folder")
        soon("w.document.querySelector('[data-id=\"Folder:Folder 1\"]')")
        page("document_.querySelector('[data-id=\"Folder:Folder 1\"]').dispatchEvent(new w.MouseEvent('dblclick', {bubbles: true}))")
        soon("!w.document.querySelector('[data-id=\"Object:Lamp\"]')")
        page("const s = document_.querySelector('#shows'); s.value = 'used'; s.onchange()")
        soon("w.document.querySelectorAll('.column').length === 3")
        page("const s = document_.querySelector('#shows'); s.value = ''; s.onchange()")
        page("const n = document_.querySelectorAll('.erow.event .nr')[2], r = n.getBoundingClientRect(); n.dispatchEvent(new w.MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: r.x + 5, clientY: r.y + 5}))")
        shot("event_menu")
        pick("Add a new child condition")
        soon("w.document.querySelector('#choose[open] .objects button')")
        chosen("Special conditions")
        pick("Always")
        soon("w.editor.work.data.events[2].children?.[0].if.length === 1")
        assert page("return document_.querySelectorAll('.grid .kid').length") == 1
        shot("child")
        soon("w.editor.read.mistakes.length === 0")
        page("const n = document_.querySelectorAll('.erow.event .nr')[2], r = n.getBoundingClientRect(); n.dispatchEvent(new w.MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: r.x + 5, clientY: r.y + 5}))")
        pick("Add an Else event")
        soon("w.editor.work.data.events[3].if[0].is === 'else'")
        soon("w.editor.read.mistakes.length === 0")
        shot("else")
        # -- The font and the tooltip of a text and a button
        page("w.editor.work.data.controls.Go = {kind: 'button', at: [10, 60, 80, 24]}; w.editor.work.done('go')")
        said = lambda label, value: run("const i = [...document.querySelectorAll('[aria-label], [data-key]')].find(i => i.getAttribute('aria-label') === %s || i.dataset.key === %s); i.value = %s; i.onchange()" % (json.dumps(label), json.dumps(label), json.dumps(value)))
        soon("[...document.querySelectorAll('[aria-label]')].some(i => i.getAttribute('aria-label') === 'Font size of Hint')")
        said("Font size of Hint", "24")
        said("s.Go.tooltip", "Begins")
        run("const d = [...document.querySelectorAll('#about details')].find(d => d.querySelector('[aria-label=\"Font of Hint\"]')); d.open = true; d.scrollIntoView({block: 'center'})")
        time.sleep(0.3)
        shot("font")
        soon("JSON.stringify(w.editor.work.data.styles) === JSON.stringify({Hint: {size: 24}, Go: {tooltip: 'Begins'}})")
        soon("w.editor.read.mistakes.length === 0")
        for _ in range(3):
            page("document_.activeElement.blur()")
            chord(CTRL, "z")
        soon("!Object.keys(w.editor.work.data.styles).length && !w.editor.work.data.controls.Go")
        page("document_.activeElement.blur()")
        chord(CTRL, "z")
        soon("w.editor.work.data.events[3]?.if?.[0]?.is !== 'else'")
        page("const c = document_.querySelector('[data-id=\"Object:Light\"]'), r = c.getBoundingClientRect(); c.dispatchEvent(new w.MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: r.x + 5, clientY: r.y + 60}))")
        pick("Replace by another object", "House")
        soon("w.editor.work.data.events[2].if[0].thing === 'House'")
        assert "Light" not in json.dumps(data()["events"][:4]), data()["events"]
        for _ in range(3):
            page("document_.activeElement.blur()")
            chord(CTRL, "z")
        soon("!w.editor.work.data.events[2].children && w.editor.work.data.events[2].if[0].thing === 'Light'")
        click(".nr", -2)
        browser.keys(DELETE)
        soon("w.editor.work.data.events.length === %d" % len(first["events"]))
        run("document.getElementById('to_list').click()")
        soon("!w.document.querySelector('.grid') && w.document.querySelector('.event .both') && w.document.querySelectorAll('.nr').length === %d" % page("return w.editor.rows().length"))
        # -- An event: when E is pressed, a crate comes
        click(".nr", -1)
        click("#add_event")
        soon("w.document.querySelector('#choose[open]')")
        browser.keys(*"upon pressing a key", ENTER)
        soon("w.editor.work.data.events.at(-1).if.length === 1")
        assert data()["events"][-1]["if"][0] == {"is": "pressed", "key": "e"}
        click(".event.on .plus", -1)
        soon("w.document.querySelector('#choose[open]')")
        browser.keys(*"create object", ENTER)
        soon("w.editor.work.data.events.at(-1).do.length === 1")
        page("const s = document_.querySelectorAll('.event.on select')[1]; s.focus(); s.value = 'Crate'; s.onchange()")
        time.sleep(0.2)
        assert data()["events"][-1]["do"][0]["thing"] == "Crate", data()["events"][-1]
        # -- A wrong calculation is told at its event
        click(".event.on input[type=text]")
        chord(CTRL, "a")
        browser.keys(*"Crat.x", ENTER)
        soon("w.document.querySelector('.message')")
        assert "Crat" in page("return document_.querySelector('.event.wrong .message').textContent")
        shot("wrong")
        click(".event.on input[type=text]")
        chord(CTRL, "a")
        browser.keys(*"Crate.x + 5", ENTER)
        soon("!w.document.querySelector('.message')")
        # -- Undo, copies, moving and removing with the keys
        click(".nr", -1)
        before = data()
        chord(CTRL, "d")
        soon("w.editor.work.data.events.length === %d" % (len(before["events"]) + 1))
        chord(ALT, UP)
        chord(ALT, UP)
        assert page("return w.editor.chosen[0]") == len(before["events"]) - 1
        browser.keys(DELETE)
        soon("w.editor.work.data.events.length === %d" % len(before["events"]))
        assert data() == before
        chord(CTRL, "z")
        soon("w.editor.work.data.events.length === %d" % (len(before["events"]) + 1))
        browser.keys(DELETE)
        # -- Drag the last one to the top by its number
        spots = page("const f = document.querySelector('iframe:not([hidden])').getBoundingClientRect(); return [...document_.querySelectorAll('.nr')].map(n => { const r = n.getBoundingClientRect(); return [f.x + r.x + 12, f.y + r.y + 14]; })")
        browser.drag(spots[-1], spots[1], spots[0])
        soon("w.editor.work.data.events[0].if[0]?.is === 'pressed'")
        shot("events")
        # -- Buttons, menus, one name for several things, and groups that take values or belong to a thing
        page("w.prompt = (_, usual) => usual")
        for name in "Buttons", "Fields", "Lists", "Menus", "Qualifiers":
            run("[...document.querySelectorAll('#about h2')].find(h => h.textContent.startsWith('%s')).querySelector('button').click()" % name)
            time.sleep(0.2)
        now = data()
        assert sorted(now["controls"]) == ["Choices", "Name", "Play"] and list(now["menus"]) == ["Pause"] and list(now["kinds"]) == ["Enemy"], now
        page("const d = w.editor.work.data; d.kinds.Enemy.push('Crate', 'Light'); for (const how of Object.values(d.controls)) how.shown = false; d.events.push({group: 'Rain', called: true, takes: ['many'], events: []}, {group: 'Brain', of: 'Crate', events: [{if: [{is: 'picked', menu: 'Pause', row: 'Quit'}], do: [{do: 'run', group: 'Rain', number: '1', with: {many: '2'}}]}]}); w.editor.work.done()")
        time.sleep(0.8)
        assert page("return w.editor.read.mistakes.length") == 0, page("return w.editor.read.mistakes")
        assert page("return document_.querySelectorAll('.words').length ? [...document_.querySelectorAll('.words')].at(-1).textContent : ''").count("many") == 1
        shot("screen")
        # -- Play saves it; pressing E in the game isn't possible from here, so an event does what can be seen
        run("document.getElementById('debug').click()")
        until("shell.now().state?.count > 5")
        assert events.load(path)["events"][0]["if"][0]["is"] == "pressed"
        crates = "(shell.now().state?.objects ?? []).filter(o => o.name === 'Crate').length"
        until("%s === 3" % crates)
        page("w.editor.work.data.events[0].if = [{is: 'every', seconds: '0.2'}]; w.editor.work.done()")
        page("w.page.save_all()")
        until("%s > 5" % crates)
        assert "started again" not in run("return shell.now().text"), "it changed while the game went on"
        # -- A mistake while it runs leads to its event
        page("w.editor.work.data.events[0].do = [{do: 'python', code: 'x = 1 / 0'}]; w.editor.work.done()")
        page("w.page.save_all()")
        until("shell.now().problems.length")
        soon("w.document.querySelector('.event.wrong .message')")
        assert "ZeroDivision" in page("return document_.querySelector('.event.wrong .message').textContent") and page("return w.editor.chosen[0]") == 1
        page("document_.getElementById('python').click()")
        shot("mistake")
        run("document.getElementById('play').click()")
        print("Everything went well")
    except BaseException:
        shot("failed")
        print(run("return JSON.stringify([window.shell?.now?.().text, document.querySelector('.toast, .wrong')?.textContent])")[-800:])
        raise
    finally:
        browser.close()
        server.editor.do_stop()
        server.shutdown()
        screen.terminate()
        shutil.rmtree(place, True)


main(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())

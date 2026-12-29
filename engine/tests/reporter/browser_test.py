"""browser_test.py [FOLDER_FOR_PICTURES]: the bug reporter in a hidden Firefox, with real keys and the real mouse. Reports wait, also while the page is loaded
again, until Tab offers all of them as one download."""
import functools
import glob
import http.server
import os
import re
import sys
import tempfile
import threading
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
from firefox import Browser  # noqa: E402
from lapix import build  # noqa: E402
from lapix.__main__ import game_in  # noqa: E402

F8, ENTER, ESCAPE, TAB = "\ue038", "\ue007", "\ue00c", "\ue004"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_): pass


def main(pictures):
    os.makedirs(pictures, exist_ok=True)
    folder, downloads = build.make(game_in(os.path.join(HERE, "game.py")), "web"), tempfile.mkdtemp()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browser = Browser(downloads)
    shot = lambda name: browser.picture(os.path.join(pictures, "web_%s.png" % name))
    ticks = lambda: int(re.search(r'"value": "(\d+)"', browser.run("return globalThis.askPython('ticks')"))[1])
    listen = lambda: browser.run("window.said = []; for (const kind of ['error', 'warn']) { const old = console[kind]; console[kind] = (...a) => { said.push(a.join(' ')); old(...a); }; }")
    try:
        browser.do("WebDriver:Navigate", url="http://127.0.0.1:%d/" % server.server_port)
        listen()
        browser.until("globalThis.askPython && !document.getElementById('words')", 90)
        time.sleep(2)
        wide, high = browser.run("return [innerWidth, innerHeight]")
        scale = min(wide / 960, high / 720)
        spot = lambda x, y: (wide / 2 + (0.8 * x - 0.4) * 960 * scale, high / 2 + (0.8 * y - 0.5) * 720 * scale)
        browser.drag((wide / 2, high / 2))                    # A click gives the game the mouse, if this browser does
        time.sleep(0.5)
        print("the game has the mouse:", browser.run("return !!document.pointerLockElement"))
        shot("before")
        browser.keys(F8)
        time.sleep(1)
        before = ticks()
        time.sleep(0.5)
        assert ticks() == before, "the game waits"
        assert not browser.run("return !!document.pointerLockElement"), "the mouse is free"
        browser.keys(*"It floats, \u00c5se / 'this'")
        browser.drag(spot(0.5, 0.42))
        browser.drag(spot(0.7, 0.4), spot(0.8, 0.6), spot(0.98, 0.85))
        time.sleep(0.3)
        shot("page")
        browser.keys(ENTER)
        time.sleep(2.5)
        assert ticks() > before, "the game goes on"
        print("the game has the mouse again:", browser.run("return !!document.pointerLockElement"))
        shot("after")
        assert not os.listdir(downloads), "nothing is downloaded yet"
        browser.keys(F8)
        time.sleep(0.7)
        browser.keys("x", ESCAPE)
        time.sleep(1.5)
        now = ticks()
        time.sleep(0.5)
        assert ticks() > now, "Escape drops it"
        browser.do("WebDriver:Refresh")
        browser.until("globalThis.askPython && !document.getElementById('words')", 90)
        listen()
        time.sleep(2)
        browser.keys(F8)
        time.sleep(0.7)
        browser.keys(*"second", ENTER)
        time.sleep(1.5)
        browser.keys(F8)
        time.sleep(0.7)
        shot("two_kept")
        browser.keys(*"third", TAB)
        time.sleep(2.5)
        now = ticks()
        time.sleep(0.5)
        assert ticks() > now, "the game goes on after Tab"
        file, = glob.glob(os.path.join(downloads, "*.zip"))
        print(os.path.basename(file))
        assert os.path.basename(file) == "Reporter reports 001-003.zip"
        with zipfile.ZipFile(file) as packed:
            assert packed.testzip() is None and packed.namelist() == ["001.txt", "001.png", "002.txt", "002.png", "003.txt", "003.png"]
            assert "\nsecond\n" in packed.read("002.txt").decode() and "\nthird\n" in packed.read("003.txt").decode()
            text = packed.read("001.txt").decode()
            with open(os.path.join(pictures, "web_report.png"), "wb") as out:
                out.write(packed.read("001.png"))
        print(text)
        assert "\nIt floats, \u00c5se / 'this'\n" in text and re.search(r"1\. A point at .*, which meets Cup#2 ", text) and re.search(r"2\. A box from .*, around Ball\n", text)
        browser.keys(F8)
        time.sleep(0.7)
        browser.keys(TAB)
        time.sleep(0.5)
        shot("none_left")
        assert len(os.listdir(downloads)) == 1, "nothing to give"
        browser.keys(*"new", TAB)
        time.sleep(2)
        assert os.path.exists(os.path.join(downloads, "Reporter report 004.zip")) and len(os.listdir(downloads)) == 2, "a new collection"
        print("said:", browser.run("return said"))
        print("Everything went well")
    finally:
        browser.close()
        server.shutdown()


main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "pictures"))

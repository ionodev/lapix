"""Presses "Copy for Claude" in the real pages, in a hidden Firefox with a profile of its own: python3 editor_in_browser.py [FOLDER_FOR_PICTURES]"""
import json
import os
import shutil
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]
from firefox import Browser  # noqa: E402
from lapix import editor  # noqa: E402
from references_test import GAME, LEVEL  # noqa: E402


def main(pictures):
    os.makedirs(pictures, exist_ok=True)
    folder = tempfile.mkdtemp()
    os.makedirs(os.path.join(folder, "levels"))
    with open(os.path.join(folder, "game.py"), "w") as file:
        file.write(GAME)
    with open(os.path.join(folder, "levels", "town.frame3d"), "w") as file:
        json.dump({**LEVEL, "materials": {"Wood": {"colour": [190, 140, 80]}}}, file)
    server, address = editor.serve(folder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browser = Browser()

    def copied(starts, *words):
        browser.until("document.querySelector('.toast')")
        text = browser.pasted()
        print(text)
        assert text.startswith(starts) and all(word in text for word in words), (starts, words)
        browser.run("document.querySelector('.toast').remove()")
    try:
        browser.do("WebDriver:Navigate", url=address + "edit?file=levels/town.frame3d&k=" + server.editor.key)
        browser.until("window.editor && editor.renderer")
        browser.press("Copy for Claude")
        copied("An area of levels/town.frame3d: x ", "Crate#1 at (0, 2, 10)")
        browser.run("editor.chosen = [1]")
        browser.press("Copy for Claude")
        copied("Crate#2 in levels/town.frame3d\nat (50, 2, 10.123), turned (0, 45, 0)", "game.py:6")
        browser.picture(os.path.join(pictures, "object.png"))
        browser.run("editor.chosen = [0, 1]")
        browser.press("Copy for Claude")
        copied("An area of levels/town.frame3d: x -2 to 5", "Chosen:\n  Crate#1")
        browser.do("WebDriver:Navigate", url=address + "edit?file=game.py&line=10&k=" + server.editor.key)
        browser.until("window.editor?.state?.shown || document.querySelector('.missing')")
        if browser.run("return !!document.querySelector('.missing')"):
            return print("The code page needs  lapix get-monaco")
        browser.until("editor.editor.getPosition().lineNumber === 10")
        browser.press("Copy for Claude")
        copied("game.py, line 10, in update()\n 10      crate.x += 1\n")
        server.editor.lines = ["Traceback (most recent call last):", '  File "%s/game.py", line 10, in update' % server.editor.folder, "AttributeError: no x"]
        server.editor.count = 3
        browser.until("document.querySelectorAll('#heads button').length > 4")
        browser.picture(os.path.join(pictures, "mistake.png"))
        browser.do("WebDriver:ElementClick", id=next(iter(browser.do("WebDriver:FindElement", using="css selector", value="#heads button:last-child")["value"].values())))
        copied("A mistake of the game:", "AttributeError: no x", ">10      crate.x += 1")
        print("Everything went well")
    finally:
        browser.close()
        server.shutdown()
        shutil.rmtree(folder, True)


main(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())

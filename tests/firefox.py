"""A hidden Firefox for tests, with a profile of its own, real keys and the real mouse."""
import base64
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time


class Browser:
    """Firefox, driven the way its own tests do it."""

    def __init__(self, downloads=None):
        """downloads: a folder that they go to without asking."""
        self.profile = tempfile.mkdtemp(prefix="lapix-firefox")
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        with open(os.path.join(self.profile, "user.js"), "w") as file:
            file.write('user_pref("marionette.port", %d);\nuser_pref("webgl.force-enabled", true);\nuser_pref("browser.shell.checkDefaultBrowser", false);\nuser_pref("datareporting.policy.dataSubmissionEnabled", false);\nuser_pref("app.update.enabled", false);\n' % port)
            if downloads:
                file.write('user_pref("browser.download.folderList", 2);\nuser_pref("browser.download.dir", %s);\nuser_pref("browser.download.useDownloadDir", true);\nuser_pref("browser.download.always_ask_before_handling_new_types", false);\n' % json.dumps(downloads))
        self.program = subprocess.Popen(["firefox", "--headless", "--marionette", "--no-remote", "--profile", self.profile, "--window-size", "1400,900"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                self.line = socket.create_connection(("127.0.0.1", port), 60)
                break
            except OSError:
                time.sleep(0.3)
        self.count, self.waiting = 0, b""
        self.read()
        self.do("WebDriver:NewSession")

    def read(self):
        while b":" not in self.waiting:
            self.waiting += self.line.recv(65536)
        size, self.waiting = self.waiting.split(b":", 1)
        while len(self.waiting) < int(size):
            self.waiting += self.line.recv(65536)
        told, self.waiting = self.waiting[:int(size)], self.waiting[int(size):]
        return json.loads(told)

    def do(self, what, **given):
        self.count += 1
        order = json.dumps([0, self.count, what, given]).encode()
        self.line.sendall(b"%d:%s" % (len(order), order))
        _, _, problem, answer = self.read()
        if problem:
            raise RuntimeError(problem["message"])
        return answer

    def run(self, script, *args):
        return self.do("WebDriver:ExecuteScript", script=script, args=list(args))["value"]

    def until(self, script, seconds=30):
        end = time.monotonic() + seconds
        while not self.run("return " + script):
            assert time.monotonic() < end, "%s never came true" % script
            time.sleep(0.2)

    def press(self, text):
        """A real click on a button with these words."""
        found = self.do("WebDriver:FindElement", using="xpath", value="//button[normalize-space()='%s']" % text)["value"]
        self.do("WebDriver:ElementClick", id=next(iter(found.values())))

    def keys(self, *keys):
        """Real keys, one after another, each up again before the next: letters, or the numbers that WebDriver has for others."""
        self.do("WebDriver:PerformActions", actions=[{"type": "key", "id": "keys", "actions": [one for key in keys for one in ({"type": "keyDown", "value": key}, {"type": "pause", "duration": 30}, {"type": "keyUp", "value": key})]}])

    def drag(self, *places):
        """The real mouse goes to the first place, and with its button down to the others. One place is a click."""
        move = lambda place: {"type": "pointerMove", "x": round(place[0]), "y": round(place[1]), "duration": 60}
        self.do("WebDriver:PerformActions", actions=[{"type": "pointer", "id": "mouse", "actions": [move(places[0]), {"type": "pointerDown", "button": 0}, *map(move, places[1:]), {"type": "pointerUp", "button": 0}]}])

    def pasted(self):
        """What the clipboard has, by really pasting it."""
        self.run("const b = document.createElement('textarea'); b.id = 'pasted'; b.style = 'position: fixed; z-index: 99'; document.body.append(b);")
        box = next(iter(self.do("WebDriver:FindElement", using="css selector", value="#pasted")["value"].values()))
        self.do("WebDriver:ElementSendKeys", id=box, text="\ue009v")
        text = self.run("const b = document.getElementById('pasted'), text = b.value; b.remove(); return text;")
        return text

    def picture(self, path):
        with open(path, "wb") as file:
            file.write(base64.b64decode(self.do("WebDriver:TakeScreenshot", full=False)["value"]))

    def close(self):
        self.line.close()
        self.program.terminate()
        self.program.wait(10)
        shutil.rmtree(self.profile, True)

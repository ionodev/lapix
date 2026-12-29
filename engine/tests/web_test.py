"""web_test.py FOLDER [PICTURE.png] [CODE ...]: opens a browser game in a hidden Firefox with a profile of its own, asks its rules, and keeps a picture.

"wait 500" instead of CODE waits so many milliseconds. For what is kept until the next time: PORT=8123 (what a browser keeps belongs to one address), PROFILE=folder, which stays,
and PREFS='user_pref("dom.storage.enabled", false);' for a browser with other settings."""
import base64
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

folder, picture, codes = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None, sys.argv[3:]
PAGE = r"""<script type="module">
const say = (what) => fetch("/say", {method: "POST", body: JSON.stringify(what)});
addEventListener("error", (e) => say({log: "Error: " + e.message}));
addEventListener("unhandledrejection", (e) => say({log: "Error: " + e.reason}));
for (const kind of ["log", "warn", "error"]) { const old = console[kind]; console[kind] = (...a) => { old(...a); say({log: a.join(" ")}); }; }
const began = performance.now(), wait = (ms) => new Promise((done) => setTimeout(done, ms));
while (!globalThis.askPython) { await wait(100); const w = document.getElementById("words"); if (w && w.textContent.startsWith("The game can't")) { say({log: w.textContent, over: true}); } }
say({log: "started after " + ((performance.now() - began) / 1000).toFixed(1) + " s"});
await wait(4000);
let frames = 0; const count = () => { frames++; requestAnimationFrame(count); }; requestAnimationFrame(count); await wait(2000);
say({log: "about " + frames / 2 + " pictures a second"});
if (globalThis.tickPython) { const a = performance.now(); for (let n = 0; n < 60; n++) globalThis.tickPython(); say({log: "the rules take " + ((performance.now() - a) / 60).toFixed(1) + " ms for each tick"}); }
for (const code of CODES) if (/^wait \d+$/.test(code)) await wait(+code.slice(5)); else say({log: code + " = " + globalThis.askPython(code)});
await wait(500);
let best = "";
for (let n = 0; n < 20; n++) { await new Promise((done) => requestAnimationFrame(() => { const now = document.getElementById("game").toDataURL(); if (now.length > best.length) best = now; done(); })); }
await say({picture: best, over: true});
</script>""".replace("CODES", json.dumps(codes))
over, wrong = threading.Event(), []


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args): super().__init__(*args, directory=folder)
    def log_message(self, *_): pass

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            with open(os.path.join(folder, "index.html"), encoding="utf-8") as file:
                data = file.read().replace("</body>", PAGE + "</body>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        super().do_GET()

    def do_POST(self):
        told = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(204)
        self.end_headers()
        if "log" in told:
            print(told["log"][:6000], flush=True)
            if "rror" in told["log"] or "can't start" in told["log"]:
                wrong.append(told["log"])
        if told.get("picture") and picture:
            with open(picture, "wb") as file:
                file.write(base64.b64decode(told["picture"].split(",")[1]))
        if told.get("over"):
            over.set()


server = http.server.ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", 0))), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
profile = os.environ.get("PROFILE") or tempfile.mkdtemp(prefix="lapix-web")
os.makedirs(profile, exist_ok=True)
with open(os.path.join(profile, "user.js"), "w") as file:
    file.write('user_pref("webgl.force-enabled", true);\nuser_pref("browser.shell.checkDefaultBrowser", false);\nuser_pref("datareporting.policy.dataSubmissionEnabled", false);\nuser_pref("app.update.enabled", false);\nuser_pref("browser.sessionstore.resume_from_crash", false);\n' + os.environ.get("PREFS", "") + "\n")
browser = subprocess.Popen(["firefox", "--headless", "--no-remote", "--profile", profile, "--window-size", "960,720", "http://127.0.0.1:%d/" % server.server_port], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    began = time.time()
    if not over.wait(90):
        wrong.append("nothing after %d seconds" % (time.time() - began))
finally:
    browser.terminate()
    browser.wait(10)
    if not os.environ.get("PROFILE"):
        shutil.rmtree(profile, True)
print("FAILED: " + wrong[0][:300] if wrong else "Everything went well")
sys.exit(bool(wrong))

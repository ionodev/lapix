"""The frame editor's picture of a frame beside the one that the game draws, in a hidden Firefox: python3 light_in_browser.py [FOLDER_FOR_PICTURES]"""
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]
place = tempfile.mkdtemp(prefix="lapix-light")
os.environ["XDG_CONFIG_HOME"], os.environ["XDG_CACHE_HOME"] = os.path.join(place, "config"), os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))
from PIL import Image, ImageChops, ImageStat  # noqa: E402
from firefox import Browser  # noqa: E402
from lapix import editor, frame3d, project, starter  # noqa: E402


def block(path, size, low, high):
    """A box whose corners are darker below than above, as if light was painted on them."""
    half, corners, faces = size / 2, [], []
    for axis in range(3):
        for sign in (-1, 1):
            normal = [0, 0, 0]
            normal[axis] = sign
            a, b = [n for n in range(3) if n != axis]
            first = len(corners)
            for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                spot = [0, 0, 0]
                spot[axis], spot[a], spot[b] = sign * half, u * half, v * half
                corners.append((spot, normal, (u / 2 + .5, v / 2 + .5), high if spot[1] > 0 else low))
            faces += [(first, first + 1, first + 2), (first, first + 2, first + 3)] if (sign > 0) == (axis == 1) else [(first, first + 2, first + 1), (first, first + 3, first + 2)]
    names = ["property float " + n for n in ("x", "y", "z", "nx", "ny", "nz", "u", "v")] + ["property uchar " + n for n in ("red", "green", "blue", "alpha")]
    head = "\n".join(["ply", "format binary_little_endian 1.0", "element vertex %d" % len(corners), *names, "element face %d" % len(faces), "property list uchar int vertex_indices", "end_header", ""])
    with open(path, "wb") as file:                              # In the file z goes up
        file.write(head.encode() + b"".join(struct.pack("<8f4B", x, z, y, a, c, b, *uv, *tone, 255) for (x, y, z), (a, b, c), uv, tone in corners) + b"".join(struct.pack("<B3i", 3, *f) for f in faces))


def main(pictures):
    os.makedirs(pictures, exist_ok=True)
    folder = os.path.join(place, "light")
    starter.make(folder, events=True)
    block(os.path.join(folder, "painted.ply"), 12, (40, 30, 60), (150, 120, 90))
    Image.new("RGB", (8, 8), (230, 230, 230)).save(os.path.join(folder, "pale.png"))
    level = json.loads(json.dumps(starter.LEVEL))
    level["world"]["fog"] = None
    level["materials"].update(pale={"picture": "pale.png"}, own={"picture": "pale.png", "lit": False}, both={"colour": [90, 160, 220], "lit": False})
    for n, material in enumerate(("pale", "own", "both", "wood")):
        level["objects"]["Block %d" % n] = {"kind": "model", "file": "painted.ply", "material": material}
        level["things"].append({"object": "Block %d" % n, "at": [-33 + 17 * n, 8, 5], "turned": [0, 30, 0]})
    level["objects"]["Spot"] = {"kind": "light", "colour": [120, 200, 255], "reach": 90, "cone": 50}
    level["things"].append({"object": "Spot", "at": [45, 40, 15]})
    frame3d.save(os.path.join(folder, "levels", "start.frame3d"), level) if hasattr(frame3d, "save") else open(os.path.join(folder, "levels", "start.frame3d"), "w").write(frame3d.text(level))
    whole = project.load(os.path.join(folder, "game.lapix"))
    whole["events"], whole["frames"][0]["events"] = [], []
    with open(os.path.join(folder, "game.lapix"), "w", encoding="utf-8") as file:
        file.write(project.text(whole))
    shots = os.path.join(place, "game")
    os.makedirs(shots)
    play = os.path.join(place, "look_play.py")
    with open(play, "w") as file:
        file.write("import shutil\nwait(0.5); shutil.copy(picture('game'), %r)\n" % os.path.join(shots, "game.png"))
    told = subprocess.run([sys.executable, "-B", os.path.join(HERE, "..", "bin", "lapix"), "play", os.path.join(folder, "game.py"), play], capture_output=True, text=True, env={**os.environ, "SDL_AUDIODRIVER": "dummy"})
    assert told.returncode == 0, told.stdout[-600:] + told.stderr[-900:]
    game = Image.open(os.path.join(shots, "game.png")).convert("RGB").resize((320, 180), Image.BOX)
    browser = Browser()
    server, address = editor.serve(folder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        browser.do("WebDriver:Navigate", url=address + "?k=" + server.editor.key)
        browser.until("window.shell && document.querySelector('.leaf')")
        browser.run("shell.open_file('levels/start.frame3d')")
        small = server.editor._small("levels/start.frame3d")
        seen, since = None, 0
        for _ in range(60):                                     # Until its pictures and models are there, and it stays as it is
            browser.run("return new Promise(done => setTimeout(done, 250))")
            now = open(small, "rb").read() if os.path.exists(small) else None
            since = since + 1 if now and now == seen else 0
            seen = now
            if since > 12:
                break
        mine = Image.open(io.BytesIO(seen)).convert("RGB").resize((320, 180))
        both = Image.new("RGB", (640, 180))
        both.paste(game, (0, 0))
        both.paste(mine, (320, 0))
        both.save(os.path.join(pictures, "light.png"))
        apart = ImageChops.difference(game, mine)
        much = sum(ImageStat.Stat(apart).mean) / 3
        worst = max(ImageStat.Stat(apart.crop((x, y, x + 20, y + 20))).mean[c] for x in range(0, 320, 20) for y in range(0, 180, 20) for c in range(3))
        print("different by %.1f of 255, at most %.1f in a part of the picture" % (much, worst))
        assert much < 6 and worst < 30
        print("Everything went well")
    finally:
        browser.close()
        server.shutdown()
        shutil.rmtree(place, True)


main(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())

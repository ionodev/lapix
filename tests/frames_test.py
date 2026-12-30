"""The level files, the models and the editor's server: python3 frames_test.py"""
import array
import json
import os
import shutil
import struct
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lapix import Game, editor, frame3d, models, shapes, solids  # noqa: E402
from PIL import Image  # noqa: E402


def every_kind():
    """A 3D frame with one of everything."""
    data = {"materials": {"red": {"colour": [200, 40, 40]}, "wall": {"picture": "wall.png", "blend": "cutout"}}, "objects": {}, "things": []}
    for n, kind in enumerate(frame3d.KINDS):
        thing = {"kind": kind}
        if kind == "model":
            thing["file"] = "house.obj"
        if kind == "terrain":
            thing.update(file="wall.png", detail=8)
        if kind in frame3d.PAINTED:
            thing["material"] = "red" if n % 2 else "wall"
        if kind in frame3d.SOLID:
            thing["solid"] = "still" if n % 3 else "moves"
        data["objects"]["My " + kind] = thing
        data["things"].append({"object": "My " + kind, "at": [n * 20, 0, 0]})
    data["things"].append({"object": "My box", "at": [0, 50, 0], "turned": [0, 90, 0], "scale": [2, 1, 1]})
    return frame3d.complete(data)


class Frames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.folder)
        Image.new("RGB", (16, 16), (200, 100, 50)).save(os.path.join(cls.folder, "wall.png"))
        with open(os.path.join(cls.folder, "house.obj"), "w") as file:
            file.write("v 0 0 0\nv 10 0 0\nv 0 10 0\nvt 0 0\nvn 0 0 1\nf 1/1/1 2/1/1 3/1/1\n")

    def save(self, name, text):
        with open(os.path.join(self.folder, name), "w") as file:
            file.write(text)

    def test_merging(self):
        base = {"materials": {"red": {}}, "objects": {"Tree": {"kind": "box", "material": "red"}, "Car": {"kind": "box"}},
                "things": [{"id": n, "object": "Tree", "at": [k, 0, 0], "light": [1, 1, 1]} for k, n in enumerate("abcde")]}
        mine, theirs = json.loads(json.dumps(base)), json.loads(json.dumps(base))
        mine["things"][0]["at"] = [50, 0, 0]                                                   # Only I moved a
        mine["things"][1]["at"], theirs["things"][1]["at"] = [60, 0, 0], [70, 0, 0]            # Both moved b
        mine["things"][2]["turned"], theirs["things"][2]["at"] = [0, 90, 0], [80, 0, 0]        # One turned c, the other moved it
        del mine["things"][3]                                                                  # I removed d
        mine["things"].append({"id": "mine", "object": "Car"})
        del theirs["things"][4], theirs["objects"]["Car"]                                      # They removed e, and an object that I use
        theirs["things"][0]["light"] = [.5, .5, .5]
        theirs["things"].append({"id": "new", "object": "Tree"})
        made, replaced = frame3d.merge(base, mine, theirs)
        things = {thing["id"]: thing for thing in made["things"]}
        self.assertEqual(sorted(things), ["a", "b", "c", "mine", "new"])
        self.assertEqual((things["a"]["at"], things["a"]["light"]), ([50, 0, 0], [.5, .5, .5]))
        self.assertEqual(things["b"]["at"], [70, 0, 0])
        self.assertEqual((things["c"]["at"], things["c"]["turned"]), ([80, 0, 0], [0, 90, 0]))
        self.assertIn("Car", made["objects"])
        self.assertEqual(replaced, [{"what": "things", "name": "b", "setting": "at", "yours": [60, 0, 0], "now": [70, 0, 0]}])
        self.assertEqual(frame3d.merge(base, base, theirs), (frame3d.complete(theirs), []))
        self.assertEqual(frame3d.complete(json.loads(frame3d.text(made))), made)

    def test_a_file_keeps_everything(self):
        data = every_kind()
        self.assertEqual(frame3d.complete(json.loads(frame3d.text(data))), data)

    def test_mistakes_are_explained(self):
        for broken in ({"objects": {"A": {"kind": "bax"}}}, {"objects": {"A": {"kind": "box", "material": "none"}}}, {"things": [{"object": "A"}]}):
            with self.assertRaises(ValueError):
                frame3d.complete(broken)

    def test_it_becomes_a_world(self):
        self.save("all.frame3d", frame3d.text(every_kind()))
        game = Game("Test", folder=self.folder)
        world = game.open_frame("all.frame3d")
        self.assertEqual(game.frames[0].name, "all")
        self.assertEqual(world["My box"].places, [(0, 0, 0), (0, 50, 0)])
        self.assertIn("My marker", [o.name for o in game.frame.objects])
        self.assertIn(frame3d.SOLID_NAME, [thing.name for thing in world.solid])
        needed = game._needed_files()
        self.assertTrue({"all.solid", "house.obj.ply"} <= set(needed))
        world.add_python("Rules", "import lapix")
        things = {one["name"] for one in json.loads(game.pack())["things"]}
        self.assertTrue({"My " + kind for kind in frame3d.KINDS} <= things, things)

    def test_solid_shapes_are_where_the_things_are(self):
        data = frame3d.complete({"objects": {"A": {"kind": "box", "size": [10, 20, 30], "solid": "still"}},
                                 "things": [{"object": "A", "at": [100, 5, 0], "turned": [0, 90, 0], "scale": [1, 2, 1]}]})
        numbers = array.array("f", solids.solid_file(frame3d._solid(data, self.folder)))
        corners = [numbers[n + k:n + k + 3] for n in range(0, len(numbers), 10) for k in (1, 4, 7)]
        for axis, (low, high) in enumerate(((85, 115), (-15, 25), (-5, 5))):
            self.assertAlmostEqual(min(c[axis] for c in corners), low, 3)
            self.assertAlmostEqual(max(c[axis] for c in corners), high, 3)
        self.assertEqual([numbers[n] for n in range(0, len(numbers), 10)].count(0), 2)      # Two triangles to stand on

    def test_models(self):
        """What the editor draws and the player bumps into: every surface faces outwards, also after another program wrote the file."""
        import numpy as np
        for kind, numbers in (("box", ()), ("sphere", (5, 24)), ("cylinder", (10, 20)), ("cone", (10, 20)), ("plane", (20, 30, 4, 2))):
            with open(models.shape(kind, *numbers), "rb") as file:
                head, corners = json.loads(file.readline()), np.frombuffer(file.read(), models.CORNER)
            self.assertEqual(sum(part["count"] for part in head["parts"]), len(corners))
            a, b, c = np.moveaxis(corners["place"].reshape(-1, 3, 3).astype(float), 1, 0)
            out = (np.cross(b - a, c - a) * corners["normal"].reshape(-1, 3, 3).mean(1)).sum(1)
            self.assertTrue((out > -1e-6).all(), kind)
        self.save("house4.obj", "v 0 0 0\nv 10 0 0\nv 10 10 0\nv 0 10 0\nf 1 2 3 4\n")
        self.assertEqual(models.about(models.triangles(os.path.join(self.folder, "house4.obj")))["parts"][0]["count"], 6)
        path = os.path.join(self.folder, "quad.ply")             # One surface with four corners
        data = shapes.sheet(1, 1, lambda r, c: ((c, 0, r), (0, 1, 0), (c, r)))
        whole = shapes.ply(data[0], data[1])
        with open(path, "wb") as file:
            file.write(whole[:len(whole) - 26].replace(b"element face 2", b"element face 1") + b"\x04" + np.array([0, 1, 3, 2], "<i4").tobytes())
        self.assertEqual(models.about(models.triangles(path))["parts"][0]["count"], 6)
        for name, text in (("bad.ply", "ply\nformat ascii 1.0\nend_header\n"), ("bad.b3d", "no"), ("bad.x", "")):
            self.save(name, text)
            self.assertRaises(ValueError, models.triangles, os.path.join(self.folder, name))

    def test_drawing_through_the_server(self):
        import base64
        edit = editor.Editor(self.folder)
        edit.do_new("pictures/stone.png", (16, 12))
        got = edit.get_pictures("pictures/stone.png")
        self.assertEqual(list(got["size"]), [16, 12])
        pixels = bytes([200, 100, 50, 7]) * 6
        self.assertTrue(edit.do_save("pictures/stone.png", None, got["changed"], [3, 2, base64.b64encode(pixels).decode()])["changed"])
        self.assertEqual(edit.do_pixels("pictures/stone.png"), b"3 2\n" + pixels)
        for bad in (lambda: edit.do_pixels("../x.png"), lambda: edit.do_new("pictures/stone.png"), lambda: edit.do_save("game.py", None, None, [1, 1, ""])):
            with self.assertRaises((ValueError, PermissionError, FileExistsError)):
                bad()

    def test_the_server_only_answers_its_own_pages(self):
        server, address = editor.serve(self.folder)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def ask(path, body=None, **headers):
            request = urllib.request.Request(address + path, json.dumps(body).encode() if body is not None else None, headers)
            try:
                with urllib.request.urlopen(request) as answer:
                    return answer.status, answer.read()
            except urllib.error.HTTPError as problem:
                return problem.code, problem.read()
        key = {"X-Key": server.editor.key}
        self.assertEqual(ask("api/files")[0], 403)
        self.assertEqual(ask("api/files", Host="evil.example", **key)[0], 403)
        self.assertEqual(ask("api/save", {"file": "x.frame3d", "data": {}})[0], 403)
        self.assertEqual(ask("api/new", {"file": "../x.frame3d"}, **key)[0], 400)
        self.assertEqual(ask("picture?path=../../etc/passwd&k=" + server.editor.key)[0], 404)
        self.assertEqual(ask("static/../__init__.py")[0], 404)
        self.assertEqual(ask("api/new", {"file": "levels/new.frame3d"}, **key)[0], 200)
        frame = json.loads(ask("api/frame?file=levels/new.frame3d", **key)[1])
        frame["data"]["things"].append({"object": "Floor", "at": [1, 2, 3]})
        self.assertIn("changed", json.loads(ask("api/save", {"file": "levels/new.frame3d", "data": frame["data"], "changed": frame["changed"]}, **key)[1]))
        self.assertEqual(len(frame3d.load(os.path.join(self.folder, "levels/new.frame3d"))["things"]), 3)
        old = json.loads(ask("api/save", {"file": "levels/new.frame3d", "data": frame["data"], "changed": "1"}, **key)[1])
        self.assertTrue(old["conflict"])
        head = ask("api/shape", {"thing": {"kind": "sphere", "radius": 7}}, **key)[1].split(b"\n", 1)[0]
        self.assertAlmostEqual(json.loads(head)["box"][4], 7, 2)


class OwnLook(unittest.TestCase):
    def test_models_without_a_material(self):
        """They can be seen in the game: with the picture that the file names, or only with their colours."""
        with tempfile.TemporaryDirectory() as folder, open(os.path.join(os.path.dirname(__file__), "..", "examples", "people", "models", "woman.b3d"), "rb") as file:
            data, chunk = file.read(), b"skin.png\0" + struct.pack("<2i5f", 1, 2, 0, 0, 1, 1, 0)
            chunk = b"TEXS" + struct.pack("<i", len(chunk)) + chunk
            for name, more in ("plain", b""), ("dressed", chunk):
                with open(os.path.join(folder, name + ".b3d"), "wb") as made:
                    made.write(data[:4] + struct.pack("<i", struct.unpack("<i", data[4:8])[0] + len(more)) + data[8:12] + more + data[12:])
            Image.new("RGB", (8, 8), (200, 30, 30)).save(os.path.join(folder, "skin.png"))
            level = {"objects": {name: {"kind": "model", "file": name + ".b3d", "animated": True} for name in ("plain", "dressed")}, "things": [{"object": name, "at": [0, 0, 0]} for name in ("plain", "dressed")]}
            with open(os.path.join(folder, "one.frame3d"), "w") as made:
                made.write(frame3d.text(frame3d.complete(level)))
            game = Game("Looks", folder=folder)
            world = game.open_frame("one.frame3d")
            looks = {name: world.materials[world[name].how["material"]] for name in ("plain", "dressed")}
            self.assertIsNone(looks["plain"]["picture"])
            self.assertTrue(looks["dressed"]["picture"].endswith("skin.png"))
            game.write(os.path.join(folder, "finished"))
            self.assertTrue(os.path.isfile(os.path.join(folder, "finished", "skin.png")), "the finished game brings it along")

if __name__ == "__main__":
    unittest.main()

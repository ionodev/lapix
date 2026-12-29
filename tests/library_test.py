"""The place for assets, without going online: python3 tests/library_test.py"""
import io
import json
import os
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lapix import library as lib

JPG, asked = b"\xff\xd8 not a real one", []
packed = io.BytesIO()
with zipfile.ZipFile(packed, "w") as file:
    file.writestr("Bricks01_1K-JPG_NormalGL.jpg", b"normal"), file.writestr("Bricks01_1K-JPG_Color.jpg", b"colour")
C = "https://commons.wikimedia.org/wiki/File:"
WEB = {C + "Red_lantern.jpg": b'<a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>', C + "Mine.jpg": b"All rights reserved", "https://up/Red lantern.JPG": JPG, "https://ambientcg.com/get?file=Bricks01_1K-JPG.zip": packed.getvalue(),
       "https://freesound.org/people/a/sounds/1/": b"licence: http://creativecommons.org/publicdomain/zero/1.0/", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/old_wall/old_wall_diff_1k.jpg": JPG}


def fetch(address, most=0):
    asked.append(address)
    if "w/api.php" in address and "generator" in address:
        page = lambda n, title, licence, wide=2000: {"index": n, "title": "File:" + title, "imageinfo": [{"descriptionurl": C + title.replace(" ", "_"), "url": "https://up/" + title, "thumburl": "https://up/small", "width": wide, "height": 900, "extmetadata": {"LicenseShortName": {"value": licence}}}]}
        return json.dumps({"query": {"pages": {"1": page(2, "Red lantern.JPG", "CC0"), "2": page(1, "Mine.jpg", "CC BY 4.0"), "3": page(3, "Tiny.jpg", "CC0", 90)}}}).encode()
    if "api.polyhaven.com" in address:
        return json.dumps({"old_wall": {"name": "Old Wall", "tags": ["red", "lantern"]}, "grass": {"name": "Grass", "tags": []}}).encode()
    return WEB[address]


lib.fetch = fetch
WEB[C + "Red_lantern.JPG"] = WEB.pop(C + "Red_lantern.jpg")


def refused(what, *words):
    try:
        what()
    except lib.Problem as problem:
        assert all(word in str(problem) for word in words), problem
    else:
        raise AssertionError("should have been refused: %s" % (words,))


with tempfile.TemporaryDirectory() as home:
    folder = os.path.join(home, "assets"); assert lib.place(home) == folder
    found, problems = lib.find("red lantern", folder); assert [f["title"] for f in found] == ["Red lantern.JPG", "Old Wall"] and not problems, found
    assert lib.get("1", folder) == "red_lantern.jpg" and lib.place(home) == folder and lib.listed(folder) == {"red_lantern.jpg": (C + "Red_lantern.JPG", "CC0, stated on the page")}
    assert lib.get("1", folder) == "red_lantern.jpg" and len(lib.listed(folder)) == 1, "the same again changes nothing"
    assert lib.get("2", folder, "walls/Old one") == "walls/old_one.jpg" and lib.get("https://ambientcg.com/a/Bricks01", folder) == "bricks01_1k_jpg_color.jpg"
    assert open(os.path.join(folder, "bricks01_1k_jpg_color.jpg"), "rb").read() == b"colour"
    asked.clear(); refused(lambda: lib.keep(b"", "", "", "", folder) if False else lib.licence_of(C + "Mine.jpg"), "CC0"); assert asked == [C + "Mine.jpg"], "looked up before anything is fetched"
    refused(lambda: lib.get("9", folder), "no number 9"), refused(lambda: lib.get("https://example.com/x.jpg", folder), "add FILE PAGE"), refused(lambda: lib.a_name(None, "https://x/run.sh"), "isn't a picture"), refused(lambda: lib.keep(b"other", "red_lantern.jpg", "p", "CC0", folder), "another")
    assert lib.a_name("../../../etc/passwd", "https://x/a.png") == "etc/passwd.png" and lib.a_name(None, "https://x/%2e%2e%2fa b.PNG") == "a_b.png"
    sound = os.path.join(home, "Wok 1.wav"); open(sound, "wb").write(b"RIFF"); assert lib.add(sound, "https://freesound.org/people/a/sounds/1/", folder) == "wok_1.wav"
    assert lib.check(folder) == []
    open(os.path.join(folder, "from_somewhere.png"), "wb").write(b"x"); os.remove(os.path.join(folder, "wok_1.wav")); lib.write_down(folder, "red_lantern.jpg", "https://x/y", "CC BY-NC 4.0")
    told = lib.check(folder); assert len(told) == 3 and "nobody wrote down" in told[0] and "gone" in told[1] and "CC BY-NC" in told[2], told
    lib.write_down(folder, "clean.jpg", "walls/old_one.jpg without its poster", "CC0"); assert lib.listed(folder)["clean.jpg"][0] == "https://polyhaven.com/a/old_wall"
    text = lib.credits(folder, "My game"); assert "\n  walls/old_one.jpg: https://polyhaven.com/a/old_wall (CC0)" in text and "Freesound" in text, text
print("OK")

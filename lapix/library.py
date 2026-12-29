"""One place for assets: finds free pictures, models and sounds, fetches them, and writes down by itself where each is from and under which licence.

    lapix assets find WORDS        free pictures on Wikimedia Commons and textures of Poly Haven: a numbered list, and found.jpg with previews
    lapix assets get 3 [NAME]      number 3 of that list. Also the address of a page there, or of ambientCG
    lapix assets add FILE PAGE [NAME]   a file that you downloaded yourself, as from Freesound, and the page where it is from
    lapix assets check [FOLDER]    what has no source, what is written down but gone, and licences that need a look
    lapix assets credits           credits.txt for the finished game

Everything goes into the folder assets, with its list SOURCES.md, or into the folder with a SOURCES.md that is nearest. Only CC0 is fetched:
free for everything, also for games that are sold, and nobody has to be named. The page of the file itself has to say so. That is looked up each time.
A licence covers the photo, not brands, faces and number plates in it: look at each picture before you use it."""
import html
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request

LIST, FOUND, MOST = "SOURCES.md", ".found.json", 60 << 20
HEAD = "# Where everything is from\n\n| File | From | Licence |\n|---|---|---|\n"
KINDS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".gif", ".bmp", ".hdr", ".exr", ".glb", ".gltf", ".obj", ".fbx", ".blend", ".ply", ".wav", ".ogg", ".mp3", ".flac", ".ttf", ".otf", ".zip"}
ZERO = "creativecommons.org/publicdomain/zero"
SITES = {"polyhaven.com": "https://polyhaven.com/license", "ambientcg.com": "https://docs.ambientcg.com/license"}     # Everything there is CC0
NAMES = {"commons.wikimedia.org": "Wikimedia Commons", "polyhaven.com": "Poly Haven", "ambientcg.com": "ambientCG", "freesound.org": "Freesound"}


class Problem(Exception):
    """Something the person can do something about."""


def fetch(address, most=MOST):
    """The only function that goes online."""
    if not address.startswith("https://"):
        raise Problem("only https addresses: " + address)
    with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "lapix-assets/1.0"}), timeout=60) as answer:
        data = answer.read(most + 1)
    if len(data) > most:
        raise Problem("%s is larger than %d MB" % (address, most >> 20))
    return data


# -- The list
def place(start="."):
    """The folder with the assets: here or further up the one with a SOURCES.md, or else a new one called assets."""
    here = os.path.abspath(start)
    for folder in (here, os.path.join(here, "assets"), os.path.join(here, "textures")):
        if os.path.exists(os.path.join(folder, LIST)):
            return folder
    return os.path.join(here, "assets")


def listed(folder):
    """{file: (page, licence)}"""
    path, out = os.path.join(folder, LIST), {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as file:
            for line in file:
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                link = re.search(r"https?://[^\s)>\]]+", cells[1]) if len(cells) >= 3 else None
                if link:
                    out[cells[0].strip("`")] = link[0], cells[2]
                elif len(cells) >= 3:                       # Made from another one of the list: "wall.jpg without its poster"
                    first = next((name for name in out if re.search(r"(?<![\w/])" + re.escape(name) + r"(?!\w)", cells[1])), None)
                    if first:
                        out[cells[0].strip("`")] = out[first][0], cells[2]
    return out


def write_down(folder, name, page, licence):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, LIST)
    text = open(path, encoding="utf-8").read() if os.path.exists(path) else HEAD
    lines = [line for line in text.rstrip("\n").split("\n") if not line.startswith("| %s |" % name)]
    with open(path + ".new", "w", encoding="utf-8") as file:
        file.write("\n".join(lines + ["| %s | %s | %s |" % (name, page.replace("|", "%7C"), licence)]) + "\n")
    os.replace(path + ".new", path)


# -- Licences
def licence_of(page):
    """What the page itself says. Raises a Problem if that isn't CC0."""
    host = (urllib.parse.urlsplit(page).hostname or "").removeprefix("www.")
    if host in SITES:
        return "CC0, " + SITES[host]
    text = fetch(page, 8 << 20).decode("utf-8", "replace")
    if ZERO not in text:
        raise Problem("%s doesn't say that it is CC0. Look for another one, or ask its author" % page)
    return "CC0, stated on the page"


# -- Finding
def on_commons(words, count=24):
    asked = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 50, "gsrsearch": 'incategory:"CC-Zero" filetype:bitmap ' + words, "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": 330})
    told = json.loads(fetch("https://commons.wikimedia.org/w/api.php?" + asked))
    if "error" in told:
        raise Problem("Wikimedia Commons is busy: try again in a minute")
    out = []
    for page in sorted(told.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        about = page["imageinfo"][0]
        if about["extmetadata"].get("LicenseShortName", {}).get("value") == "CC0" and about["width"] >= 700:
            out.append(dict(title=page["title"].removeprefix("File:"), page=about["descriptionurl"], file=about["url"], small=about["thumburl"], size=[about["width"], about["height"]]))
    return out[:count]


def on_poly_haven(words, count=12):
    asked = words.lower().split()
    out = []
    for key, about in json.loads(fetch("https://api.polyhaven.com/assets?type=textures")).items():
        known = " ".join([key.replace("_", " "), about.get("name", ""), *about.get("tags", []), *about.get("categories", [])]).lower()
        hits = sum(word in known for word in asked)
        if hits == len(asked):
            out.append(dict(title=about.get("name", key), page="https://polyhaven.com/a/" + key, file="https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/%s/%s_diff_1k.jpg" % (key, key), small="https://cdn.polyhaven.com/asset_img/thumbs/%s.png?width=330" % key, size=[1024, 1024]))
    return out[:count]


def find(words, folder):
    found, problems = [], []
    for name, search in (("Wikimedia Commons", on_commons), ("Poly Haven", on_poly_haven)):
        try:
            found += search(words)
        except (OSError, Problem, KeyError, ValueError) as problem:
            problems.append("%s: %s" % (name, problem))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, FOUND), "w", encoding="utf-8") as file:
        json.dump(found, file, ensure_ascii=False)
    return found, problems


def previews(found, path):
    """All that was found on one sheet, with its numbers. Needs Pillow."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return False
    wide = 5
    sheet = Image.new("RGB", (wide * 250, 200 * ((len(found) + wide - 1) // wide)), (24, 24, 28))
    for n, one in enumerate(found):
        x, y = n % wide * 250, n // wide * 200
        try:
            image = Image.open(io.BytesIO(fetch(one["small"], 6 << 20))).convert("RGB")
            image.thumbnail((246, 180))
            sheet.paste(image, (x, y + 16))
        except (OSError, Problem, ValueError):
            pass
        ImageDraw.Draw(sheet).text((x + 2, y + 2), "%d  %d x %d" % (n + 1, *one["size"]), (255, 220, 120))
    sheet.save(path, quality=85)
    return True


# -- Getting
def a_name(wanted, address):
    """A plain file name: nothing that leads to another folder."""
    ending = os.path.splitext(urllib.parse.urlsplit(address).path)[1].lower()
    stem = wanted or os.path.splitext(os.path.basename(urllib.parse.unquote(urllib.parse.urlsplit(address).path)))[0]
    folder, stem = ([*stem.replace("\\", "/").split("/")[-2:-1], ""][0], stem.replace("\\", "/").split("/")[-1])
    clean = lambda text: re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:60]
    if os.path.splitext(stem)[1].lower() == ending:
        stem = stem[:-len(ending)]
    name = clean(stem) or "asset"
    if ending not in KINDS:
        raise Problem("%s isn't a picture, model, sound or font" % address)
    return ("%s/" % clean(folder) if wanted and clean(folder) else "") + name + ending


def look_up(what, folder):
    """{page, file, title} for a number of the last search, or for the address of a page."""
    if re.fullmatch(r"\d+", what):
        path = os.path.join(folder, FOUND)
        found = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []
        if not 1 <= int(what) <= len(found):
            raise Problem("the last search has no number %s: lapix assets find WORDS" % what)
        return found[int(what) - 1]
    host = (urllib.parse.urlsplit(what).hostname or "").removeprefix("www.")
    if host == "commons.wikimedia.org" and "File:" in what:
        title = urllib.parse.unquote(what.split("/wiki/")[-1].split("?")[0])
        asked = urllib.parse.urlencode({"action": "query", "format": "json", "titles": title, "prop": "imageinfo", "iiprop": "url|size"})
        about = next(iter(json.loads(fetch("https://commons.wikimedia.org/w/api.php?" + asked))["query"]["pages"].values()))["imageinfo"][0]
        return dict(title=title.removeprefix("File:"), page=about["descriptionurl"], file=about["url"], size=[about["width"], about["height"]])
    if host == "polyhaven.com" and re.search(r"/a/([\w-]+)", what):
        key = re.search(r"/a/([\w-]+)", what)[1]
        return dict(title=key, page="https://polyhaven.com/a/" + key, file="https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/%s/%s_diff_1k.jpg" % (key, key), size=[1024, 1024])
    if host == "ambientcg.com" and re.search(r"(?:id=|/a/)([A-Za-z0-9_]+)", what):
        key = re.search(r"(?:id=|/a/)([A-Za-z0-9_]+)", what)[1]
        return dict(title=key, page="https://ambientcg.com/a/" + key, file="https://ambientcg.com/get?file=%s_1K-JPG.zip" % key, size=[1024, 1024], zipped="Color")
    raise Problem("give a number of the last search, or a page of Wikimedia Commons, Poly Haven or ambientCG. Files from elsewhere: lapix assets add FILE PAGE")


def get(what, folder, wanted=None):
    one = look_up(what, folder)
    licence = licence_of(one["page"])                       # Before anything is fetched
    data, address = fetch(one["file"]), one["file"]
    if one.get("zipped"):
        import zipfile
        with zipfile.ZipFile(io.BytesIO(data)) as packed:
            inside = next((n for n in packed.namelist() if one["zipped"] in n), None)
            if not inside or packed.getinfo(inside).file_size > MOST:
                raise Problem("there is no colour picture in " + address)
            data, address = packed.read(inside), "https://ambientcg.com/" + os.path.basename(inside)
    return keep(data, a_name(wanted, address), one["page"], licence, folder)


def keep(data, name, page, licence, folder):
    path = os.path.join(folder, *name.split("/"))
    if os.path.exists(path):
        with open(path, "rb") as file:
            if file.read() != data:
                raise Problem("there is another %s already: give a name of its own" % name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as file:
        file.write(data)
    write_down(folder, name, page, licence)
    return name


def add(path, page, folder, wanted=None):
    if not os.path.isfile(path):
        raise Problem("there is no file " + path)
    if os.path.getsize(path) > MOST:
        raise Problem("%s is larger than %d MB" % (path, MOST >> 20))
    name, licence = a_name(wanted or os.path.basename(path), "https://x/" + os.path.basename(path)), licence_of(page)
    with open(path, "rb") as file:
        return keep(file.read(), name, page, licence, folder)


# -- Looking after them
def check(folder):
    """[what needs a look]"""
    known, there, out = listed(folder), set(), []
    for here, folders, files in os.walk(folder):
        folders[:] = [one for one in folders if not one.startswith(".")]
        there |= {os.path.relpath(os.path.join(here, one), folder).replace(os.sep, "/") for one in files if os.path.splitext(one)[1].lower() in KINDS and one != "found.jpg"}
    out += ["%s: nobody wrote down where it is from" % name for name in sorted(there - known.keys())]
    out += ["%s: in the list, but the file is gone" % name for name in sorted(known.keys() - there)]
    out += ["%s: %s. Does that allow what you want to do with the game?" % (name, licence) for name, (_, licence) in sorted(known.items()) if not re.match(r"(?i)cc0|public domain|own work", licence)]
    return out


def credits(folder, title):
    by = {}
    for name, (page, licence) in listed(folder).items():
        host = (urllib.parse.urlsplit(page).hostname or "").removeprefix("www.")
        by.setdefault(NAMES.get(host, host), []).append("  %s: %s (%s)" % (name, page, licence.split(",")[0]))
    return "\n".join([title, "Made with Lapix. Thank you to everybody who gives away what they made.", "", *("\n".join([site, *sorted(lines), ""]) for site, lines in sorted(by.items()))])


def main(words):
    folder = place()
    try:
        if words[:1] == ["find"] and len(words) > 1:
            found, problems = find(" ".join(words[1:]), folder)
            for n, one in enumerate(found, 1):
                print("%3d  %-70s %5d x %-5d %s" % (n, html.unescape(one["title"])[:70], *one["size"], one["page"]))
            print(*problems, sep="\n", end="\n" * bool(problems))
            if found and previews(found, os.path.join(folder, "found.jpg")):
                print("Previews: %s\nThen: lapix assets get NUMBER [NAME]" % os.path.join(folder, "found.jpg"))
            return 0 if found else 1
        if words[:1] == ["get"] and len(words) in (2, 3):
            print("%s is in %s, and in its list" % (get(words[1], folder, *words[2:]), folder))
            return 0
        if words[:1] == ["add"] and len(words) in (3, 4):
            print("%s is in %s, and in its list" % (add(words[1], words[2], folder, *words[3:]), folder))
            return 0
        if words[:1] == ["check"] and len(words) <= 2:
            folder = os.path.abspath(words[1]) if len(words) == 2 else folder
            problems = check(folder)
            print(*problems or ["All %d are written down, and free to use" % len(listed(folder))], sep="\n")
            return bool(problems)
        if words == ["credits"]:
            with open("credits.txt", "w", encoding="utf-8") as file:
                file.write(credits(folder, os.path.basename(os.getcwd())))
            print("credits.txt names %d files. Take it along: game.add_files(\"credits.txt\")" % len(listed(folder)))
            return 0
    except (Problem, OSError) as problem:
        print("lapix:", problem, file=sys.stderr)
        return 1
    print(__doc__)
    return 2

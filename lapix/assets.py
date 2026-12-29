"""Files and pictures of a game, and the few pictures that the library makes itself."""
import ast
import io
import os

FOLDER = ""                                                 # The game's own folder, which Game sets


def find(path):
    """A file of the game: names count from the game's folder, or else from the current one."""
    if isinstance(path, (str, os.PathLike)) and FOLDER and not os.path.isabs(path) and os.path.exists(os.path.join(FOLDER, path)):
        return os.path.join(FOLDER, path)
    return path


def open_picture(picture):
    """picture: a file name or a PIL image."""
    from PIL import Image
    if isinstance(picture, Image.Image):
        return picture.convert("RGBA")
    with Image.open(find(picture)) as file:
        return file.convert("RGBA")


def png(rows):
    """The .png file of a picture from rows of dots."""
    from PIL import Image
    picture = Image.new("RGBA", (len(rows[0]), len(rows)))
    picture.putdata([dot for row in rows for dot in row])
    file = io.BytesIO()
    picture.save(file, "PNG")
    return file.getvalue()


def box(width, height, top=(40, 48, 112), bottom=(8, 8, 32), edge=((232, 216, 184), (136, 120, 104))):
    """The box behind words: shaded downwards in 5 bits with the console's dots, half see-through, with a thin border."""
    dots = (-4, 0, -3, 1), (2, -2, 3, -1), (-3, 1, -4, 0), (3, -1, 2, -2)
    rows = [[(*(max(0, min(255, int(a + (b - a) * y / height) + dots[y % 4][x % 4])) & 0xF8 for a, b in zip(top, bottom)), 160)
             for x in range(width)] for y in range(height)]
    for k, tone in enumerate(((16, 8, 16), edge[0], edge[1])):                 # A dark line, a light one, and its shade inside
        for x in range(k, width - k):
            rows[k][x] = rows[height - 1 - k][x] = *tone, 255
        for y in range(k, height - k):
            rows[y][k] = rows[y][width - 1 - k] = *tone, 255
    for x, y in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
        rows[y][x] = 0, 0, 0, 0
    return png(rows)


def landscape_grid(heights, detail):
    """Rows of heights from 0 to 1, from a picture or a function of x and z."""
    if not callable(heights):
        picture = open_picture(heights).convert("L").resize((detail + 1, detail + 1))
        heights = lambda x, z: picture.getpixel((round(x * detail), round((1 - z) * detail))) / 255
    steps = range(detail + 1)
    return [[min(max(heights(c / detail, r / detail), 0), 1) for c in steps] for r in steps]


def landscape(grid, width, depth, height, repeat):
    """The .obj file of a landscape. Its first line lets the rules know the heights. x is mirrored in the file."""
    last = len(grid) - 1
    place = lambda r, c: ((c / last - 0.5) * width, grid[r][c] * height, (r / last - 0.5) * depth)
    lines = ["# landscape %g %g %g %d %s" % (width, depth, height, last, "".join("%04x" % round(h * 65535) for row in grid for h in row))]
    corners = [(r, c) for r in range(last + 1) for c in range(last + 1)]
    lines += ["v %.4g %.6g %.4g" % (-x, y, z) for x, y, z in (place(*corner) for corner in corners)]
    lines += ["vt %.5g %.5g" % (c / last * repeat, r / last * repeat) for r, c in corners]
    for r, c in corners:                                                      # Which way the ground faces, for the light
        left, right, near, far = max(c - 1, 0), min(c + 1, last), max(r - 1, 0), min(r + 1, last)
        x = (grid[r][left] - grid[r][right]) * height * last / width / (right - left)
        z = (grid[near][c] - grid[far][c]) * height * last / depth / (far - near)
        size = (x * x + 1 + z * z) ** 0.5
        lines.append("vn %.4g %.4g %.4g" % (-x / size, 1 / size, z / size))
    for r in range(last):
        for c in range(last):
            a, b = r * (last + 1) + c + 1, (r + 1) * (last + 1) + c + 1
            for three in ((a, a + 1, b + 1), (a, b + 1, b)):
                lines.append("f " + " ".join("%d/%d/%d" % (n, n, n) for n in three))
    return "\n".join(lines) + "\n"


def origin(script, file):
    """(line, file) of the text in the game's own code that is this script, or None. file: the code that made the game."""
    try:
        with open(file, encoding="utf-8") as opened:
            tree = ast.parse(opened.read())
    except (OSError, SyntaxError, ValueError, TypeError):
        return None
    for node in ast.walk(tree):
        if script.strip() and isinstance(node, ast.Constant) and node.value == script:
            if node.end_lineno - node.lineno == script.count("\n"):         # Otherwise its lines aren't the file's
                inside = os.path.relpath(file, FOLDER or os.path.dirname(file))
                return node.lineno, (os.path.basename(file) if inside.startswith("..") else inside).replace("\\", "/")
    return None


def skybox(path):
    """The six pictures of a skybox, if this is the front one: sky_front.png beside sky_right.png, sky_back.png and so on. Otherwise the path itself."""
    start, end = os.path.splitext(path)
    if not start.lower().endswith("front"):
        return path
    sides = {}
    for name in ("front", "right", "back", "left", "up", "down"):
        word = name.upper() if start.endswith("FRONT") else name.capitalize() if start.endswith("Front") else name
        sides[name] = start[:-5] + word + end
    return sides if all(map(os.path.isfile, sides.values())) else path


def around(sides):
    """One picture all around from the six of a skybox: {"front": picture, "right": ..., "back": ..., "left": ..., "up": ..., "down": ...}"""
    import numpy as np
    from PIL import Image
    missing = {"front", "right", "back", "left", "up", "down"} ^ set(sides)
    if missing:
        raise ValueError("a skybox needs front, right, back, left, up and down, and nothing else: %s" % ", ".join(sorted(missing)))
    size = max(side.width for side in sides.values())
    wide, high = min(4096, size * 4), min(2048, size * 2)
    turn, tilt = np.meshgrid(((np.arange(wide) + 0.5) / wide - 0.5) * 2 * np.pi, (0.5 - (np.arange(high) + 0.5) / high) * np.pi)
    x, y, z = np.sin(turn) * np.cos(tilt), np.sin(tilt), np.cos(turn) * np.cos(tilt)
    made, far = np.zeros((high, wide, 4), np.uint8), np.maximum(np.maximum(abs(x), abs(y)), abs(z))
    # For each side: where it is, and what is to the right and down on it
    for name, (mine, across, down) in {"front": (z, x, -y), "back": (-z, -x, -y), "right": (x, -z, -y), "left": (-x, z, -y), "up": (y, x, z), "down": (-y, x, -z)}.items():
        dots, here = np.asarray(sides[name].convert("RGBA").resize((size, size), Image.LANCZOS)), mine >= far - 1e-9
        u, v = ((np.clip((part[here] / far[here] + 1) / 2 * size, 0, size - 1)).astype(int) for part in (across, down))
        made[here] = dots[v, u]
    return Image.fromarray(made)

"""What a player walks on and bumps into: everything solid in a 3D frame, exactly as it is placed, in one file."""
import json
import math
from array import array


def turning(pitch, yaw, roll):
    """The engine's rotation: three rows, one for where each axis of the thing ends up."""
    (cx, sx), (cy, sy), (cz, sz) = ((math.cos(math.radians(a)), math.sin(math.radians(a))) for a in (pitch, yaw, roll))
    return ((cy * cz, cy * sz, -sy),
            (sx * sy * cz - cx * sz, sx * sy * sz + cx * cz, sx * cy),
            (cx * sy * cz + sx * sz, cx * sy * sz - sx * cz, cx * cy))


def placed(corners, at=(0, 0, 0), turned=(0, 0, 0), scale=(1, 1, 1)):
    rows = turning(*turned)
    for x, y, z in corners:
        x, y, z = x * scale[0], y * scale[1], z * scale[2]
        yield tuple(at[n] + x * rows[0][n] + y * rows[1][n] + z * rows[2][n] for n in range(3))


# --- Triangles, as a flat list of corners. Seen from outside they go round clockwise ---

def box(width, height, depth):
    x, y, z = width / 2, height / 2, depth / 2
    made = []
    for a, b, c, d in (((-x, y, -z), (-x, y, z), (x, y, z), (x, y, -z)), ((-x, -y, z), (-x, -y, -z), (x, -y, -z), (x, -y, z)),
                       ((-x, -y, -z), (-x, y, -z), (x, y, -z), (x, -y, -z)), ((x, -y, z), (x, y, z), (-x, y, z), (-x, -y, z)),
                       ((-x, -y, z), (-x, y, z), (-x, y, -z), (-x, -y, -z)), ((x, -y, -z), (x, y, -z), (x, y, z), (x, -y, z))):
        made += [a, b, c, a, c, d]
    return made


def ground(width, depth):
    x, z = width / 2, depth / 2
    return [(-x, 0, -z), (-x, 0, z), (x, 0, z), (-x, 0, -z), (x, 0, z), (x, 0, -z)]


def cylinder(width, height, top=1.0, sides=16):
    """top: the upper end's width as a part of the lower one's, so 0 is a cone."""
    ring = [(math.sin(a) * width / 2, math.cos(a) * width / 2) for a in (2 * math.pi * n / sides for n in range(sides + 1))]
    made = []
    for (x1, z1), (x2, z2) in zip(ring, ring[1:]):
        low1, low2, high1, high2 = (x1, 0, z1), (x2, 0, z2), (x1 * top, height, z1 * top), (x2 * top, height, z2 * top)
        made += [low2, low1, high1, (0, 0, 0), low1, low2]
        if top:
            made += [low2, high1, high2, (0, height, 0), high2, high1]
    # The last lines go round the other way: turn every triangle that faces the middle
    return outwards(made, (0, height / 2, 0))


def sphere(radius, sides=16):
    at = lambda up, around: (radius * math.sin(up) * math.sin(around), radius * math.cos(up), radius * math.sin(up) * math.cos(around))
    made = []
    for r in range(sides // 2):
        for c in range(sides):
            (u1, u2), (a1, a2) = ((n * math.pi * 2 / sides for n in pair) for pair in ((r, r + 1), (c, c + 1)))
            made += [at(u1, a1), at(u2, a1), at(u2, a2), at(u1, a1), at(u2, a2), at(u1, a2)]
    return outwards(made, (0, 0, 0))


def normal(a, b, c):
    """Which way a triangle faces, as long as twice its area."""
    u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
    return u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]


def outwards(corners, middle):
    made = []
    for n in range(0, len(corners), 3):
        a, b, c = corners[n:n + 3]
        out = [(p + q + r) / 3 - m for p, q, r, m in zip(a, b, c, middle)]
        made += [a, b, c] if sum(p * q for p, q in zip(normal(a, b, c), out)) >= 0 else [a, c, b]
    return made


def landscape(grid, width, depth, height):
    last = len(grid) - 1
    at = lambda r, c: ((c / last - .5) * width, grid[r][c] * height, (r / last - .5) * depth)
    made = []
    for r in range(last):
        for c in range(last):
            made += [at(r, c), at(r + 1, c), at(r + 1, c + 1), at(r, c), at(r + 1, c + 1), at(r, c + 1)]
    return made


def model(path):
    """The corners of a model, from the file that models.py made."""
    with open(path, "rb") as file:
        head = json.loads(file.readline())
        raw = file.read()
    numbers = memoryview(raw).cast("B")
    made = []
    for n in range(sum(part["count"] for part in head["parts"])):
        made.append(tuple(memoryview(numbers[n * 36:n * 36 + 12]).cast("f")))
    return made


def solid_file(triangles):
    """The bytes of a .solid file: 10 numbers for each triangle, the kind (floor, wall, ceiling) and its corners."""
    numbers = array("f")
    for n in range(0, len(triangles) - 2, 3):
        corners = triangles[n:n + 3]
        x, y, z = normal(*corners)
        size = math.sqrt(x * x + y * y + z * z)
        if size < 1e-9:
            continue
        numbers.append(0 if y / size > .5 else 2 if y / size < -.5 else 1)
        for corner in corners:
            numbers.extend(corner)
    return numbers.tobytes()

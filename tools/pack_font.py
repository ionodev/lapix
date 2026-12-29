"""Packs a 12-pixel bitmap font for games: python3 tools/pack_font.py FONT.pcf lapix/fonts/pixel12.letters

The file: "PXF1", how many letters, their codes (2 bytes each, in order), widths (1 byte), and 14 rows of 16 dots (2 bytes each).
Western letters are made bolder, as console games drew them: one dot to the right, but never into a gap of one dot."""
import array
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

TOP, ROWS = 2, 14
RANGES = ((0x20, 0x24F), (0x370, 0x45F), (0x2010, 0x2040), (0x20AC, 0x20AC), (0x2103, 0x2122), (0x2190, 0x2199), (0x2200, 0x22FF), (0x2460, 0x2473),
          (0x2500, 0x266F), (0x3000, 0x30FF), (0x4E00, 0x9FFF), (0xFF00, 0xFFEF))
OWN = {0xE000: (4, [0] * 3 + [0xE000] * 9 + [0] * 2), 0xE001: (4, [0] * 10 + [0xE000] * 2 + [0] * 2)}        # A step of a bar, full and empty


def rows(font, code):
    image = Image.new("1", (16, 20))
    draw = ImageDraw.Draw(image)
    draw.fontmode = "1"
    draw.text((0, 0), chr(code), 1, font=font)
    return [sum(1 << (15 - x) for x in range(16) if image.getpixel((x, y + TOP))) for y in range(ROWS)]


def main(source, target):
    font = ImageFont.truetype(source, 12)
    missing, letters = rows(font, 0xE123), dict(OWN)
    for first, last in RANGES:
        for code in range(first, last + 1):
            dots, wide = rows(font, code), round(font.getlength(chr(code)))
            if dots == missing or not wide or not any(dots) and code not in (0x20, 0xA0, 0x3000):
                continue
            if code < 0x460 and code not in (0x20, 0xA0):
                dots, wide = [r | (r >> 1) & ~(r << 1) for r in dots], wide + 1
            letters[code] = min(wide, 16), dots
    codes = sorted(letters)
    with open(target, "wb") as file:
        file.write(b"PXF1" + struct.pack("<I", len(codes)) + array.array("H", codes).tobytes() + bytes(letters[c][0] for c in codes)
                   + b"".join(struct.pack("<%dH" % ROWS, *(d & 0xFFFF for d in letters[c][1])) for c in codes))
    print("%d letters" % len(codes))


main(*sys.argv[1:])

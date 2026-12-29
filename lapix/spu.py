"""The first PlayStation's sound chip, worked out number by number.

Source: psx-spx (https://psx-spx.consoledev.net/soundprocessingunitspu/).

- 24 voices, mixed at 44,100 Hz. All samples, and the reverb's own memory, fit into 512 KB
- Samples only in the chip's 4 bit format: 16 bytes for 28 numbers, with 5 filters
- Pitch by the chip's own 4 point curve, which makes everything a little soft
- Volume curves (attack, decay, sustain, release) for each voice
- One reverb for all voices, at 22,050 Hz, with one of Sony's settings

    spu = Spu("Hall")
    bell = spu.sample(numbers, rate=22050, loop=(start, end))
    spu.play(bell, at=0.5, note=60, volume=0.6, pan=-0.3, reverb=True, attack=0.01, decay=0.3, sustain=0.4, hold=1.0, release=0.5)
    spu.write("bells.wav", 8)"""
import numpy as np
import wave

RATE, MEMORY, FIRST = 44100, 512 * 1024, 0x1000             # The first 4 KB belong to the chip
FILTERS = ((0, 0), (60, 0), (115, -52), (98, -55), (122, -60))
CURVE = np.array([
    -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 5, 5,
    6, 7, 7, 8, 9, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 24, 25, 27, 28, 30, 32, 33, 35, 37, 39, 41, 44, 46, 48, 51,
    53, 56, 58, 61, 64, 67, 70, 73, 77, 80, 84, 87, 91, 95, 99, 103, 107, 111, 116, 120, 125, 130, 135, 140, 145, 150, 156, 161,
    167, 173, 179, 186, 192, 199, 205, 212, 219, 227, 234, 242, 250, 257, 266, 274, 283, 291, 300, 309, 319, 328, 338, 348, 358,
    369, 379, 390, 401, 412, 424, 436, 448, 460, 473, 485, 498, 512, 525, 539, 553, 567, 582, 597, 612, 627, 643, 659, 675, 692,
    708, 726, 743, 761, 779, 797, 816, 835, 854, 874, 894, 914, 935, 956, 977, 999, 1020, 1043, 1066, 1089, 1112, 1136, 1160,
    1184, 1209, 1234, 1260, 1286, 1312, 1339, 1366, 1394, 1422, 1450, 1479, 1508, 1537, 1567, 1598, 1628, 1660, 1691, 1723, 1756,
    1789, 1822, 1856, 1890, 1924, 1959, 1995, 2031, 2067, 2104, 2141, 2179, 2217, 2256, 2295, 2334, 2374, 2415, 2456, 2497, 2539,
    2582, 2624, 2668, 2712, 2756, 2801, 2846, 2892, 2938, 2985, 3032, 3079, 3128, 3176, 3225, 3275, 3325, 3376, 3427, 3479, 3531,
    3584, 3637, 3691, 3745, 3799, 3855, 3910, 3967, 4023, 4081, 4138, 4197, 4255, 4315, 4374, 4435, 4495, 4557, 4619, 4681, 4744,
    4807, 4871, 4935, 5000, 5065, 5131, 5197, 5264, 5332, 5399, 5468, 5536, 5606, 5676, 5746, 5817, 5888, 5959, 6032, 6104, 6177,
    6251, 6325, 6400, 6475, 6550, 6626, 6702, 6779, 6856, 6934, 7012, 7091, 7170, 7249, 7329, 7409, 7490, 7571, 7653, 7735, 7817,
    7900, 7983, 8066, 8150, 8234, 8319, 8404, 8489, 8575, 8661, 8748, 8834, 8922, 9009, 9097, 9185, 9273, 9362, 9451, 9541, 9630,
    9720, 9811, 9901, 9992, 10083, 10174, 10266, 10358, 10450, 10542, 10635, 10727, 10820, 10913, 11007, 11100, 11194, 11288,
    11382, 11476, 11571, 11665, 11760, 11855, 11950, 12045, 12140, 12236, 12331, 12427, 12522, 12618, 12714, 12809, 12905, 13001,
    13097, 13193, 13289, 13385, 13481, 13577, 13673, 13769, 13865, 13961, 14056, 14152, 14248, 14343, 14439, 14534, 14630, 14725,
    14820, 14915, 15010, 15104, 15199, 15293, 15387, 15481, 15575, 15669, 15762, 15855, 15948, 16041, 16133, 16226, 16317, 16409,
    16500, 16592, 16682, 16773, 16863, 16953, 17042, 17131, 17220, 17308, 17396, 17484, 17571, 17658, 17744, 17830, 17916, 18001,
    18086, 18170, 18254, 18337, 18420, 18502, 18584, 18665, 18746, 18826, 18905, 18985, 19063, 19141, 19219, 19295, 19372, 19447,
    19522, 19597, 19671, 19744, 19816, 19888, 19959, 20030, 20100, 20169, 20238, 20306, 20373, 20439, 20505, 20570, 20634, 20698,
    20760, 20822, 20884, 20944, 21004, 21063, 21121, 21178, 21235, 21290, 21345, 21399, 21452, 21505, 21556, 21607, 21657, 21706,
    21754, 21801, 21848, 21893, 21938, 21982, 22025, 22066, 22107, 22148, 22187, 22225, 22262, 22299, 22334, 22369, 22402, 22435,
    22467, 22498, 22527, 22556, 22584, 22611, 22637, 22662, 22686, 22709, 22731, 22752, 22772, 22791, 22809, 22826, 22842, 22857,
    22872, 22885, 22897, 22908, 22918, 22927, 22935, 22942, 22948, 22953, 22957, 22960, 22962, 22963])
RESAMPLE = np.zeros(39)
RESAMPLE[::2] = [-0x1, 0x2, -0xA, 0x23, -0x67, 0x10A, -0x268, 0x534, -0xB90, 0x2806, 0x2806, -0xB90, 0x534, -0x268, 0x10A, -0x67, 0x23, -0xA, 0x2, -0x1]
RESAMPLE[19] = 0x4000
RESAMPLE /= 0x8000
REVERBS = {                                                 # Memory, then the 32 registers from 1F801DC0h
    "Room": (0x26C0, "007D 005B 6D80 54B8 BED0 0000 0000 BA80 5800 5300 04D6 0333 03F0 0227 0374 01EF 0334 01B5 0000 0000 0000 0000 0000 0000 0000 0000 01B4 0136 00B8 005C 8000 8000"),
    "Studio": (0x4840, "00B1 007F 70F0 4FA8 BCE0 4510 BEF0 B4C0 5280 4EC0 0904 076B 0824 065F 07A2 0616 076C 05ED 05EC 042E 050F 0305 0462 02B7 042F 0265 0264 01B2 0100 0080 8000 8000"),
    "Hall": (0xADE0, "01A5 0139 6000 5000 4C00 B800 BC00 C000 6000 5C00 15BA 11BB 14C2 10BD 11BC 0DC1 11C0 0DC3 0DC0 09C1 0BC4 07C1 0A00 06CD 09C2 05C1 05C0 041A 0274 013A 8000 8000")}


def pack(numbers):
    """Into the chip's format and back out: (bytes used, what it plays). Tries every filter and size for each 28 numbers."""
    numbers = np.concatenate([numbers, np.zeros(-len(numbers) % 28)]).clip(-1, 1) * 30000
    out, old, older = np.zeros(len(numbers)), 0, 0
    for start in range(0, len(numbers), 28):
        best = None
        block = numbers[start:start + 28].astype(int).tolist()
        for f0, f1 in FILTERS if start else FILTERS[:1]:
            # How big the steps are decides the size worth trying
            a, b, most = old, older, 1
            for want in block:
                most, a, b = max(most, abs(want - ((a * f0 + b * f1 + 32) >> 6))), want, a
            guess = max(0, min(12, 12 - max(0, int(np.ceil(np.log2(most / 7.5))))))
            for shift in {guess, max(0, guess - 1), min(12, guess + 1)}:
                a, b, wrong, made, unit = old, older, 0, [], 1 << (12 - shift)
                for want in block:
                    soon = (a * f0 + b * f1 + 32) >> 6
                    step = max(-8, min(7, round((want - soon) / unit)))
                    value = max(-32768, min(32767, step * unit + soon))
                    wrong += (want - value) ** 2
                    made.append(value)
                    a, b = value, a
                if best is None or wrong < best[0]:
                    best = wrong, made
        out[start:start + 28] = best[1]
        old, older = best[1][-1], best[1][-2]
    return len(numbers) // 28 * 16, out


class Spu:
    def __init__(self, reverb="Hall", depth=0.35):
        self.reverb, self.depth, self.used, self.notes = reverb, depth, FIRST, []

    def sample(self, numbers, rate, base=60, loop=None):
        """base: the note it was made at. loop: where it goes on, in 28 numbers at a time, from there to the end."""
        size, played = pack(np.asarray(numbers, float))
        self.used += size + (0 if loop is not None else 16)
        if self.used + REVERBS[self.reverb][0] > MEMORY:
            raise RuntimeError("the samples and the reverb don't fit into 512 KB")
        return dict(numbers=played, rate=rate, base=base, loop=None if loop is None else int(round(loop / 28)) * 28)

    def play(self, sample, at, note=60, volume=0.5, pan=0.0, reverb=True, attack=0.002, decay=0.0, sustain=1.0, hold=None, release=0.05):
        """hold: seconds until it is let go; without it a sample plays to its end."""
        self.notes.append(dict(sample=sample, at=at, note=note, volume=volume, pan=pan, reverb=reverb, attack=attack, decay=decay, sustain=sustain, hold=hold, release=release))

    def _voice(self, n, length):
        s = n["sample"]
        pitch = min(0x4000, round(0x1000 * s["rate"] / RATE * 2 ** ((n["note"] - s["base"]) / 12)))
        data, count = s["numbers"], len(s["numbers"])
        long = (count << 12) // pitch if s["loop"] is None else length
        if n["hold"] is not None:
            long = min(long, int((n["hold"] + n["release"] * 1.2) * RATE))
        steps = np.arange(min(long, length)) * pitch
        where, i = steps >> 12, (steps >> 4) & 255

        def number(k):
            k = np.where((s["loop"] is not None) & (k >= count), (s["loop"] or 0) + (k - (s["loop"] or 0)) % max(1, count - (s["loop"] or 0)), k)
            return np.where((k >= 0) & (k < count), data[k.clip(0, count - 1)], 0)

        out = (CURVE[255 - i] * number(where - 3) + CURVE[511 - i] * number(where - 2) + CURVE[256 + i] * number(where - 1) + CURVE[i] * number(where)) / 32768
        t = np.arange(len(out)) / RATE
        level = np.minimum(1, t / max(n["attack"], 1e-4))
        after = t - n["attack"]
        if n["decay"]:
            level = np.where(after > 0, n["sustain"] + (1 - n["sustain"]) * np.exp(-after.clip(0) / n["decay"] * 3), level)
        if n["hold"] is not None:
            level = level * np.exp(-(t - n["hold"]).clip(0) / n["release"] * 4)
        level = np.floor(level * 0x7FFF) / 0x7FFF
        return out * level * n["volume"]

    def _room(self, left, right):
        """Sony's reverb. left and right at 22,050 Hz."""
        size, words = REVERBS[self.reverb]
        r = [int(w, 16) for w in words.split()]
        vol = lambda n: (r[n] - 65536 if r[n] > 32767 else r[n]) / 32768
        off = lambda n: r[n] * 4                            # In numbers of 2 bytes: registers count 8 bytes
        size //= 2
        d1, d2 = off(0), off(1)
        iir, c1, c2, c3, c4, wall, a1, a2 = (vol(n) for n in range(2, 10))
        lsame, rsame, lc1, rc1, lc2, rc2, dlsame, drsame, ldiff, rdiff, lc3, rc3, lc4, rc4, dldiff, drdiff, la1, ra1, la2, ra2 = (off(n) for n in range(10, 30))
        vin = vol(30), vol(31)
        m = [0.0] * size
        out = np.zeros((len(left), 2))
        cut = lambda v: 32767.0 if v > 32767 else -32768.0 if v < -32768 else v
        p = 0
        for n, (l, q) in enumerate(zip((left * vin[0]).tolist(), (right * vin[1]).tolist())):
            for source, into, same in ((l, lsame, dlsame), (q, rsame, drsame), (l, ldiff, drdiff), (q, rdiff, dldiff)):
                last = m[(p + into - 1) % size]
                m[(p + into) % size] = cut((source + m[(p + same) % size] * wall - last) * iir + last)
            for side, combs, x1, x2 in ((0, (lc1, lc2, lc3, lc4), la1, la2), (1, (rc1, rc2, rc3, rc4), ra1, ra2)):
                v = c1 * m[(p + combs[0]) % size] + c2 * m[(p + combs[1]) % size] + c3 * m[(p + combs[2]) % size] + c4 * m[(p + combs[3]) % size]
                for gain, x, d in ((a1, x1, d1), (a2, x2, d2)):
                    back = m[(p + x - d) % size]
                    v = cut(v - gain * back)
                    m[(p + x) % size] = v
                    v = v * gain + back
                out[n, side] = v
            p = (p + 1) % size
        return out

    def mix(self, seconds, around=False):
        """around: what still sounds at the end goes on at the start, for music that repeats."""
        length = int(seconds * RATE)
        total = length * 2 if around else length
        dry, wet = np.zeros((total, 2)), np.zeros((total, 2))
        busy = []
        for n in sorted(self.notes, key=lambda n: n["at"]):
            start = int(n["at"] * RATE)
            voice = self._voice(n, (length + RATE if around else total - start))
            voice = voice[:total - start]
            busy = [e for e in busy if e > start] + [start + len(voice)]
            if len(busy) > 24:
                raise RuntimeError("more than 24 voices at %.2f seconds" % n["at"])
            both = np.stack([voice * min(1, 1 - n["pan"]), voice * min(1, 1 + n["pan"])], 1)
            dry[start:start + len(voice)] += both
            if n["reverb"]:
                wet[start:start + len(voice)] += both
        if wet.any() and self.depth:
            low = np.stack([np.convolve(wet[:, k].clip(-32768, 32767), RESAMPLE, "same") for k in (0, 1)], 1)[::2]
            room = self._room(low[:, 0], low[:, 1])
            high = np.zeros((total, 2))
            high[::2] = room[:len(high[::2])] * 2
            dry += np.stack([np.convolve(high[:, k], RESAMPLE, "same") for k in (0, 1)], 1) * self.depth
        if around:
            dry = dry[:length] + dry[length:]
        return dry.clip(-32768, 32767).astype("<i2")

    def write(self, path, seconds, around=False, mono=False):
        sound = self.mix(seconds, around)
        if mono:
            sound = (sound.astype(int).sum(1) // 2).astype("<i2")
        with wave.open(path, "wb") as file:
            file.setparams((1 if mono else 2, 2, RATE, 0, "NONE", ""))
            file.writeframes(sound.tobytes())
        return sound

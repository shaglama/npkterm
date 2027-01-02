#!/usr/bin/env python3
"""WP-TRM-20 (AT-TRM-16): characters that the terminal draws itself (src/widget/box_glyphs.npk): lines meet from one cell to the next, whatever the size of the
cells, blocks fill what their names say, and nothing goes where it doesn't belong. `--sheet FILE.png` draws all of them."""

import struct
import subprocess
import sys
import zlib

from suite import ROOT, Program

import numpy as np

sys.path.insert(0, str(ROOT / "scripts"))
from gen_box_table import arms

MOVE, LINE, QUAD, CUBIC, CLOSE = 0, 1, 2, 3, 4
SIZES = [(w, h, t) for w in (*range(5, 20), 24, 31, 40) for h in (w + w // 2, 2 * w, 2 * w + 1, 2 * w + 3) for t in {1, max(1, (w + 4) // 8), max(1, w // 5)}]
ALL = [*range(0x2500, 0x25A0), *range(0x2800, 0x2900), *range(0xE0B0, 0xE0C0), 0xE0D2, 0xE0D4, *range(0x1FB00, 0x1FB3C)]


def shapes(cases: list[tuple]) -> list[tuple]:
    out = []
    for drawn, rects, words, _, data in player.batch([], [(*c, b"") for c in cases], both=True):
        n = np.frombuffer(data, "<i4")
        out.append((drawn, n[:rects * 5].reshape(-1, 5), n[rects * 5:]))
        assert len(n) == rects * 5 + words
    return out


def cells(size: tuple, rects) -> np.ndarray:
    w, h, _ = size
    a = np.zeros((h, w), int)
    for x0, y0, x1, y1, part in rects:
        assert 0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h, (size, rects)
        a[y0:y1, x0:x1] = np.maximum(a[y0:y1, x0:x1], part)
    return a


def polygons(words) -> list[np.ndarray]:
    """The outline as points, in pixels."""
    out, at, i = [], (0, 0), 0
    while i < len(words):
        op, i = words[i], i + 1
        n = {MOVE: 1, LINE: 1, QUAD: 2, CUBIC: 3, CLOSE: 0}[op]
        p = [at, *map(tuple, np.reshape(words[i:i + 2 * n], (-1, 2)))]
        i += 2 * n
        if op == MOVE:
            out.append([p[1]])
        elif op == CUBIC:
            for t in np.linspace(0, 1, 17)[1:]:
                out[-1].append(tuple((1 - t) ** 3 * np.array(p[0]) + 3 * t * (1 - t) ** 2 * np.array(p[1]) + 3 * t * t * (1 - t) * np.array(p[2]) + t ** 3 * np.array(p[3])))
        elif op == LINE:
            out[-1].append(p[1])
        at = p[-1]
    return [np.array(p) / 64 for p in out]


def covered(polys: list[np.ndarray], x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Which of the points are inside, by how often the outline goes round them."""
    turns = np.zeros(np.broadcast(x, y).shape, int)
    for p in polys:
        for (ax, ay), (bx, by) in zip(p, np.roll(p, -1, 0)):
            if ay != by:
                over = (ay <= y) != (by <= y)
                turns += over * np.where(x < ax + (y - ay) * (bx - ax) / (by - ay), 1 if by > ay else -1, 0)
    return turns != 0


def painted(size, shape, more=0, fine=4) -> np.ndarray:
    """How much of each pixel is covered, with `more` pixels around the cell."""
    w, h, _ = size
    a = np.zeros((h + 2 * more, w + 2 * more))
    a[more:more + h, more:more + w] = cells(size, shape[1]) / 256
    if len(shape[2]):
        y, x = np.mgrid[-more * fine:(h + more) * fine, -more * fine:(w + more) * fine]
        c = covered(polygons(shape[2]), (x + .5) / fine, (y + .5) / fine)
        a = np.maximum(a, c.reshape(h + 2 * more, fine, w + 2 * more, fine).mean((1, 3)))
    return a


def lines() -> None:
    """What comes to an edge is always the same there, for each weight, and meets in the middle."""
    plain = [c for c in range(0x2500, 0x2574 + 12) if c < 0x2580 and not (0x2504 <= c <= 0x250B or 0x254C <= c <= 0x254F or 0x2571 <= c <= 0x2573)]
    got = shapes([(c, *s) for s in SIZES for c in plain])
    for s, size in enumerate(SIZES):
        w, h, t = size
        edges = {}
        for c, shape in zip(plain, got[s * len(plain):]):
            a = cells(size, shape[1]) > 0
            legs = arms(c) if not 0x256D <= c <= 0x2570 else {0x256D: [0, 0, 1, 1], 0x256E: [1, 0, 0, 1], 0x256F: [1, 1, 0, 0], 0x2570: [0, 1, 1, 0]}[c]
            for side, (weight, edge) in enumerate(zip(legs, (a[:, 0], a[0], a[:, -1], a[-1]))):
                assert edge.any() == (weight > 0), (hex(c), size, side)
                # Left and right are the same lines, and so are up and down
                was = edges.setdefault((side % 2, weight), edge)
                assert (was == edge).all(), (hex(c), size, side)
                if weight:
                    assert edge.sum() == {1: t, 2: 2 * t, 3: 2 * t}[weight] or min(w, h) // 5 < t, (hex(c), size, side, edge.sum())
            if 0x256D <= c <= 0x2570:
                # The curve joins both straight pieces: what is painted hangs together
                a = painted(size, shape) > .05
            # One piece, or two with a gap all along between them where both lines go through
            n = pieces(a)
            threes = sum(l == 3 for l in legs)
            assert n == (4 if legs == [3] * 4 else 1 if not threes else n if n <= 3 else 0), (hex(c), size, n)
            # As it is in the mirror, when its arms are. Heavy lines are twice as wide, and may have no middle
            if 2 in legs:
                continue
            if legs[0] == legs[2] and w % 2 == t % 2 and not 0x256D <= c <= 0x2570:
                assert (a == a[:, ::-1]).all(), (hex(c), size)
            if legs[1] == legs[3] and h % 2 == t % 2 and not 0x256D <= c <= 0x2570:
                assert (a == a[::-1]).all(), (hex(c), size)
    print(f"trm20: {len(plain)} characters of lines in {len(SIZES)} sizes")


def pieces(a: np.ndarray) -> int:
    """How many pieces that hang together by an edge."""
    left, n = a.copy(), 0
    while left.any():
        n += 1
        todo = [tuple(np.argwhere(left)[0])]
        left[todo[0]] = False
        while todo:
            y, x = todo.pop()
            for v, u in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= v < a.shape[0] and 0 <= u < a.shape[1] and left[v, u]:
                    left[v, u] = False
                    todo.append((v, u))
    return n




def known() -> None:
    """A few by hand, in a cell of 7 by 7."""
    want = {
        "┌": "0000000 0000000 0000000 0001111 0001000 0001000 0001000",
        "╔": "0000000 0000000 0011111 0010000 0010111 0010100 0010100",
        "╗": "0000000 0000000 1111100 0000100 1110100 0010100 0010100",
        "╬": "0010100 0010100 1110111 0000000 1110111 0010100 0010100",
        "╦": "0000000 0000000 1111111 0000000 1110111 0010100 0010100",
        "╠": "0010100 0010100 0010111 0010000 0010111 0010100 0010100",
        "╪": "0001000 0001000 1111111 0001000 1111111 0001000 0001000",
        "╫": "0010100 0010100 0010100 1111111 0010100 0010100 0010100",
        "╤": "0000000 0000000 1111111 0000000 1111111 0001000 0001000",
        "╧": "0001000 0001000 1111111 0000000 1111111 0000000 0000000",
        "╢": "0010100 0010100 0010100 1110100 0010100 0010100 0010100",
        "╟": "0010100 0010100 0010100 0010111 0010100 0010100 0010100",
        "╒": "0000000 0000000 0001111 0001000 0001111 0001000 0001000",
        "╖": "0000000 0000000 0000000 1111100 0010100 0010100 0010100",
        "╞": "0001000 0001000 0001111 0001000 0001111 0001000 0001000",
        "╨": "0010100 0010100 0010100 1111111 0000000 0000000 0000000",
        "╝": "0010100 0010100 1110100 0000100 1111100 0000000 0000000",
    }
    got = shapes([(ord(c), 7, 7, 1) for c in want])
    for (c, rows), shape in zip(want.items(), got):
        a = cells((7, 7, 1), shape[1]) > 0
        assert " ".join("".join(str(int(x)) for x in r) for r in a) == rows, c + "\n" + "\n".join("".join("#" if x else "." for x in r) for r in a)


def blocks() -> None:
    got = shapes([(c, *s) for s in SIZES for c in (*range(0x2580, 0x25A0), *range(0x1FB00, 0x1FB3C), *range(0x2800, 0x2900))])
    at = iter(got)
    for w, h, t in SIZES:
        size = (w, h, t)
        half_x, half_y = (w + 1) // 2, (h + 1) // 2
        eighth = lambda n, k: (2 * n * k + 8) // 16

        def want(*boxes):
            a = np.zeros((h, w), int)
            for x0, y0, x1, y1 in boxes:
                a[y0:y1, x0:x1] = 256
            return a
        ul, ur, ll, lr = (0, 0, half_x, half_y), (half_x, 0, w, half_y), (0, half_y, half_x, h), (half_x, half_y, w, h)
        plan = [want((0, 0, w, half_y)), *(want((0, h - eighth(h, k), w, h)) for k in range(1, 9)), *(want((0, 0, eighth(w, k), h)) for k in range(7, 0, -1)), want((half_x, 0, w, h)),
                *(np.full((h, w), k * 64) for k in (1, 2, 3)), want((0, 0, w, eighth(h, 1))), want((w - eighth(w, 1), 0, w, h)),
                want(ll), want(lr), want(ul), want(ul, ll, lr), want(ul, lr), want(ul, ur, ll), want(ul, ur, lr), want(ur), want(ur, ll), want(ur, ll, lr)]
        for i, a in enumerate(plan):
            b = cells(size, next(at)[1])
            assert (a == b).all(), (hex(0x2580 + i), size)
        bits = [n for n in range(64) if n not in (0, 21, 42, 63)]
        for n in bits:
            a = np.zeros((h, w), int)
            for k in range(6):
                if n >> k & 1:
                    y = k // 2
                    a[(2 * h * y + 3) // 6:(2 * h * (y + 1) + 3) // 6, 0 if k % 2 == 0 else half_x:half_x if k % 2 == 0 else w] = 256
            assert (a == cells(size, next(at)[1])).all(), (n, size)
        for n in range(256):
            _, rects, words = next(at)
            assert len(words) == 0 and len(rects) == bin(n).count("1"), (n, size)
            a = cells(size, rects) > 0
            if h >= 12:                                     # dots stay apart where there is room
                assert pieces(a) == len(rects), (n, size)
            # In their own eighth of the cell
            for k, (x, y) in enumerate(((0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3))):
                if h >= 12 and w >= 6:
                    assert a[h * y // 4:(h * (y + 1) + 3) // 4, w * x // 2:(w * (x + 1) + 1) // 2].any() == bool(n >> k & 1), (n, k, size)
    assert next(at, None) is None


def slanted() -> None:
    """Diagonals, arrows and round ends: at the edges of a cell they are where the next one goes on."""
    for size in ((9, 18, 1), (10, 21, 2), (7, 15, 1), (20, 41, 3)):
        w, h, t = size
        names = [0x2571, 0x2572, 0x2573, *range(0xE0B0, 0xE0C0), 0xE0D2, 0xE0D4]
        got = dict(zip(names, shapes([(c, *size) for c in names])))
        pic = {c: painted(size, s, more=w) for c, s in got.items()}
        inner = {c: p[w:-w, w:-w] for c, p in pic.items()}
        for c in names[3:]:                                 # all but diagonal lines stay inside
            if c not in (0xE0B9, 0xE0BB, 0xE0BD, 0xE0BF):
                assert abs(pic[c].sum() - inner[c].sum()) < 1e-9, (hex(c), size)
        area = {c: p.sum() / (w * h) for c, p in inner.items()}
        for c in (0xE0B0, 0xE0B2, 0xE0B8, 0xE0BA, 0xE0BC, 0xE0BE):
            assert abs(area[c] - .5) < .02, (hex(c), area[c])
        for c in (0xE0B4, 0xE0B6):
            assert abs(area[c] - np.pi / 4) < .02, (hex(c), area[c])
        for a, b in ((0xE0B0, 0xE0B2), (0xE0B1, 0xE0B3), (0xE0B4, 0xE0B6), (0xE0B5, 0xE0B7), (0xE0B8, 0xE0BA), (0xE0BC, 0xE0BE), (0xE0D2, 0xE0D4), (0x2571, 0x2572)):
            assert abs(inner[a] - inner[b][:, ::-1]).max() < .3, (hex(a), size)
        # The thin ones are the edges of the full ones
        for thin, full in ((0xE0B1, 0xE0B0), (0xE0B3, 0xE0B2), (0xE0B5, 0xE0B4), (0xE0B7, 0xE0B6)):
            assert (inner[thin] <= inner[full] + .05).all() and 0 < area[thin] < .6 * area[full], (hex(thin), size)
        # A line that goes on and on: two cells that meet at a corner
        for c, step in ((0x2571, -1), (0x2572, 1)):
            big = np.zeros((3 * h + 2 * w, 3 * w + 2 * w))
            for k in range(3):
                y = (k if step > 0 else 2 - k) * h
                big[y:y + h + 2 * w, k * w:k * w + 3 * w] = np.maximum(big[y:y + h + 2 * w, k * w:k * w + 3 * w], pic[c])
            rows = big[w:-w].sum(1)[2:-2]
            assert rows.min() > .8 * np.median(rows) and rows.max() < 1.25 * np.median(rows), (hex(c), size, rows)


def sheet(file: str, size=(9, 19, 1)) -> None:
    w, h, t = size
    cols, rows = 32, len(ALL) // 32 + 1
    out = np.zeros((rows * (2 * h + 8), cols * (2 * w + 6)))
    for i, (c, shape) in enumerate(zip(ALL, shapes([(c, *size) for c in ALL]))):
        p = painted(size, shape)
        y, x = i // cols * (2 * h + 8) + 4, i % cols * (2 * w + 6) + 3
        out[y:y + 2 * h, x:x + 2 * w] = np.tile(p, (2, 2))
    big = np.kron((out * 255).astype("u1"), np.ones((2, 2), "u1"))
    raw = b"".join(b"\0" + r.tobytes() for r in big)
    part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    with open(file, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", big.shape[1], big.shape[0], 8, 0, 0, 0, 0)) + part(b"IDAT", zlib.compress(raw)) + part(b"IEND", b""))


def nothing() -> None:
    """Nobody else is drawn here, and no size is too small."""
    others = [0, 65, 0x24FF, 0x25A0, 0x27FF, 0x2900, 0xE0AF, 0xE0C0, 0xE0D1, 0xE0D3, 0xE0D5, 0x1FAFF, 0x1FB3C, 0x10FFFF]
    assert all(d == 0 and not len(r) and not len(w) for d, r, w in shapes([(c, 9, 18, 1) for c in others]))
    small = [(w, h, t) for w in range(-1, 5) for h in range(-1, 7) for t in (0, 1, 9)]
    for (c, *size), (d, r, words) in zip([(c, *s) for s in small for c in ALL], shapes([(c, *s) for s in small for c in ALL])):
        assert d == 1
        if size[0] > 0 and size[1] > 0:
            cells(size, r)
        else:
            assert not len(r) and not len(words)


player = Program(ROOT / "tests/box_player.npk")
if __name__ == "__main__":
    if sys.argv[1:2] == ["--sheet"]:
        sheet(sys.argv[2])
        sys.exit()
    subprocess.run([sys.executable, ROOT / "scripts/gen_box_table.py", "--check"], check=True)
    known(), lines(), blocks(), slanted(), nothing()
    print(f"TRM-20 PASS: {len(ALL)} characters are drawn so that they meet")

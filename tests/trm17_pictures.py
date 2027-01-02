#!/usr/bin/env python3
"""WP-TRM-17 (AT-TRM-13): Kitty's pictures.

- Pictures in all three formats, in one piece or in many, packed or not, have the right pixels, the right size and the right answer.
- What is too large, what lies about its size, what names a file or a piece of memory, and what isn't a picture: each has its answer, nothing is kept, and a hundred bytes that say they're 65535 x 65535 cost no memory.
- They go away as the protocol says, and no more bytes of them are kept than allowed.
- In sessions made up at random each picture stays with the text that it was put beside, through scrolling, other sizes and the other screen.
- Commands made up at random, and broken ones, do no harm.
"""

from base64 import b64encode
import random
import re
import resource
import struct
import zlib

import seen
from seen import SAY_PICTURES, SHOW, SHOW_ALL, cell_size, feed, size, view
from suite import Program, ROOT, count, spread

player = Program(ROOT / "tests/term_player.npk")
CELL = 65536


def play(*steps: bytes, cols=20, rows=6, **more) -> list:
    return seen.read_seen(player.batch([], [seen.case(b"".join(steps), cols, rows, **more)], both=True)[0][-1])


def command(keys: str, data: bytes = b"", raw=False) -> bytes:
    return b"\x1b_G" + keys.encode() + (b";" + (data if raw else b64encode(data)) if data else b"") + b"\x1b\\"


def png(w: int, h: int, pixels: bytes) -> bytes:
    """From RGBA"""
    def chunk(kind: bytes, b: bytes) -> bytes:
        return struct.pack(">I", len(b)) + kind + b + struct.pack(">I", zlib.crc32(kind + b))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + pixels[4 * w * y:4 * w * (y + 1)] for y in range(h)))) + chunk(b"IEND", b"")


def shown(rgba: bytes) -> bytes:
    """As it's drawn: blue, green, red and alpha, times alpha"""
    return b"".join(bytes([(b * a + 127) // 255, (g * a + 127) // 255, (r * a + 127) // 255, a]) for r, g, b, a in struct.iter_unpack("4B", rgba))


def pixels(r: random.Random, w: int, h: int, opaque=False) -> bytes:
    return b"".join(bytes([r.randrange(256), r.randrange(256), r.randrange(256), 255 if opaque else r.choice([0, 255, r.randrange(256)])]) for _ in range(w * h))


def close(a: bytes, b: bytes) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= 1 for x, y in zip(a, b))


def formats() -> None:
    r = random.Random(1)
    for w, h in ((1, 1), (2, 2), (17, 5), (40, 40)):
        rgba = pixels(r, w, h)
        opaque = pixels(r, w, h, True)
        rgb = b"".join(opaque[i:i + 3] for i in range(0, len(opaque), 4))
        for name, keys, data, want in (("RGBA", f"f=32,s={w},v={h}", rgba, rgba), ("RGB", f"f=24,s={w},v={h}", rgb, opaque), ("PNG", "f=100", png(w, h, rgba), rgba), ("nothing said", f"s={w},v={h}", rgba, rgba)):
            for packed in (False, True):
                b = zlib.compress(data) if packed else data
                k = keys + (f",o=z,S={len(data)}" if packed else "")
                for piece in (None, 3, 48):
                    if piece is None:
                        sent = command(f"a=t,i=7,{k}", b)
                    else:
                        parts = [b[i:i + piece] for i in range(0, len(b), piece)]
                        sent = b"".join(command((f"a=t,i=7,{k}," if i == 0 else "") + f"m={int(i + 1 < len(parts))}", p) for i, p in enumerate(parts))
                    got, s = play(feed(sent), SAY_PICTURES, SHOW)
                    bytes_, all, placed = seen.read_pictures(got)
                    assert len(all) == 1 and not placed and (all[0].id, all[0].width, all[0].height) == (7, w, h) and close(all[0].pixels, shown(want)), (name, packed, piece, all)
                    assert s.answers == b"\x1b_Gi=7;OK\x1b\\", (name, s.answers)
                    assert not any(s.text), s.text


def refused() -> int:
    good = b"\1\2\3\4"
    huge = bytearray(png(2, 2, good * 4)[:60])
    huge[16:24] = struct.pack(">II", 65535, 65535)
    huge[29:33] = struct.pack(">I", zlib.crc32(bytes(huge[12:29])))
    lies = png(2, 2, good * 4).replace(b"IDAT", b"IDOT")
    cases = [
        ("65535 x 65535 in 100 bytes", command("a=T,f=100,i=1", bytes(huge)), "EFBIG"), ("256 MiB", command("a=t,f=32,s=8192,v=8192,i=1", good), "EFBIG"), ("too wide", command("a=t,s=8193,v=1,i=1", good), "EFBIG"), ("no size", command("a=t,i=1", good), "EINVAL"), ("no height", command("a=t,s=1,i=1", good), "EINVAL"),
        ("a file", command("a=T,t=f,f=100,i=1", b"/etc/passwd"), "EINVAL"), ("a file that would be deleted", command("a=T,t=t,f=100,i=1", b"/tmp/tty-graphics-protocol-x"), "EINVAL"), ("memory", command("a=T,t=s,s=1,v=1,i=1", b"/x"), "EINVAL"),
        ("too few", command("a=t,s=2,v=2,i=1", good), "ENODATA"), ("too many", command("a=t,s=1,v=1,i=1", good * 2), "EFBIG"), ("too many pieces", command("a=t,s=1,v=1,i=1,m=1", good[:3]) + command("m=1", good[:3]) + command("m=0", good), "EFBIG"),
        ("packed, and more than it says", command("a=t,s=1,v=1,i=1,o=z", zlib.compress(good * 100)), "EINVAL"), ("packed, and broken", command("a=t,s=1,v=1,i=1,o=z", b"x" * 30), "EINVAL"), ("packed, and cut off", command("a=t,s=20,v=20,i=1,o=z", zlib.compress(random.Random(1).randbytes(1600))[:90]), "EINVAL"),
        ("not a PNG", command("a=T,f=100,i=1", b"GIF89a" + bytes(40)), "EBADPNG"), ("a broken one", command("a=T,f=100,i=1", lies), "EBADPNG"), ("not Base64", command("a=t,s=1,v=1,i=1", b"!!!!", raw=True), "EINVAL"), ("an unknown format", command("a=t,f=8,s=1,v=1,i=1", good), "EINVAL"),
        ("unknown packing", command("a=t,s=1,v=1,o=x,i=1", good), "EINVAL"), ("an id and a number", command("a=t,s=1,v=1,i=1,I=2", good), "EINVAL"), ("a frame", command("a=f,i=1,s=1,v=1", good), "EINVAL"), ("a place for letters", command("a=T,U=1,i=1,s=1,v=1", good), "EINVAL"), ("nobody knows it", command("a=p,i=1"), "ENOENT"),
        ("bad keys", command("i=1,a"), "EINVAL"), ("bad keys", command("i=1,s=,v=1", good), "EINVAL"),
    ]
    made = [seen.case(feed(b) + SAY_PICTURES + SHOW, 20, 6) for _, b, _ in cases]
    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    for (name, b, want), a in zip(cases, player.batch([], made, both=True), strict=True):
        got, s = seen.read_seen(a[-1])
        bytes_, all, placed = seen.read_pictures(got)
        assert not bytes_ and not all and not placed, (name, all)
        assert re.fullmatch(rb"\x1b_Gi=1(,I=2)?;" + want.encode() + rb":[a-zA-Z0-9 ']+\x1b\\", s.answers), (name, s.answers)
        # And it's quiet where the program wants that
        assert not play(feed(b.replace(b"i=1", b"i=1,q=2", 1)), SHOW)[0].answers, name
    after = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    assert after - before < 65536, (before, after)
    return len(cases)


def answers() -> None:
    one = command("a=t,i=5,s=1,v=1", b"\1\2\3\4")

    def said(*b: bytes) -> bytes:
        return play(feed(b"".join(b)), SHOW)[0].answers
    assert said(command("a=q,i=31,s=1,v=1,f=24", b"\0\0\0") + b"\x1b[c") == b"\x1b_Gi=31;OK\x1b\\\x1b[?62;22c"
    assert seen.read_pictures(play(feed(command("a=q,i=31,s=1,v=1,f=24", b"\0\0\0")), SAY_PICTURES)[0]) == (0, [], [])
    assert said(one, command("a=p,i=5,p=9")) == b"\x1b_Gi=5;OK\x1b\\\x1b_Gi=5,p=9;OK\x1b\\"
    assert said(command("a=t,s=1,v=1", b"\1\2\3\4")) == b"", "nobody has given it a name"
    assert said(command("a=t,i=5,s=1,v=1,q=1", b"\1\2\3\4") + command("a=p,i=6,q=1")) == b"\x1b_Gi=6;ENOENT:no such picture\x1b\\"
    # A number has an id of the terminal's own, and the newest one counts
    s = said(command("a=t,I=13,s=1,v=1", b"\1\2\3\4"), command("a=t,I=13,s=1,v=1", b"\1\2\3\4"), command("a=p,I=13"))
    ids = [int(x) for x in re.findall(rb"i=(\d+),I=13;OK", s)]
    assert len(ids) == 3 and ids[0] != ids[1] == ids[2] and min(ids) > 0, s
    # The first piece says `be quiet`, and so can a later one
    assert said(command("a=t,i=5,s=1,v=1,m=1", b"\1\2\3"), command("m=0,q=1", b"\4")) == b""
    # Another command gives up what hasn't come yet
    assert said(command("a=t,i=5,s=1,v=1,m=1", b"\1\2\3"), command("a=d"), command("m=0", b"\4")) == b""


def places() -> None:
    rgba = bytes(range(4 * 50 * 30 % 256)) + bytes(4 * 50 * 30 - 4 * 50 * 30 % 256)
    send = feed(command("a=t,i=1,s=50,v=30", rgba))

    def put(keys: str, *more: bytes, at=(1, 1), **how):
        *_, got, s = play(cell_size(8, 16), send, feed(f"\x1b[{at[1]};{at[0]}H".encode() + command("a=p,i=1" + keys)), *more, SAY_PICTURES, SHOW, **how)
        return seen.read_pictures(got)[2], s
    # As large as it is: 50 x 30 pixels are 6.25 x 1.875 cells, and the cursor stands behind the last one
    (p,), s = put("")
    assert (p.y, p.x, p.cols, p.rows, p.width, p.height, p.part, p.layer) == (0, 0, 7, 2, 50 * CELL // 8, 30 * CELL // 16, (0, 0, 50, 30), 0) and (s.x, s.y) == (7, 1), (p, s.x, s.y)
    (p,), s = put(",C=1,z=-5,p=3", at=(4, 2))
    assert (p.y, p.x, p.layer, p.id) == (1, 3, -5, 3) and (s.x, s.y) == (3, 1), (p, s)
    # In so many cells, with its own sides where only one of the two is said
    (p,), s = put(",c=10,r=3")
    assert (p.cols, p.rows, p.width, p.height) == (10, 3, 10 * CELL, 3 * CELL) and (s.x, s.y) == (10, 2), p
    (p,), _ = put(",c=10")
    assert p.cols == 10 and p.rows == 3 and abs(p.height / CELL - 80 * 30 / 50 / 16) < 0.001, p
    (p,), _ = put(",r=3")
    assert p.rows == 3 and p.cols == 10 and abs(p.width / CELL - 48 * 50 / 30 / 8) < 0.001, p
    # A part of it, and a little further in its first cell
    (p,), _ = put(",x=10,y=5,w=16,h=100,X=4,Y=99")
    assert p.part == (10, 5, 16, 25) and p.shift == (CELL // 2, 15 * CELL // 16) and (p.cols, p.rows) == (3, 3), p
    assert not put(",x=50")[0], "nothing of it is left"
    # At the end of the screen everything goes up, and at its right edge the cursor stays
    (p,), s = put(",r=4,c=4", at=(1, 6))
    assert (p.y, p.rows) == (2, 4) and (s.x, s.y) == (4, 5), (p, s)
    (p,), s = put(",r=1,c=9", at=(18, 1))
    assert (p.x, p.cols) == (17, 9) and s.x == 19
    # Two with the same id of their place are one, and without any they're two
    assert len(put(",p=4", feed(b"\x1b[3;3H" + command("a=p,i=1,p=4")))[0]) == 1 and len(put("", feed(b"\x1b[3;3H" + command("a=p,i=1")))[0]) == 2
    # Behind the text, and who is in front of whom
    layers = [q.layer for q in put(",z=3", feed(command("a=p,i=1,z=-2") + command("a=p,i=1,z=7") + command("a=p,i=1")))[0]]
    assert layers == [-2, 0, 3, 7], layers
    # Another picture with the same id: all the places are gone
    assert not put("", feed(command("a=t,i=1,s=1,v=1", b"\1\2\3\4")))[0]
    # What scrolls goes along, and what leaves it is cut off
    (p,), _ = put(",r=3,c=1", feed(b"\x1b[2;6r\x1b[6;1H\n"), at=(1, 3))
    assert (p.y, p.gone_above, p.gone_below) == (1, 0, 0), p
    (p,), _ = put(",r=3,c=1", feed(b"\x1b[2;6r\x1b[6;1H\n\n\n"), at=(1, 3))
    assert (p.y, p.gone_above, p.gone_below) == (-1, 2, 0), p
    assert not put(",r=3,c=1", feed(b"\x1b[2;6r\x1b[6;1H\n\n\n\n"), at=(1, 3))[0]
    (p,), _ = put(",r=3,c=1", feed(b"\x1b[2;5r\x1b[2;1H\x1bM"), at=(1, 3))
    assert (p.y, p.gone_above, p.gone_below) == (3, 0, 1), p
    (p,), _ = put(",r=3,c=1", feed(b"\x1b[2;4r\x1b[4;1H\n"), at=(1, 3))
    assert (p.y, p.gone_above) == (2, 0), "it's only partly in what scrolls"
    (p,), _ = put(",r=1,c=1", feed(b"\x1b[1;4r\x1b[4;1H\n\n"), at=(1, 6))
    assert p.y == 5, "it's below what scrolls"
    # Out of sight, and back again
    got = play(cell_size(8, 16), send, feed(command("a=p,i=1,r=3,c=1") + b"\r\n" * 9), SAY_PICTURES, view(-7), SAY_PICTURES, rows=6)
    assert not seen.read_pictures(got[0])[2] and [(q.y, q.rows) for q in seen.read_pictures(got[1])[2]] == [(1, 3)] or [(q.y, q.rows) for q in seen.read_pictures(got[1])[2]] == [(0, 3)], got


def gone() -> None:
    """What `a=d` takes away, and ED, RIS and the other screen"""
    def session(what: bytes) -> tuple[set, set]:
        """The pictures 1 to 4 in four places, and 5 without one"""
        b = b"".join(command(f"a=t,i={i},s=1,v=1,q=2", b"\1\2\3\4") for i in range(1, 6))
        for i, (x, y, z, p) in enumerate([(1, 1, 0, 7), (3, 2, -1, 8), (5, 2, 4, 9), (5, 6, 4, 1)], 1):
            b += f"\x1b[{y};{x}H".encode() + command(f"a=p,i={i},p={p},c=2,r=2,z={z},q=2,C=1")
        _, all, placed = seen.read_pictures(play(feed(b + what), SAY_PICTURES, rows=8)[0])
        return {p.id for p in all}, {all[q.picture].id for q in placed}
    every = {1, 2, 3, 4, 5}
    for what, left, seen_ in (
            ("", every, set()), ("d=A", {5}, set()), ("d=i,i=2", every, {1, 3, 4}), ("d=I,i=2", {1, 3, 4, 5}, {1, 3, 4}), ("d=I,i=5", {1, 2, 3, 4}, {1, 2, 3, 4}), ("d=i,i=2,p=3", every, {1, 2, 3, 4}), ("d=I,i=2,p=3", every, {1, 2, 3, 4}), ("d=i,i=2,p=8", every, {1, 3, 4}),
            ("d=p,x=3,y=3", every, {1, 3, 4}), ("d=P,x=6,y=2", {1, 2, 4, 5}, {1, 2, 4}), ("d=q,x=6,y=2,z=1", every, {1, 2, 3, 4}), ("d=Q,x=6,y=2,z=4", {1, 2, 4, 5}, {1, 2, 4}), ("d=x,x=5", every, {1, 2}), ("d=X,x=2", {2, 3, 4, 5}, {2, 3, 4}), ("d=y,y=3", every, {1, 4}), ("d=Y,y=7", {1, 2, 3, 5}, {1, 2, 3}),
            ("d=z,z=4", every, {1, 2}), ("d=Z,z=-1", {1, 3, 4, 5}, {1, 3, 4}), ("d=r,x=2,y=3", every, {1, 4}), ("d=R,x=2,y=3", {1, 4, 5}, {1, 4}), ("d=C", {1, 2, 3, 5}, {1, 2, 3}), ("d=f,i=1", every, {1, 2, 3, 4}), ("d=i", every, {1, 2, 3, 4}), ("d=n,I=3", every, {1, 2, 3, 4})):
        got = session(command("a=d" + ("," + what if what else "")))
        assert got == (left, seen_), (what, got)
    for what, want in ((b"\x1b[2J", (every, set())), (b"\x1b[J", (every, {1, 2, 3, 4})), (b"\x1bc", (set(), set())), (b"\x1b[?1049h", (every, set())), (b"\x1b[?1049h" + command("a=p,i=5") + b"\x1b[?1049l", (every, {1, 2, 3, 4})), (b"\x1b[?1049h" + command("a=p,i=5") + b"\x1b[?1049l\x1b[?1049h", (every, set()))):
        assert session(what) == want, (what, session(what))
    # One without a name is gone as soon as nobody sees it
    for what, n in ((b"", 1), (b"\x1b[2J", 0), (command("a=d"), 0)):
        assert len(seen.read_pictures(play(feed(command("a=T,s=1,v=1", b"\1\2\3\4") + what), SAY_PICTURES)[0])[1]) == n, what
    # No more bytes than allowed, which is one MiB here: those go first that nobody sees
    big = zlib.compress(bytes(4 * 256 * 256))
    send = b"".join(command(f"a={'T' if i == 2 else 't'},i={i},s=256,v=256,o=z,c=1,r=1,q=2", big) for i in range(1, 9))
    bytes_, all, placed = seen.read_pictures(play(feed(send), SAY_PICTURES)[0])
    assert bytes_ <= 1 << 20 and [p.id for p in all] == [2, 6, 7, 8] and len(placed) == 1, (bytes_, [p.id for p in all])


# --- Pictures and their text
def made_up(seed: int) -> tuple[bytes, int, int]:
    """Each picture is one row high and has a letter of its own in front of it: both have to be in the same row at the end"""
    r = random.Random(seed)
    cols, rows = r.randrange(4, 30), r.randrange(2, 12)
    size_ = (cols, rows)
    steps, n = [feed(command("a=t,i=1,s=1,v=1,q=2", b"\1\2\3\4"))], 0
    for _ in range(r.randrange(4, 30)):
        what = r.random()
        if what < 0.4 and n < 50:
            n += 1
            steps.append(feed(f"\r\n{chr(0x100 + n)}".encode() + command(f"a=p,i=1,p={n},c=1,r=1,C=1,q=2") + b"\r"))
        elif what < 0.6:
            steps.append(feed(b"\r\n" * r.randrange(1, 8)))
        elif what < 0.7:
            steps.append(feed(b"\r\n" + b"word " * r.randrange(1, 20)))
        elif what < 0.78:
            a = r.randrange(1, rows)
            steps.append(feed(f"\x1b[{a};{r.randrange(a + 1, rows + 1)}r\x1b[{r.randrange(1, rows + 1)}H".encode() + r.choice([b"\x1b[%dL", b"\x1b[%dM", b"\x1b[%dS", b"\x1b[%dT"]) % r.randrange(1, 4) + b"\x1b[r\x1b[%dH" % rows))
        elif what < 0.82:
            steps.append(feed(b"\x1b[?1049h" + f"\x1b[2;2H".encode() + command("a=p,i=1,p=99,c=1,r=1,q=2") + b"\x1b[?1049l"))
        elif what < 0.85:
            steps.append(feed(b"\x1b[2J\x1b[%dH" % rows))
        elif what < 0.97:
            cols, rows = r.randrange(4, 30), r.randrange(2, 12)
            steps.append(size(cols, rows) + feed(b"\x1b[%dH" % rows))
        else:
            steps.append(feed(b"\x1b[3J"))
    return b"".join(steps), *size_


def sessions(seeds: range) -> list:
    made, bad = [made_up(s) for s in seeds], []
    for s, a in zip(seeds, player.batch([], [seen.case(b + SHOW_ALL + view(-99999) + b"".join(SAY_PICTURES + SHOW + view(2) for _ in range(120)), cols, rows) for b, cols, rows in made], both=seeds.start % 1000 == 0)):
        all, *got = seen.read_seen(a[-1])
        marks = {(c.text, y) for y, row in enumerate(all.rows) for c in row.cells if "\u0101" <= c.text < "\u0140"}
        places = set()
        for p, v in zip(got[::2], got[1::2]):
            places |= {(chr(0x100 + q.id), v.above + q.y) for q in seen.read_pictures(p)[2] if 0 <= q.y < len(v.rows)}
        # A row that is taken out takes its picture along, and one that is broken into two leaves it with the first
        if marks != places:
            bad.append((s, f"session {s}: text without a picture {sorted(marks - places)}, pictures without their text {sorted(places - marks)}"))
    return bad


# --- Nonsense
def nonsense(seeds: range) -> int:
    made = []
    for s in seeds:
        r = random.Random(s)
        b = b""
        for _ in range(r.randrange(1, 12)):
            keys = ",".join(f"{r.choice('atfodsvSOiIpmxywhXYcrCzUPQHVqbZ')}={r.choice(['T', 't', 'd', 'p', 'q', 'z', 'a', 'Z', 'i', '0', '1', '2', '24', '32', '100', '7', '-1', '4294967295', '99999999999999999999', '-9999999999', '', r.randrange(300)])}" for _ in range(r.randrange(0, 9)))
            data = r.choice([b"", r.randbytes(r.randrange(200)), png(3, 2, bytes(24)), zlib.compress(bytes(24)), bytes(4)])
            c = command(keys, data, raw=r.random() < 0.1)
            if r.random() < 0.1:
                c = c[:r.randrange(len(c))]
            b += c + r.choice([b"", b"\r\n", b"x", b"\x1b[2J", b"\x1bM"])
        made.append(seen.case(feed(b) + size(r.randrange(1, 30), r.randrange(1, 10)) + SAY_PICTURES + SHOW, 20, 6))
    for a in player.batch([], made, both=seeds.start % 1000 == 0):
        p, s = seen.read_seen(a[-1])
        bytes_, all, _ = seen.read_pictures(p)
        assert bytes_ <= 1 << 20 and len(s.answers) < 65536
    return len(made)


if __name__ == "__main__":
    formats()
    n = refused()
    answers()
    places()
    gone()
    k = count(10000)
    some = [range(a, min(a + 250, k)) for a in range(0, k, 250)]
    bad = sorted(b for l in spread(sessions, some) for b in l)
    for _, b in bad[:6]:
        print(b[:600])
    assert not bad, f"{len(bad)} sessions are wrong"
    print(f"TRM-17 PASS: {n} bad commands are refused, in {k} sessions pictures stay with their text, and {sum(spread(nonsense, some))} sessions of nonsense do no harm")

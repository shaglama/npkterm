#!/usr/bin/env python3
"""WP-TRM-18, WP-TRM-19 (AT-TRM-14, AT-TRM-15): what in a text leads somewhere, and the marks of a shell.

- Links that a program has marked, addresses of the web, and places in files as compilers and Python write them, each with the cells that belong to it, over as many rows as it has.
- What only looks like one isn't one: times, ports, versions.
- Lines made up at random out of such pieces, against a model with regular expressions, which the terminal hasn't got.
- Nothing is ever opened here: the program around the terminal is told, and only of addresses that it may open.
"""

import random
import re

import seen
from seen import SHOW, feed, point, size, view
from suite import Program, ROOT, count, spread

player = Program(ROOT / "tests/term_player.npk")


def play(*steps: bytes, cols=80, rows=6, **more) -> list:
    return seen.read_seen(player.batch([], [seen.case(b"".join(steps), cols, rows, **more)], both=True)[0][-1])


def table() -> int:
    cases = [
        # The line, and what there is in it: the cells, and where they lead
        ("src/main.npk:12:5: a mistake", "src/main.npk:12:5", "src/main.npk", 12, 5), ("  --> src/a b.rs:3:14", "b.rs:3:14", "b.rs", 3, 14), ("x.c:7: warning", "x.c:7", "x.c", 7, 0), ("(a.ts:9)", "a.ts:9", "a.ts", 9, 0), ("./run:4", "./run:4", "./run", 4, 0),
        ("Makefile:12: *** no rule", "Makefile:12", "Makefile", 12, 0), ('  File "/home/a b/c.py", line 12, in f', '/home/a b/c.py", line 12', "/home/a b/c.py", 12, 0), ("NITPICK-BORROW-012 src/keys.npk:181:137: a view", "src/keys.npk:181:137", "src/keys.npk", 181, 137),
        ("file=übung/漢字.npk:3", "übung/漢字.npk:3", "übung/漢字.npk", 3, 0), ("x.c:12-14", "x.c:12", "x.c", 12, 0), ("a.c:3:foo", "a.c:3", "a.c", 3, 0), ("a.c:3:4b", "a.c:3", "a.c", 3, 0),
        # Addresses without what belongs to the sentence
        ("see https://x.org/a(b)c, or", "https://x.org/a(b)c", "https://x.org/a(b)c", 0, 0), ("(http://x.org/a).", "http://x.org/a", "http://x.org/a", 0, 0), ("<https://x.org:80/b.c:12>", "https://x.org:80/b.c:12", "https://x.org:80/b.c:12", 0, 0), ("[https://x.org/]!", "https://x.org/", "https://x.org/", 0, 0),
        # Nothing at all
        ("at 12:30:45 on", "", "", 0, 0), ("localhost:8080", "", "", 0, 0), ("127.0.0.1:80", "", "", 0, 0), ("a.b:80/path", "", "", 0, 0), ("x.c:0", "", "", 0, 0), ("x.c:1234567890", "", "", 0, 0), ("https:// x", "", "", 0, 0), ("xhttps://a", "", "", 0, 0), ("v1.2:3", "", "", 0, 0), ("note: 12", "", "", 0, 0), ("x.c:12a", "", "", 0, 0), ("", "", "", 0, 0),
        ('"a.py", line x', "", "", 0, 0),
    ]
    made = []
    for line, cells, text, row, col in cases:
        wide = [c for c in line for _ in range(2 if c >= "\u2e80" else 1)]
        shown = [c for c in cells for _ in range(2 if c >= "\u2e80" else 1)]
        begin = next((i for i in range(len(wide)) if cells and wide[i:i + len(shown)] == shown), None)
        assert (begin is None) == (not cells), line
        for cols in (80, 11, 7):
            steps, wants = [], []
            for x in range(max(len(line), 1) if cols == 80 else 0):
                there = begin is not None and begin <= x < begin + len(shown)
                steps.append(point(x, 0))
                wants.append((1 if text.startswith("http") else 2, text, row, col, [(0, begin, begin + len(shown))]) if there else (0, "", 0, 0, []))
            if cols != 80 and begin is not None and "漢" not in line:
                # Over several rows, each of them with its columns
                first, last = divmod(begin, cols), divmod(begin + len(shown) - 1, cols)
                steps.append(point(first[1], first[0]))
                wants.append((1 if text.startswith("http") else 2, text, row, col, [(y, first[1] if y == first[0] else 0, last[1] + 1 if y == last[0] else cols) for y in range(first[0], last[0] + 1)]))
            if steps:
                made.append((line, cols, wants, seen.case(feed(line.encode()) + b"".join(steps), cols, 9)))
    for (line, cols, wants, _), a in zip(made, player.batch([], [m[-1] for m in made], both=True), strict=True):
        got = [seen.read_pointed(b) for b in seen.read_seen(a[-1])]
        assert got == wants, (line, cols, next((i, g, w) for i, (g, w) in enumerate(zip(got, wants)) if g != w))
    return sum(len(m[2]) for m in made)


def marked() -> None:
    """Links that a program has given, OSC 8"""
    def link(address: str, text: str, more="") -> bytes:
        return f"\x1b]8;{more};{address}\x1b\\{text}\x1b]8;;\x1b\\".encode()
    many = b"one " + link("https://a.org/x", "two") + b" three " + link("https://a.org/x", "four", "id=7") + b"\r\n" + link("https://a.org/x", "five", "id=7") + b" " + link("file:///etc/hosts", "six")
    got = [seen.read_pointed(b) for b in play(feed(many), point(4, 0), point(14, 0), point(0, 1), point(5, 1), point(3, 0))]
    a = "https://a.org/x"
    assert got == [(1, a, 0, 0, [(0, 4, 7)]), (1, a, 0, 0, [(0, 14, 18), (1, 0, 4)]), (1, a, 0, 0, [(0, 14, 18), (1, 0, 4)]), (1, "file:///etc/hosts", 0, 0, [(1, 5, 8)]), (0, "", 0, 0, [])], got
    # What nobody should be asked to open is only text, and so is what is too long
    for bad in ("javascript:alert(1)", "file://elsewhere/etc", "smb://x/y", "https://a.org/" + "x" * 2100, "data:text/html,x", "https://a b"):
        assert seen.read_pointed(play(feed(link(bad, "bad")), point(1, 0))[0])[0] == 0, bad
    # Whoever presses one: the program around the terminal hears of it, and the program in it doesn't
    *_, s = play(feed(link(a, "two") + b" src/x.npk:12:5 " + b"http://b.org"), point(1, 0, True), point(5, 0, True), point(30, 0, True), point(3, 0, True), SHOW)
    assert s.events == [("Link", 0, 0, a.encode()), ("Source", 12, 5, b"src/x.npk"), ("Link", 0, 0, b"http://b.org")] and not s.answers, s.events
    # Out of sight for long
    old = feed(b"x " + link(a, "two") + b" src/x.npk:12:5\r\n" + b"\r\n" * 3000)
    got = [seen.read_pointed(b) for b in play(old, view(-9999), point(3, 0), point(9, 0), cols=12, hot=10)]
    assert got == [(1, a, 0, 0, [(0, 2, 5)]), (2, "src/x.npk", 12, 5, [(0, 6, 12), (1, 0, 8)])], got


def marks() -> None:
    """A command that no shell speaks about has marks, too, from the program around the terminal"""
    *_, s = play(seen.told("C", 255), feed(b"some words\r\n"), seen.told("C", 3), feed(b"$ "), seen.CHOOSE_LAST, seen.SAY_CHOSEN, SHOW)
    assert s.events == [("Done", 3, 0, b"")] and s.rows[1].code == 3, s
    got = play(seen.told("C", 255), feed(b"some words\r\n"), seen.told("C", 3), feed(b"$ "), seen.CHOOSE_LAST, seen.SAY_CHOSEN)
    assert got == [True, b"some words"], got


# --- The model: what stands first wins, and only eight of them
IN_PATH = r"[^\x00-\x20\x7f-\xa0\u2000-\u3000\"'`<>|()\[\]{},;:=*?]"
ADDRESS = re.compile(r"(?<!\w)https?://[!#-&(-;=?-\[\]_a-z~]*")
QUOTED = re.compile(r'"([^"]+)", line (\d{1,9})(?!\d)')
PLACE = re.compile(rf"(?<!{IN_PATH})({IN_PATH}+):(\d{{1,9}})(?!\d)(?::(\d{{1,9}})(?![\w/]))?(?![\w/])")


def find(text: str) -> list[tuple]:
    """(from, to, kind, text, line, column)"""
    all, at = [], 0
    while len(all) < 8:
        ways = []
        for m in ADDRESS.finditer(text):
            if m.start() >= at:
                s = m[0]
                while s and (s[-1] in ".,;:!?*" or s[-1] in ")]" and s.count(s[-1]) > s.count("(["[")]".index(s[-1])])):
                    s = s[:-1]
                if len(s) > len(re.match("https?://", m[0])[0]):
                    ways.append((m.start(), m.start(), m.start() + len(s), 1, s, 0, 0))
                    break
        for m in QUOTED.finditer(text, at):
            if int(m[2]):
                ways.append((m.start(), m.start() + 1, m.end(), 2, m[1], int(m[2]), 0))
                break
        rest = text[at:]
        for start in range(len(rest)):
            m = PLACE.match(rest, start)
            if m and int(m[2]) and (m[1] == "Makefile" or "/" in m[1] and len(m[1]) > 1 or re.search(r".\.[A-Za-z]", m[1])):
                line, col, end = int(m[2]), int(m[3] or 0), m.end()
                if m[3] and not col:
                    end = m.end(2)
                ways.append((at + m.end(1), at + start, at + end, 2, m[1], line, col))
                break
        if not ways:
            break
        _, a, b, *what = min(ways)
        all.append((a, b, *what))
        at = b
    return all


PIECES = ["src/main.npk:12:5", "x.c:7", ":", ": ", " ", " ", " ", ", ", "https://x.org/a.c:12", "http://y.org", "https://", "(", ")", "[", "]", '"', '", line ', "12", "0", "12:30", "/", ".", "a", "foo", "Makefile:3", 'File "a b.py", line 9', "::", "-", "é", "=", "→", "a.b", "_", ".x", "`", "'"]


def sessions(seeds: range) -> list:
    made, bad = [], []
    for s in seeds:
        r = random.Random(s)
        line = "".join(r.choice(PIECES) for _ in range(r.randrange(1, 30)))
        cols = r.choice([10, 17, 40, 80, 200])
        points = [r.randrange(len(line)) for _ in range(6)]
        made.append((line, cols, points, seen.case(b"".join([feed(line.encode()), *(point(p % cols, p // cols) for p in points)]), cols, 30)))
    for s, (line, cols, points, _), a in zip(seeds, made, player.batch([], [m[-1] for m in made], both=seeds.start % 1000 == 0)):
        spans = find(line)
        for p, b in zip(points, seen.read_seen(a[-1]), strict=True):
            got = seen.read_pointed(b)
            want = next(((kind, text, row, col, [(y, max(a - y * cols, 0), min(b - y * cols, cols)) for y in range(a // cols, (b - 1) // cols + 1)]) for a, b, kind, text, row, col in spans if a <= p < b), (0, "", 0, 0, []))
            if got != want:
                bad.append((s, f"session {s}: {line!r} at {p} of {cols}:\n  {got}\n  {want}"))
                break
    return bad


if __name__ == "__main__":
    n = table()
    marked()
    marks()
    k = count(20000)
    bad = [b for l in spread(sessions, [range(a, min(a + 500, k)) for a in range(0, k, 500)]) for b in l]
    for _, b in bad[:6]:
        print(b)
    assert not bad, f"{len(bad)} lines are wrong"
    print(f"TRM-19 PASS: {n} cells lead where they should, and so do {k} lines made up at random")

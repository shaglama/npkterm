#!/usr/bin/env python3
"""WP-TRM-28, WP-TRM-14, WP-TRM-18 (AT-TRM-11, AT-TRM-14, AT-TRM-24): what somebody chooses, and what somebody looks for.

- Cells, words, lines, blocks and what a command has said, each with the text that has to come out of it: rows of one line are one line, blanks at its end aren't there, and something wide is there once.
- It stays chosen while other things are written, also far out of sight, and no longer when somebody writes into it.
- In sessions made up at random a word, a line and a block are what a model in Python finds there, and every place where a text stands is found, in both directions.
"""

import random
import re
import struct

import seen
from seen import BLOCK, CELL, LINE, OUTPUT, SAY_CHOSEN, SAY_COLUMNS, SHOW, WORD, choose, choose_to, feed, go_to_match, search, size, view
from suite import Program, ROOT, count, spread
from trm12_reflow import broken, cells

player = Program(ROOT / "tests/term_player.npk")


def play(*steps: bytes, cols=20, rows=6, **more) -> list:
    return seen.read_seen(player.batch([], [seen.case(b"".join(steps), cols, rows, **more)], both=True)[0][-1])


def chosen(text: str, *steps: bytes, **more) -> str:
    return play(feed(text.encode()), *steps, SAY_CHOSEN, **more)[0].decode()


TEXT = "one two-three/four.npk:12  漢字 x\r\n  (a_b, \"c d\")   \r\n\r\n👩‍👩‍👧 family e\u0301nd  \r\nlast"
#       0123456789012345 67890        20 wide: "one two-three/four.npk:12  漢字 x" goes on in a second row


def table() -> None:
    at20 = dict(cols=20, rows=8)
    # Rows: 0 "one two-three/four.n", 1 "pk:12  漢字 x", 2 '  (a_b, "c d")', 3 "", 4 "👩‍👩‍👧 family e\u0301nd", 5 "last"
    cases = [
        # From between two cells to between two others, in both directions
        ("two", choose(CELL, 4, 0), choose_to(7, 0)), ("two", choose(CELL, 7, 0), choose_to(4, 0)), ("", choose(CELL, 4, 0), choose_to(4, 0)),
        ("two", choose(CELL, 3.5, 0), choose_to(6.5, 0)),                                       # behind the middle of a cell the next one begins
        ("r.npk:12  漢", choose(CELL, 17, 0), choose_to(9, 1)),
        # Blanks at the end of a line are only there when something follows that is chosen, too
        ('_b, "c d")\n\n👩‍👩‍👧 f', choose(CELL, 4, 2), choose_to(4, 4)), ("  (a", choose(CELL, 0, 2), choose_to(4, 2)), ("  ", choose(CELL, 0, 2), choose_to(2, 2)), ("\n👩‍👩‍👧", choose(CELL, 5, 3), choose_to(2, 4)),
        # Words, with what stands in paths
        ("two-three/four.npk", choose(WORD, 5, 0)), ("two-three/four.npk", choose(WORD, 1, 1)), (":", choose(WORD, 2, 1)), ("12", choose(WORD, 3, 1)), ("  ", choose(WORD, 5, 1)), ("漢字", choose(WORD, 8, 1)), ("漢字", choose(WORD, 9, 1)),
        ("a_b", choose(WORD, 4, 2)), ("👩‍👩‍👧", choose(WORD, 1, 4)), ("e\u0301nd", choose(WORD, 11, 4)), ("", choose(WORD, 9, 3)),
        ("one two-three/four.npk", choose(WORD, 5, 0), choose_to(1, 0)), ("two-three/four.npk:12", choose(WORD, 5, 0), choose_to(3, 1)), ("two-three/four.npk", choose(WORD, 5, 0), choose_to(1, 0), choose_to(6, 0)),
        # Lines, whichever row somebody points at
        ("one two-three/four.npk:12  漢字 x", choose(LINE, 3, 1)), ('  (a_b, "c d")', choose(LINE, 19, 2)), ('  (a_b, "c d")\n\n👩‍👩‍👧 family e\u0301nd', choose(LINE, 0, 2), choose_to(0, 4)), ('one two-three/four.npk:12  漢字 x\n  (a_b, "c d")', choose(LINE, 0, 2), choose_to(0, 1)),
        # Blocks: a newline behind each row
        ("wo-\n  漢\nb,\n", choose(BLOCK, 5, 0), choose_to(8, 2)), ("wo-\n  漢\nb,\n", choose(BLOCK, 8, 2), choose_to(5, 0)), ("wo-\n  漢\nb,\n", choose(BLOCK, 5, 2), choose_to(8, 0)),
        ("wo-\n  漢\nb,\n", choose(BLOCK, 8, 0), choose_to(5, 2)), ("", choose(BLOCK, 5, 0), choose_to(5, 2)),
        (TEXT.replace("\r\n", "\n").replace("   \n", "\n").replace("  \n", "\n"), seen.CHOOSE_ALL),
    ]
    checks = [(want, want, steps) for want, *steps in cases]
    # The columns that are seen of it
    a = play(feed(TEXT.encode()), choose(CELL, 17, 0), choose_to(9, 1), SAY_COLUMNS, choose(BLOCK, 8, 0), choose_to(5, 2), SAY_COLUMNS, **at20)
    assert [struct.unpack("<16i", x) for x in a] == [(17, 20, 0, 9) + (0,) * 12, (5, 8) * 3 + (0,) * 10], [struct.unpack("<16i", x) for x in a]
    # Far out of sight it's the same, at any width, and no longer there when somebody writes into it
    far = feed("".join(f"{n}\r\n" for n in range(3000)).encode())
    for more in (b"", far, size(33, 9), far + size(7, 3) + size(50, 5)):
        for hot in (0, 10, 5000):
            checks.append((("far", more[-20:], hot), 'r.npk:12  漢字 x\n  (a_b, "c d")\n\n👩‍👩‍👧 f', [choose(CELL, 17, 0), choose_to(4, 4), more], hot))
    for what, want in {"\x1b[1;1Hx": "two", "\x1b[1;5Hx": "", "\x1b[1;7Hx": "", "\x1b[1;8Hx": "two", "\x1b[1;1H\x1b[K": "", "\x1b[2;1H\x1b[J": "two", "\x1b[1;20H\x1b[1K": "", "\x1b[1;5H\x1b[P": "", "\x1b[2J": "", "\x1b[1;9H\x1b[@": "two", "\x1b[8;1H\n": "two", "\x1bM": "two", "\x1b[1;1H\x1b[L": "",
                       "\x1bc": "", "\x1b[3J": "two"}.items():
        checks.append((what, want, [choose(CELL, 4, 0), choose_to(7, 0), feed(what.encode())]))
    answers = player.batch([], [seen.case(feed(TEXT.encode()) + b"".join(steps) + SAY_CHOSEN, 20, 8, *hot) for _, _, steps, *hot in checks], both=True)
    for (what, want, *_), (*_, a) in zip(checks, answers, strict=True):
        got = seen.read_seen(a)[0].decode()
        assert got == want, (what, want, got)


def shell() -> None:
    """Three commands: what each of them has said, and going from prompt to prompt"""
    def command(line: str, said: str, code: int) -> str:
        return f"\x1b]133;A\x07$ \x1b]133;B\x07{line}\r\n\x1b]133;C\x07{said}\x1b]133;D;{code}\x07"
    text = command("ls", "a\r\nb\r\n", 0) + command("false", "", 1) + command("cat x", "no newline at the end", 130) + "\x1b]133;A\x07$ \x1b]133;B\x07"
    # 0 "$ ls", 1 "a", 2 "b", 3 "$ false", 4 "$ cat x", 5 "no newline at the end$ "
    def said(y: int, *more: bytes) -> str:
        return chosen(text, *more, choose(OUTPUT, 1, y), cols=40, rows=10)
    assert [said(y) for y in range(6)] == ["a\nb", "a\nb", "a\nb", "", "no newline at the end", "no newline at the end"], [said(y) for y in range(6)]
    a = play(feed(text.encode()), seen.CHOOSE_LAST, SAY_CHOSEN, SHOW, cols=40, rows=10)
    assert a[0] is True and a[1] == b"no newline at the end", a[:2]
    done = [e for e in a[2].events if e[0] == "Done"]
    assert [e[1] for e in done] == [0, 1, 130], done
    assert [(k, r.code) for k, r in enumerate(a[2].rows) if r.flags & 32] == [(0, 0), (3, 1), (4, 130)], [(r.flags, r.code) for r in a[2].rows]
    # A prompt that is packed away can't get a mark any more: then it is beside the end of the command
    a = play(feed(command("make", "line\r\n" * 3000, 2).encode()), SHOW, cols=40, rows=10, hot=100)
    assert [(k, r.code) for k, r in enumerate(a[0].rows) if r.flags & 32] == [(9, 2)], [(r.flags, r.code) for r in a[0].rows]
    # One that still runs: as far as the cursor
    a = play(feed(b"\x1b]133;A\x07$ \x1b]133;B\x07make\r\n\x1b]133;C\x07one\r\ntwo"), seen.CHOOSE_LAST, SAY_CHOSEN, cols=40, rows=10)
    assert a == [True, b"one\ntwo"], a
    assert play(feed(b"nothing"), seen.CHOOSE_LAST, SAY_CHOSEN) == [False, b""]
    # The marks are still there when all of it is far out of sight and in rows of another width
    a = play(feed(text.encode() + b"\r\n" * 5000), size(11, 10), seen.SHOW_ALL, seen.CHOOSE_LAST, SAY_CHOSEN, cols=40, rows=10, hot=100)
    assert [(r.text.rstrip(), r.flags & 62, r.code) for r in a[0].rows[:8]] == [("$ ls", 38, 0), ("a", 8, 0), ("b", 0, 0), ("$ false", 54, 1), ("$ cat x", 62, 130), ("no newline", 30, 0), ("at the end$", 0, 0), ("", 0, 0)], [(r.text, r.flags, r.code) for r in a[0].rows[:8]]
    assert a[1:] == [True, b"no newline at the end"], a[1:]


SIGNS = re.compile(r"[!-,:-@\[-^`{-}─-▟]")
WORDS = ["a", "Word", "word", "x-y_z/1.2~", "0123456789", "é", "É", "漢", "字漢", "한글", "e\u0301x", "│─", "(", "foo:12:3", "👩‍👩‍👧", "ΑΒΓ", "αβγ", "Жук", "жук", "A" * 30, "STRASSE", "ß"]


def one(seed: int) -> tuple[tuple, list, str]:
    """A session in which somebody chooses and looks for things, and what the answers have to be"""
    rng = random.Random(seed)
    cols, high, hot = rng.randint(4, 40), rng.randint(2, 12), rng.choice([0, 3, 30, 500])
    lines = [""]
    for _ in range(rng.choice([3, 30, 200])):
        if rng.random() < 0.3:
            lines.append("")
        else:
            lines[-1] += " " * (rng.choice([0, 1, 1, 7]) if lines[-1] else 0) + rng.choice(WORDS)
    steps, want, said = feed("\r\n".join(lines).encode()), [], [f"{cols} x {high}, {hot}", lines]
    whole = [cells(l) for l in lines]
    rows = [(n, r, sum(map(len, broken(w, cols)[:i]))) for n, w in enumerate(whole) for i, r in enumerate(broken(w, cols))]
    back = rng.choice([0, rng.randint(0, len(rows))])
    above = max(0, len(rows) - high)
    back = min(back, above)
    steps += view(-back)
    shown = rows[above - back:][:high]

    def kind(c: str) -> int:
        return 0 if c == " " else 2 if len(c) == 1 and SIGNS.match(c) else 1
    for _ in range(4):
        y, x = rng.randrange(len(shown)), rng.randrange(cols)
        n, row, at = shown[y]
        line = whole[n]
        # A word
        want.append("")
        # A free cell in front of something wide is a part of that
        cell = at + min(x, len(row))
        if cell < len(line):
            a = b = cell - (line[cell] == "")
            k = kind(line[a])
            if k != 2:
                while a > 0 and (kind(line[a - 1]) == k if line[a - 1] else kind(line[a - 2]) == k):
                    a -= 1
                while b + 1 < len(line) and (line[b + 1] == "" or kind(line[b + 1]) == k):
                    b += 1
            want[-1] = "".join(line[a:b + 1])
            # Nobody has written anything behind it
            if k == 0 and b + 1 == len(line):
                want[-1] = ""
        steps += choose(WORD, x, y) + SAY_CHOSEN
        want.append(lines[n].rstrip())
        steps += choose(LINE, x, y) + SAY_CHOSEN
        y2, x2 = rng.randrange(len(shown)), rng.randint(0, cols)
        left, right = sorted((x, x2))
        # Something wide counts where its first half is in it
        want.append("".join("".join(r[left:right]).rstrip() + "\n" for _, r, _ in shown[min(y, y2):max(y, y2) + 1]) if x != x2 else "")
        steps += choose(BLOCK, x, y) + choose_to(x2, y2) + SAY_CHOSEN
        said.append((x, y, x2, y2))
    # And looks for something: for what stands there, or not quite
    needle = rng.choice([rng.choice(WORDS), rng.choice(WORDS).lower(), rng.choice([w for w in lines if w] or ["x"])[:rng.randint(1, 30)].strip() or "x", "word a", "nothing like this"])

    def small(c: str) -> str:
        return c.lower() if len(c.lower()) == 1 else c
    some_case = needle != "".join(map(small, needle))
    found = []
    for n, l in enumerate(lines):
        text = l if some_case else "".join(map(small, l))
        at = text.find(needle)
        while at >= 0:
            found.append((n, at))
            # A cell is found only once, though there may be several characters in it
            at += len(needle)
            ends, k = set(), 0
            for c in whole[n]:
                k += len(c)
                ends.add(k)
            while at not in ends and at < len(text):
                at += 1
            at = text.find(needle, at)
    steps += search(needle)
    order = []
    for _ in range(3):
        to = rng.random() < 0.7
        order.append(to)
        steps += go_to_match(to)
    said.append((needle, order))
    return seen.case(steps, cols, high, hot), want, said, len(found), order


def some(seeds: range) -> tuple[int, list]:
    sessions = [one(s) for s in seeds]
    bad = []
    for seed, (_, want, said, found, order), (*_, a) in zip(seeds, sessions, player.batch([], [c for c, *_ in sessions], both=True), strict=True):
        a = seen.read_seen(a)
        words, looked = [x.decode() for x in a[:12]], [struct.unpack("<2i", x) for x in a[12:]]
        what = next((f"{'word line block'.split()[k % 3]} {k // 3}: {g!r}, and not {w!r}" for k, (g, w) in enumerate(zip(words, want, strict=True)) if g != w), None)
        if not what and {n for n, _ in looked} != {found}:
            what = f"{looked} found, and not {found}"
        # From one to the next, and round again
        if not what and found and any(b[1] != (a[1] + (-1 if back else 1)) % found for a, b, back in zip(looked, looked[1:], order[1:])):
            what = f"went from {looked} by {order}"
        if what:
            bad.append((len(str(said)), f"session {seed}: {what}\n    {said}"))
    return len(sessions), bad


if __name__ == "__main__":
    import sys
    table()
    shell()
    n = count(10000)
    done = spread(some, [range(int(a), int(a) + 1) for a in sys.argv[1:]] or [range(a, min(a + 500, n)) for a in range(0, n, 500)])
    bad = sorted(b for _, l in done for b in l)
    for _, b in bad[:5]:
        print(b[:1500])
    assert not bad, f"{len(bad)} sessions are wrong"
    print(f"TRM-28 PASS: what is chosen has the right text, and {n} sessions find what is there")

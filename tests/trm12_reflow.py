#!/usr/bin/env python3
"""WP-TRM-12, WP-TRM-13, WP-TRM-28 (AT-TRM-10, AT-TRM-11, AT-TRM-24): text that is broken into rows again and again, and that goes out of sight and comes back, is the same text.

Sessions made up at random write words, make the terminal wider, narrower, higher and lower, and go on writing. A model of a few lines says what has to be seen: lines, each of them broken into rows. The
cursor stays behind the last character, what is chosen stays chosen, and the marks of a shell stay at their lines.
"""

import random

import seen
from seen import CELL, SAY_CHOSEN, SHOW, SHOW_ALL, WIDE, choose, feed, size
from suite import Program, ROOT, count, spread

player = Program(ROOT / "tests/term_player.npk")
WORDS = ["a", "word", "xyz", "0123456789", "long-words-that-go-on", "é", "漢", "字漢", "か", "한글", "e\u0301x", "│─", "👩‍👩‍👧x", "A" * 70]


def cells(text: str) -> list[str]:
    """One for each cell: characters, and "" behind something wide"""
    import unicodedata
    out = []
    i = 0
    while i < len(text):
        j = i + 1
        while j < len(text) and (text[j] in "\u0301\u200d" or text[j - 1] == "\u200d"):
            j += 1
        out.append(text[i:j])
        if unicodedata.east_asian_width(text[i]) in "WF":
            out.append("")
        i = j
    return out


def broken(line: list[str], cols: int) -> list[list[str]]:
    """A line in rows. Something wide with only one cell left goes to the next one"""
    rows, at = [], 0
    while True:
        to = min(at + cols, len(line))
        if to < len(line) and line[to] == "":
            to -= 1
        rows.append(line[at:to])
        at = to
        if at >= len(line):
            return rows


def one(seed: int) -> tuple[tuple, list, str]:
    """A session, what has to be seen each time, and what has been done"""
    rng = random.Random(seed)
    cols, high, hot = rng.randint(4, 40), rng.randint(1, 12), rng.choice([0, 1, 7, 40, 300])
    lines, marks, steps, want, said = [[]], [set()], b"", [], [f"{cols} x {high}, {hot}"]
    start = cols, high
    picked = None
    for _ in range(rng.randint(2, 9)):
        k = rng.random()
        if k < 0.5:
            text = ""
            for _ in range(rng.choice([1, 3, 20, 60])):
                if rng.random() < 0.4:
                    text += "\r\n"
                    lines.append([])
                    marks.append(set())
                    if rng.random() < 0.2:
                        text += "\x1b]133;A\x07"
                        marks[-1].add("A")
                else:
                    w = rng.choice(WORDS)
                    w = " " * rng.choice([0, 0, 1, 1, 9]) + w if lines[-1] else w
                    text += w
                    lines[-1] += cells(w)
            steps += feed(text.encode())
            said.append(text)
            # What is written behind it isn't in it
        else:
            cols, high = rng.choice([(rng.randint(2, 60), high), (rng.randint(2, 60), rng.randint(1, 14)), (cols, rng.randint(1, 30))])
            steps += size(cols, high)
            said.append(f"size {cols} x {high}")
        if picked is None and rng.random() < 0.3 and sum(map(len, lines)) > 4:
            # Somebody chooses something in the last rows
            rows = [(n, at + sum(len(r) for r in broken(l, cols)[:i])) for n, l in enumerate(lines) for at in [0] for i, _ in enumerate(broken(l, cols))]
            above = max(0, len(rows) - high)
            shown = rows[above:]
            a = rng.randrange(len(shown)), rng.randint(0, cols)
            b = rng.randrange(len(shown)), rng.randint(0, cols)
            full = len(rows) >= high
            places, into_nothing = [], False
            for y, x in (a, b):
                n, at = shown[y]
                here = [r for r in broken(lines[n], cols)]
                long = len(next(r for i, r in enumerate(here) if sum(map(len, here[:i])) == at))
                places.append((n, at + min(x, long)))
                # What is written there later ends it
                into_nothing |= x > long and n == len(lines) - 1
            # Not into the middle of something wide, and not where nothing is
            if full and not into_nothing and a != b and all(at == len(lines[n]) or lines[n][at] != "" for n, at in places) and places[0] != places[1]:
                # Where the cursor is there can be room below only when nothing has scrolled, which `full` leaves out
                picked = sorted(places)
                steps += choose(CELL, a[1], a[0]) + seen.choose_to(b[1], b[0])
                said.append(f"choose {a} to {b}")
        steps += SHOW + SHOW_ALL + SAY_CHOSEN
        text = ""
        if picked:
            (n0, x0), (n1, x1) = picked
            text = "\n".join("".join(lines[n][x0 if n == n0 else 0:x1 if n == n1 else None]) for n in range(n0, n1 + 1))
        want.append((cols, high, [list(l) for l in lines], [set(m) for m in marks], text))
    return seen.case(steps, *start, hot), want, said


def check(want: tuple, now, all, chosen: bytes, chosen_before: bool) -> str | None:
    cols, high, lines, marks, text = want
    rows = [(r, i == 0, n) for n, l in enumerate(lines) for i, r in enumerate(broken(l, cols))]
    got = ["".join(c.text for c in r.cells if not c.look & seen.SPACER).rstrip() for r in all.rows]
    for k, (r, first, n) in enumerate(rows):
        if k >= len(got) or got[k] != "".join(r).rstrip():
            return f"row {k} is {got[k] if k < len(got) else None!r}, and not {''.join(r)!r}"
        goes_on = k + 1 < len(rows) and not rows[k + 1][1]
        if (all.rows[k].flags & 1 != 0) != goes_on:
            return f"row {k} {'goes' if goes_on else 'does not go'} on"
        if (all.rows[k].flags & 2 != 0) != (first and "A" in marks[n]):
            return f"row {k} has the marks {all.rows[k].flags}"
    if any(got[len(rows):]):
        return f"there is more: {got[len(rows):]}"
    if len(got) > len(rows) and len(got) != high:
        return f"{len(got)} rows, though there's text for {len(rows)}"
    # The cursor is behind the last character
    last = rows[-1][0]
    x, waits = (cols - 1, 1) if len(last) == cols else (len(last), 0)
    if (now.x, now.waits) != (x, waits) or len(got) - high + now.y != len(rows) - 1:
        return f"the cursor is at {now.x}, {now.y}, waits {now.waits}; the last row is {len(last)} long, and is {len(rows)} of {len(got)}"
    if now.text != got[-high:]:
        return f"{now.text} is seen"
    if text and chosen.decode() != "\n".join(l.rstrip() if i < text.count(chr(10)) else l for i, l in enumerate(text.split("\n"))):
        return f"{chosen.decode()!r} is chosen, and not {text!r}"
    return None


def some(seeds: range) -> tuple[int, list]:
    sessions = [one(s) for s in seeds]
    bad = []
    for seed, (_, want, said), (*_, a) in zip(seeds, sessions, player.batch([], [c for c, _, _ in sessions], both=True), strict=True):
        a = seen.read_seen(a)
        for k, w in enumerate(want):
            if what := check(w, *a[3 * k:3 * k + 3], k > 0):
                bad.append((len("".join(said)), f"session {seed}, look {k}, {w[0]} x {w[1]}: {what}\n    {said}"))
                break
    return len(sessions), bad


if __name__ == "__main__":
    import sys
    n = count(20000)
    done = spread(some, [range(int(a), int(a) + 1) for a in sys.argv[1:]] or [range(a, min(a + 500, n)) for a in range(0, n, 500)])
    bad = sorted(b for _, l in done for b in l)
    for _, b in bad[:5]:
        print(b[:1500])
    assert not bad, f"{len(bad)} sessions are wrong"
    print(f"TRM-12 PASS: {n} sessions have the same text in rows of any width")

#!/usr/bin/env python3
"""WP-TRM-08, WP-TRM-09, WP-TRM-10, WP-TRM-25 (AT-TRM-08): the same bytes for this terminal and for that of xterm.js, without a screen: every cell, the cursor, the modes and what has scrolled away have to be the same. What a program sends is made up at random, from everything that
both know."""

import random
import subprocess
import tempfile

import assets
import seen
from seen import feed, view, SHOW, SPACER, USUAL
from suite import Program, ROOT, count, spread

player = Program(ROOT / "tests/term_player.npk")
XTERM = ["node", str(ROOT / "tests/xterm_player.cjs"), str(assets.asset("xterm") / "package/lib-headless/xterm-headless.js")]

WORDS = ["a", "b", "xyz", " ", "  ", "word", "0123456789", "long words that go on and on", "é", "ü", "漢", "字漢", "か", "한", "e\u0301", "│", "─", "ß", "€", "𐍈"]

NARROW = [w for w in WORDS if max(map(ord, w)) < 0x3000 or ord(w[0]) > 0xFFFF]


def number(rng, most: int) -> str:
    return rng.choice(["", "0", "1", "2", "3", str(rng.randint(0, most)), str(rng.randint(0, 3 * most + 9)), "65535", "99999999999"])


def color(rng) -> str:
    which = rng.choice([38, 48])
    return rng.choice([f"{which};5;{rng.randint(0, 255)}", f"{which};2;{rng.randint(0, 255)};{rng.randint(0, 255)};{rng.randint(0, 255)}", f"{which}:5:{rng.randint(0, 255)}", f"{which}:2::1:2:3", f"{rng.choice([30, 40, 90, 100]) + rng.randint(0, 7)}", "39", "49"])


def sgr(rng, lines: bool = True) -> str:
    """Looks. `lines`: with underlines"""
    return "\x1b[" + ";".join(rng.choice([str(rng.choice([0, 1, 2, 3, 5, 7, 8, 9, 22, 23, 25, 27, 28, 29, 53, 55])), color(rng), color(rng), *(["4", "21", "24", f"4:{rng.randint(0, 5)}"] * lines)]) for _ in range(rng.randint(0, 4))) + "m"


def piece(rng, cols: int, rows: int, narrow: bool, saves: bool, tabs: bool) -> str:
    k = rng.random()
    if k < 0.42:
        return "".join(rng.choice(NARROW if narrow else WORDS) for _ in range(rng.randint(1, 6)))
    if k < 0.55:
        return rng.choice(["\r\n", "\r\n", "\n", "\r", "\b", "\t", "\x0b", "\x0c"])
    if k < 0.63:
        return sgr(rng, not saves)
    if k < 0.90:
        final = rng.choice("ABCDEFGHIJKLMPSTXZ`abdef@HHJKrr")
        if final in "Hfr":
            a, b = (rows, cols) if final != "r" else (rows, rows)
            return f"\x1b[{number(rng, a)};{number(rng, b)}{final}"
        # A row that is full, and whose next character will begin another one: whatever erases or moves cells ends that here, as in xterm, and not in xterm.js. So it's ended before
        first = f"\x1b[{rng.randint(1, cols)}G" if final in "JKXP@LMZ" else ""
        if final in "J":
            return f"{first}\x1b[{rng.choice(['', '0', '1', '2', '2'])}J"
        if final in "K":
            return f"{first}\x1b[{rng.choice(['', '0', '1', '2', '7'])}K"
        # xterm.js does these as often as it's told
        if final == "b":
            # As often as there are cells is the most here
            return f"\x1b[{rng.randint(0, cols * rows)}b"
        if final in "STLMZI":
            # SD has no colour there
            return f"{'\x1b[49m' if final == 'T' else first}\x1b[{rng.choice(['', 0, 1, 2, 3, rng.randint(0, 2 * cols)])}{final}"
        return f"{first}\x1b[{number(rng, cols if final in 'CDGIPXZ`a@' else rows)}{final}"
    if k < 0.95:
        # That a row is full and the origin mode are kept with the cursor here, and the row on the screen, as DEC's terminals do it. There it's the row of the text
        save, back = rng.choice([("\x1b7", "\x1b8"), ("\x1b[s", "\x1b[u")])
        # Of underlines it keeps only whether there is one
        return rng.choice([*[f"\x1b[{rng.randint(1, cols)}G{save}{sgr(rng, False)}\x1b[{rng.randint(1, rows)};{rng.randint(1, cols)}Ha{back}"] * (2 * saves), "\x1bD", "\x1bE", "\x1bM", *(["\x1bH", "\x1b[g", "\x1b[3g"] * tabs), "\x1b(0qqx\x1b(B", "\x1b)0\x0eab\x0f", "\x1b[r\x1b[m\x1b#8"])
    return rng.choice([*(["\x1b[?7l", "\x1b[?7h"] if narrow else []), "\x1b[4h", "\x1b[4l", "\x1b[4l", f"\x1b[?6h\x1b[{rng.randint(1, rows)};{rng.randint(1, cols)}Ha\x1b[?6l", "\x1b[20h", "\x1b[20l", "\x1b[20l", "\x1b[?25l", "\x1b[?1h", "\x1b[?2004h", "\x1b=", "\x1b>", "\x1b[!p",
                       *([] if tabs else ["\r\x1b[?1049h", "\x1b[?1049l", "\x1b[?1049l", "\x1b[?1047h", "\x1b[?1047l"]), "\x1b]0;a title\x07", "\x1b]2;another\x1b\\", f"\x1b[{rng.randint(1, cols)}G\x1b[6n", "\x1b[5n", "\x07"])


def one(seed: int) -> tuple[tuple, list[str]]:
    rng = random.Random(seed)
    cols, rows = rng.choice([(rng.randint(2, 12), rng.randint(1, 6)), (rng.randint(8, 30), rng.randint(3, 10))])
    # Each of the two screens has places for tabs of its own there
    pieces, steps, narrow, saves, tabs = [], b"", rng.random() < 0.3, rng.random() < 0.5, rng.random() < 0.5
    other = False
    for _ in range(rng.randint(1, 4)):
        for _ in range(rng.randint(1, 14)):
            p = piece(rng, cols, rows, narrow, saves, tabs)
            # Once more when it's there already clears it in xterm, and does nothing in xterm.js
            while p in (("\r\x1b[?1049h", "\x1b[?1047h") if other else ("\x1b[?1049l",)):
                p = piece(rng, cols, rows, narrow, saves, tabs)
            other = p in ("\r\x1b[?1049h", "\x1b[?1047h") or other and p not in ("\x1b[?1049l", "\x1b[?1047l")
            pieces.append(p)
            steps += feed(pieces[-1].encode())
        steps += SHOW
        if rng.random() < 0.3:
            steps += view(-rng.randint(1, 30)) + SHOW + view(1000)
    return seen.case(steps, cols, rows, rng.choice([0, 1, 5, 40]), 1000), pieces


def differ(mine, its, kept: bool, flowing: bool, narrow: bool, cuts: bool) -> str | None:
    """What is different in the first place. `cuts`: whether cells may have been put into the middle of something wide, whose second half keeps its paper there; `kept`: whether what has scrolled away has to be the same; `flowing`: and where rows go on; `narrow`: nothing is wide, and so the number of rows out of sight isn't a guess"""
    mine.modes &= 8925     # those that can be asked for there
    its.modes &= 8925
    for name in "cols", "x", "y", "waits", "modes", "title", "answers", *(("all_rows", "above") if kept and narrow else ()):
        if getattr(mine, name) != getattr(its, name):
            return f"{name}: {getattr(mine, name)!r} here, {getattr(its, name)!r} there"
    for y, (a, b) in enumerate(zip(mine.rows, its.rows, strict=True)):
        for x, (p, q) in enumerate(zip(a.cells, b.cells, strict=True)):
            # The cell that had no room for something wide is nothing on its paper here, and there it looks like what comes next
            if p.look & SPACER and not (x and a.cells[x - 1].look & 2048):
                p.look, p.ink, p.line, p.link = q.look, q.ink, q.line, q.link
                # Out of sight it isn't kept, and has the paper of what comes next
                if mine.back:
                    p.paper = q.paper
            for c in p, q:
                c.look &= ~seen.KINDS
                # An underline that isn't there has no colour, and nothing of something wide can be left alone
                if not c.look & 1792:
                    c.line = USUAL
            if q.look & SPACER and not p.look & SPACER and p.text == " ":
                q.look &= ~SPACER
            # Of something wide that was cut in two, what is left is only paper here, and there it can have lines and an ink
            if p.text == q.text == " " and p.look == 0:
                q.look, q.ink, q.line = p.look, p.ink, p.line
                if cuts:
                    q.paper = p.paper
            if p != q:
                return f"row {y}, cell {x}: {p} here, {q} there"
        if flowing and a.flags & 1 != b.flags & 1 and y + 1 < len(mine.rows):
            return f"row {y} {'goes' if a.flags & 1 else 'does not go'} on here"
    return None


def xterm(cases: list[tuple]) -> list[tuple]:
    import struct
    with tempfile.NamedTemporaryFile(dir=player.folder) as file:
        for *numbers, data in cases:
            file.write(struct.pack("<7q", len(data), *numbers) + data)
        file.flush()
        out = subprocess.run([*XTERM, file.name], stdout=subprocess.PIPE, check=True).stdout
    answers, at = [], 0
    while at < len(out):
        size = int.from_bytes(out[at:at + 8], "little")
        answers.append(out[at + 40:at + 40 + size])
        at += 40 + size
    return answers


def some(seeds: range) -> tuple[int, int, list[str]]:
    sessions = [one(s) for s in seeds]
    cases = [c for c, _ in sessions]
    bad, broken = [], 0
    for seed, (c, pieces), (*_, a), b in zip(seeds, sessions, player.batch([], cases, both=True), xterm(cases), strict=True):
        if not b:
            broken += 1
            continue
        a, b = seen.read_seen(a), seen.read_seen(b)
        # SU keeps what leaves the screen, as xterm and kitty do, and xterm.js doesn't
        kept = not any(p.startswith("\x1b[") and p.endswith("S") for p in pieces)
        flowing = not any("\x1b" in p and not p.endswith("m") for p in pieces)
        narrow = all(ord(c) < 0x1100 for p in pieces for c in p)
        cuts = not narrow and any(p.startswith("\x1b[") and p.endswith("@") for p in pieces)
        for k, (mine, its) in enumerate(zip(a, b, strict=True)):
            if (kept or not mine.back and not its.back) and (what := differ(mine, its, kept, flowing, narrow, cuts)):
                bad.append((len("".join(pieces)), f"session {seed}, {c[0]} x {c[1]}, rows kept as cells {c[2]}, look {k}: {what}\n    {pieces}\n    here  {mine.text}\n    there {its.text}"))
                break
    return len(sessions), broken, bad


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        seeds = [range(int(a), int(a) + 1) for a in sys.argv[1:]]
    else:
        n = count(40000)
        seeds = [range(a, min(a + 500, n)) for a in range(0, n, 500)]
    done = spread(some, seeds)
    bad = sorted(b for _, _, l in done for b in l)
    for _, b in bad[:8]:
        print(b)
    assert not bad, f"{len(bad)} sessions look different"
    n, broken = sum(n for n, _, _ in done), sum(b for _, b, _ in done)
    assert broken < n / 50, broken
    print(f"TRM-10 PASS: {n - broken} sessions look the same in xterm.js, and {broken} have ended it")

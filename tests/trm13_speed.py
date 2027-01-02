#!/usr/bin/env python3
"""WP-TRM-04, WP-TRM-05, WP-TRM-13, WP-TRM-14 (AT-TRM-03, AT-TRM-11): how fast, and with how much memory.

What a compiler says, with its colours, is made up here: a mebibyte of it, which is read again and again. Measured is the processor's time of the one thread, so that others who use the machine count as little as possible; the best of five runs counts.
But two threads share a core, and a cache. So the numbers of the plan count when nobody else does much, and half of them while others are busy; a machine that isn't known (NPKTERM_ANY_MACHINE=1, as in the CI) has to reach a quarter."""

import os
import random
import struct

from suite import Program, ROOT

MIB = 1 << 20


def corpus(size: int, seed="trm13") -> bytes:
    r = random.Random(seed)
    names = [f"src/{r.choice(['ui', 'app', 'term', 'text', 'host'])}/{w}.npk" for w in ("view", "paint", "layout", "events", "fonts", "shaper", "cells", "scene", "window", "parser")]
    words = "cannot find this name in scope expected type but found value borrow of list element while it is frozen unused result function never fails loop needs bound shift range overflow checked module import private field struct enum variant".split()
    out, total = [], 0
    while total < size:
        k, name, line = r.random(), r.choice(names), r.randint(1, 2000)
        if k < .25:
            s = f"\x1b[1;31merror\x1b[0m\x1b[1m[NITPICK-TYPE-{r.randint(1, 120):03}]\x1b[0m {name}:{line}:{r.randint(1, 120)}: " + " ".join(r.choices(words, k=r.randint(4, 12)))
        elif k < .45:
            s = f"  \x1b[34m{line:5} |\x1b[0m     " + " ".join(r.choices(words, k=r.randint(4, 9))) + f"(\x1b[33m{r.randint(0, 99999)}\x1b[0m);"
        elif k < .6:
            s = f"  \x1b[34m      |\x1b[0m " + " " * r.randint(4, 30) + "\x1b[1;32m" + "^" * r.randint(1, 20) + "\x1b[0m " + " ".join(r.choices(words, k=3))
        else:
            s = f"[{r.randint(1, 999):3}/999] \x1b[36mnpkc\x1b[0m --extra-picky=no-wildx {name} -o build/{r.getrandbits(40):010x}.ll \x1b[32mok\x1b[0m {r.randint(1, 9999)} ms"
        out.append(s.encode() + b"\r\n")
        total += len(out[-1])
    return b"".join(out)[:size]


if __name__ == "__main__":
    player = Program(ROOT / "tests/speed_player.npk")
    share = .25 if os.environ.get("NPKTERM_ANY_MACHINE") else .5 if os.getloadavg()[0] > os.cpu_count() / 2 else 1
    text = corpus(MIB)
    runs = [struct.unpack("<9q", player.batch([], [(120, 40, 512, 100000, 1 << 26, 64, text)])[0][4]) for _ in range(5)]
    parsed, fed = (64 * 1e9 / min(r[i] for r in runs) for i in (0, 2))
    print(f"trm13: {parsed:.0f} MiB/s are read, and {fed:.0f} MiB/s with everything that they do")
    # As many lines as it keeps, all of them different, with one word that is rare
    r, lines = random.Random(3), corpus(10 * MIB, "lines").split(b"\r\n")[:102048]
    lines = [line.replace(b"ok", b"sentinel") if r.random() < .001 else line for line in lines]
    want = sum(line.count(b"sentinel") for line in lines[-(100000 + 40):])
    data = b"\r\n".join(lines)
    runs = [struct.unpack("<9q", player.batch([], [(120, 40, 512, 100000, 1 << 26, 1, data)])[0][4]) for _ in range(5)]
    memory, rows, found = runs[0][3], runs[0][4], runs[0][6]
    search, worst = (min(r[i] for r in runs) / 1e6 for i in (5, 7))
    packing = len(data) * 1e9 / min(r[8] for r in runs) / MIB
    print(f"trm13: {len(lines):,} lines, {rows:,} rows, in {memory / MIB:.1f} MiB, and {packing:.0f} MiB/s are packed when there's time; a word is found {found} times in {search:.0f} ms, and any place is there in {worst:.2f} ms")
    assert rows >= 100000 and abs(found - want) <= 4, (rows, found, want)
    assert memory < 16 * MIB
    assert parsed > 500 * share and fed > 100 * share, "too slow"
    assert search < 100 / share and worst < 1 / share, "too slow"
    print(f"TRM-13 PASS: fast enough, and small enough{'' if share == 1 else f' (against {share} of the limits)'}")

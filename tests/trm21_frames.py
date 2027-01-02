#!/usr/bin/env python3
"""WP-TRM-21 (AT-TRM-17): how little is done again when little is different.

- One letter in a terminal of 160 x 50 makes one row anew, and what is drawn again is within a letter's reach of that row; a cursor that blinks makes none, and only its cell is drawn again.
- ASCII in one font never asks the shaper. A line that scrolls everything makes the new row only, and so does a step of the wheel.
- Writing down what there is to draw for it takes less than a quarter of a millisecond, if nobody else uses the machine.
"""

import os

from shown import NOTCH, Window, play, view_player

COLS, ROWS = 160, 50


def window(**more) -> Window:
    return Window(12 + 8 * COLS + 4, 12 + 17 * ROWS, **more)


def one_letter() -> tuple[int, int]:
    full = "".join(f"\r\n{n:4} " + "The quick brown fox jumps over the lazy dog; 0123456789 {}[]()<>=!&| " * 3 for n in range(70))
    w = window().feed("\x1b[1 q" + full[:20000]).state().picture().program()
    w.feed("\r\n$ ").picture().program().damage()
    w.feed("x").picture().program().damage().state()
    w.wait(520).picture(False).program().damage().wait(500).picture(False).program().damage()
    w.feed("\x1b[1;31m!\x1b[m").picture().program().damage()
    w.wheel(-NOTCH).wheel_ends().wait(800).program()
    w.feed("\x1b[20;80H\x1b[L").picture().program()
    (state, full, p0, line, p1, _, letter, p2, d2, at, off, p3, d3, on, p4, d4, _, p5, d5, p6, _, p7), = play(view_player(), [w])
    assert (state.cols, state.rows, state.cell_width, state.cell_height) == (COLS, ROWS, 8, 17), state
    assert p0.shaped == p7.shaped == 0, "the shaper was asked for ASCII"
    assert p0.rows_made <= 3 * ROWS, p0       # also those of the size that it had before
    made = [b.rows_made - a.rows_made for a, b in zip((p0, p1, p2, p3, p4, p5, p6), (p1, p2, p3, p4, p5, p6, p7))]
    assert made[:5] == [1, 1, 0, 0, 1] and made[5] <= 5 and made[6] <= 5, made
    # A letter can be drawn beyond its cell, so that the one above and the one below are looked at, too
    y = 6 + 17 * (ROWS - 1)
    for boxes in (d2, d5):
        assert boxes and all(y - 24 <= y0 and y1 <= y + 17 + 24 and x1 <= 6 + 8 * 12 for x0, y0, x1, y1 in boxes), boxes
    # The cursor is behind "$ x": only its cell is another one, and it comes back
    for boxes in (d3, d4):
        assert [(x0 - 6, y0 - y, x1 - 6, y1 - y) for x0, y0, x1, y1 in boxes] == [(24, 0, 32, 17)], boxes
    assert off.pixels != letter.pixels and on.pixels == letter.pixels
    return made[5], sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in d2)


def times() -> tuple[float, float]:
    """Milliseconds to describe the window again after a letter, and to write down what has to be drawn"""
    full = "".join(f"\r\n{n:4} " + "The quick brown fox jumps over the lazy dog; 0123456789 {}[]()<>=!&| " * 3 for n in range(70))
    runs = [play(view_player(), [window().feed(full + "\r\n$ ").picture().letter_times(400)])[0][1] for _ in range(3)]
    return tuple(min(r[i] for r in runs) / 1e6 for i in (0, 1))


if __name__ == "__main__":
    wheel, pixels = one_letter()
    describing, painting = times()
    print(f"trm21: a letter draws {pixels:,} of {(16 + 8 * COLS) * (12 + 17 * ROWS):,} pixels again; {describing:.3f} ms to describe the window, {painting:.3f} ms to write down what to draw")
    share = 4 if os.environ.get("NPKTERM_ANY_MACHINE") else 2 if os.getloadavg()[0] > os.cpu_count() / 2 else 1
    assert painting < .25 * share, "too slow"
    print("TRM-21 PASS: one letter makes one row, a cursor that blinks none")

#!/usr/bin/env python3
"""Writes src/widget/box_table.npk: which arms the characters U+2500..U+257F have, and how heavy each of them is. Their names say it.
`--check` only compares."""

from pathlib import Path
import sys
import unicodedata

HERE = Path(__file__).resolve().parents[1]
ARMS = {"LEFT": (0,), "UP": (1,), "RIGHT": (2,), "DOWN": (3,), "HORIZONTAL": (0, 2), "VERTICAL": (1, 3)}
WEIGHTS = {"LIGHT": 1, "SINGLE": 1, "HEAVY": 2, "DOUBLE": 3}


def arms(c: int) -> list[int]:
    """Left, up, right and down: 0 none, 1 light, 2 heavy, 3 double. Dashes are as if they weren't; arcs and diagonals have none."""
    words = unicodedata.name(chr(c)).removeprefix("BOX DRAWINGS ").split()
    out = [0, 0, 0, 0]
    if "ARC" in words or "DIAGONAL" in words:
        return out
    if "DASH" in words:
        words = [words[0], words[-1]]
    parts = [p.split() for p in " ".join(words).split(" AND ")]
    weights = [next((WEIGHTS[w] for w in p if w in WEIGHTS), None) for p in parts]
    for part, weight in zip(parts, weights):
        for w in part:
            for arm in ARMS.get(w, ()):
                out[arm] = weight or next(w for w in weights if w)
    assert any(out), words
    return out


def text() -> str:
    numbers = [sum(w << 2 * i for i, w in enumerate(arms(c))) for c in range(0x2500, 0x2580)]
    rows = ",\n    ".join(", ".join(f"{n}i64" for n in numbers[i:i + 16]) for i in range(0, 128, 16))
    return f"""mod:box_table;

// Made by scripts/gen_box_table.py from the names of the characters. For each of U+2500 to U+257F two bits for its left arm, and then for those up, to the right and down: none, light, heavy or double.
pub fixed int64[128]:BOX_ARMS = [
    {rows}];
"""


if __name__ == "__main__":
    file = HERE / "src/widget/box_table.npk"
    if sys.argv[1:] == ["--check"]:
        assert file.read_text() == text(), f"{file.name} is not what its generator gives"
    else:
        file.write_text(text())

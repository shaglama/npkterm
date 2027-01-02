#!/usr/bin/env python3
"""Writes src/term/width_table.npk: how many cells of a terminal a character takes, by Unicode 18.0.0.

    scripts/gen_width_table.py [--check] UCD_FOLDER

None for marks that don't stand alone, for what is only there to control something, and for the vowels and last consonants of Hangul; two for what East
Asia writes wide and for what is a picture by itself; and else one. A fourth kind is one cell, and two when U+FE0F behind it asks for a picture. With
--check nothing is written, and a table that is another one than that in the repository is an error."""

import hashlib
from pathlib import Path
import sys

OUT = Path(__file__).resolve().parents[1] / "src/term/width_table.npk"
SUMS = {
    "EastAsianWidth.txt": "a0cf29eacd00cfcaec4381c6b7c281685f18dbb4e7ff82b4076ccb342ca839aa",
    "extracted/DerivedGeneralCategory.txt": "d6b151d2d40ee9b1876d26f417980f45ffae47b6055ccf7203cb31f07a030f94",
    "emoji/emoji-data.txt": "80d00f8e616a0ef27fd6b8de3b758c06383b5d917e2977709578e68baf733bf1",
}
TOP = 0x20000           # from here on planes 2 and 3 are wide, and nothing else is but the marks of plane 14
BLOCK = 128


def rows(path: Path):
    """(first, last, value, ...) of each line"""
    for line in path.read_text().splitlines():
        cells = [cell.strip() for cell in line.partition("#")[0].split(";")]
        if len(cells) > 1:
            first, _, last = cells[0].partition("..")
            yield int(first, 16), int(last or first, 16), *cells[1:]


def widths(folder: Path) -> list[int]:
    """0, 1 or 2, and 3 for what is a picture with U+FE0F"""
    for name, digest in SUMS.items():
        found = hashlib.sha256((folder / name).read_bytes()).hexdigest()
        assert found == digest, f"{name} has SHA-256 {found}"
    emoji, width = set(), [1] * 0x110000
    for first, last, kind in rows(folder / "emoji/emoji-data.txt"):
        if kind in ("Emoji", "Emoji_Presentation"):
            for c in range(first, last + 1):
                if kind == "Emoji":
                    emoji.add(c)
                else:
                    width[c] = 2
    # What isn't in the file is narrow, but for these, as the file itself says
    for first, last in (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0x20000, 0x2FFFD), (0x30000, 0x3FFFD):
        width[first:last + 1] = [2] * (last + 1 - first)
    for first, last, kind, *_ in rows(folder / "EastAsianWidth.txt"):
        if kind in ("W", "F"):
            width[first:last + 1] = [2] * (last + 1 - first)
    for c in emoji:
        if width[c] == 1:
            width[c] = 3
    for first, last, kind in rows(folder / "extracted/DerivedGeneralCategory.txt"):
        if kind in ("Mn", "Me", "Cf"):
            for c in range(first, last + 1):
                if c != 0xAD:
                    width[c] = 0
    width[0x1160:0x1200] = [0] * 0xA0
    width[0xD7B0:0xD7C7] = [0] * 0x17
    width[0xD7CB:0xD7FC] = [0] * 0x31
    # Regional indicators are letters, and only two of them are a flag
    width[0x1F1E6:0x1F200] = [1] * 26
    return width


def main() -> None:
    check = "--check" in sys.argv
    width = widths(Path([a for a in sys.argv[1:] if a != "--check"][0]))
    for c in range(TOP, 0x110000):
        # The same rule stands in width_of
        assert width[c] == (2 if c < 0x40000 and c & 0xFFFF < 0xFFFE else 0 if 0xE0000 < c < 0xE01F0 and width[c] == 0 else 1), hex(c)
    blocks, first = [], []
    for at in range(0, TOP, BLOCK):
        words = tuple(sum(width[at + k + i] << (2 * i) for i in range(16)) for k in range(0, BLOCK, 16))
        if words not in blocks:
            blocks.append(words)
        first.append(blocks.index(words))
    assert len(blocks) < 256

    def table(name: str, kind: str, values: list[int]) -> str:
        suffix = {"uint8": "u8", "uint32": "u32"}[kind]
        lines = [", ".join(f"{v}{suffix}" for v in values[i:i + 16 if kind == "uint8" else i + 8]) for i in range(0, len(values), 16 if kind == "uint8" else 8)]
        return f"fixed {kind}[{len(values)}]:{name} = [\n    " + ",\n    ".join(lines) + "\n];\n"
    flat = [w for b in blocks for w in b]
    marks = [(a, b) for a, b in ((0xE0001, 0xE0001), (0xE0020, 0xE007F), (0xE0100, 0xE01EF))]
    assert all(width[c] == (0 if any(a <= c <= b for a, b in marks) else 1) for c in range(0xE0000, 0xE1000))
    text = f"""mod:width_table;

// How many cells a character takes, by Unicode 18.0.0. Written by scripts/gen_width_table.py, which says what the rules are.
//
// {len(first)} numbers say which block of {BLOCK} characters a character is in, and each block has two bits for each of them: 0, 1 or 2 cells, or 3 for one cell that U+FE0F makes two.
{table("WHICH", "uint8", first)}{table("CELLS", "uint32", flat)}
pub fixed uint8:CAN_BE_PICTURE = 3u8;
// 0 to 2, or CAN_BE_PICTURE
pub func:cells_of = uint8(uint32:c) never fails {{
    if (c >= {TOP}u32) {{
        if (c >= 262144u32) {{ pass is ((c == 917505u32) || ((c >= 917536u32) && (c <= 917631u32)) || ((c >= 917760u32) && (c <= 917999u32))) : 0u8 : 1u8; }}
        pass is ((c & 65535u32) < 65534u32) : 2u8 : 1u8;
    }}
    int64:i = c => int64;
    uint32:w = CELLS[((WHICH[i / {BLOCK}i64] => int64) * 8i64) + ((i % {BLOCK}i64) / 16i64)];
    pass ((w >> ((2i64 * (i % 16i64)) =>! uint32)) & 3u32) =>! uint8;
}};
"""
    if check:
        assert OUT.read_text() == text, f"{OUT.name} isn't what this script writes"
    else:
        OUT.write_text(text)
    print(f"{len(blocks)} blocks, {len(text)} bytes")


if __name__ == "__main__":
    main()

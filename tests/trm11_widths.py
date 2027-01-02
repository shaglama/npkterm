#!/usr/bin/env python3
"""WP-TRM-11 (AT-TRM-09): how many cells a text takes, and what stands in each of them.

- Every line of Unicode's own file of characters that belong together has as many cells with something in them as it has parts.
- Every character that East Asia writes wide takes two cells, and no mark that stands on another character takes one.
- Texts of many scripts, each with the width that it has to have.
- Something wide that is half written over is gone, and one that has no room at the end of a row goes to the next one.
"""

import ctypes
import locale
import subprocess
import sys
import unicodedata

import assets
import seen
from seen import feed, SHOW, SPACER, WIDE
from suite import Program, ROOT

UCD = assets.asset("ucd")
player = Program(ROOT / "tests/term_player.npk")


def all_of(texts: list[str], cols=80, rows=3) -> list[seen.Seen]:
    return [seen.read_seen(a[4])[0] for a in player.batch([], [seen.case(feed(t.encode()) + SHOW, cols=cols, rows=rows) for t in texts])]


def parts(s: seen.Seen) -> list[str]:
    """The clusters in the first row, up to the cursor"""
    return [c.text for c in s.rows[0].cells[:s.x] if not c.look & SPACER]


def together() -> int:
    """GraphemeBreakTest.txt"""
    texts, wants = [], []
    for line in (UCD / "auxiliary/GraphemeBreakTest.txt").read_text().splitlines():
        line = line.partition("#")[0].split()
        if not line:
            continue
        want = ["".join(chr(int(c, 16)) for c in part.replace("\u00d7", " ").split()) for part in " ".join(line).split("\u00f7") if part.strip()]
        if any(unicodedata.category(c) in ("Cc", "Zl", "Zp") for w in want for c in w):
            continue            # those that control something aren't written
        texts.append("".join(want))
        wants.append(want)
    n = 0
    for text, want, s in zip(texts, wants, all_of(texts)):
        got = parts(s)
        # What has no width of its own stands with what is before it, and alone in no cell at all
        visible = []
        for w in want:
            if WIDTH(w) == 0 and visible:
                visible[-1] += w
            elif WIDTH(w):
                visible += cells_of(w)
        assert len(got) == len(visible) and s.x == sum(map(WIDTH, visible)), (text.encode("unicode_escape"), got, visible, s.x)
        n += 1
    return n


def rows_of(name: str):
    for line in (UCD / name).read_text().splitlines():
        cells = [c.strip() for c in line.partition("#")[0].split(";")]
        if len(cells) > 1:
            a, _, b = cells[0].partition("..")
            yield int(a, 16), int(b or a, 16), cells[1]


CATEGORY = {c: k for a, b, k in rows_of("extracted/DerivedGeneralCategory.txt") for c in range(a, b + 1)}
PICTURES = {c for a, b, k in rows_of("emoji/emoji-data.txt") if k == "Emoji" for c in range(a, b + 1)}
WIDE_ONES = {c for a, b, k in rows_of("EastAsianWidth.txt") if k in "WF" for c in range(a, b + 1)}


def WIDTH(cluster: str) -> int:
    """Of one cluster, as a model says: that of its first character that has one, and two when there's another one with cells of its own behind it"""
    n = 0
    for c in map(ord, cluster):
        if CATEGORY.get(c) in ("Mn", "Me", "Cf") and c != 0xad or 0x1160 <= c < 0x1200 or 0xd7b0 <= c < 0xd800 and c in CATEGORY:
            n += c == 0xfe0f and n == 1 and ord(cluster[0]) in PICTURES
            continue
        n += 2 if c in WIDE_ONES else 1
    return min(n, 2)


def cells_of(cluster: str) -> list[str]:
    """Letters of India with their vowels, where two cells aren't enough"""
    out = [""]
    for c in cluster:
        if WIDTH(out[-1]) == 2 and WIDTH(c) == 1 and ord(c) not in PICTURES and ord(cluster[0]) not in PICTURES | WIDE_ONES:
            out.append("")
        out[-1] += c
    return out


def single() -> int:
    """Each character by itself, between two letters"""
    some = sorted(c for c in CATEGORY if CATEGORY[c] not in ("Cc", "Cs", "Cn", "Co", "Cf", "Zl", "Zp") and (c < 0x3400 or c > 0x1f000 or c % 97 == 0 or 0xa000 <= c < 0xab00 or 0xf900 <= c < 0x10000)
                  and not 0x20000 < c < 0x3fff0)
    texts = ["a" + chr(c) + "b" for c in some]
    for t, s in zip(texts, all_of(texts)):
        want = WIDTH(t[:2]) if CATEGORY[ord(t[1])] == "Mc" or "\U0001f3fb" <= t[1] <= "\U0001f3ff" else 1 + WIDTH(t[1])
        assert s.x == want + 1, (hex(ord(t[1])), s.x - 1, want)
    return len(texts)


def as_the_system(texts: list[str]) -> int:
    """A shell counts cells with wcwidth, and so the cursor is where it thinks that it is. Lines of several languages, as somebody would write them"""
    locale.setlocale(locale.LC_ALL, "C.UTF-8")
    libc = ctypes.CDLL(None)
    words = [w for t in texts for w in t.split()]
    for w, s in zip(words, all_of(words)):
        want = [libc.wcwidth(ord(c)) for c in w]
        assert s.x == sum(want), (w, w.encode("unicode_escape"), s.x, want)
    return len(words)


LINES = ["The quick brown fox jumps over the lazy dog, 42 times.", "\u0417\u0434\u0440\u0430\u0432\u0441\u0442\u0432\u0443\u0439, \u043c\u0438\u0440", "\u4f60\u597d\uff0c\u4e16\u754c\u3002", "\u3053\u3093\u306b\u3061\u306f \u4e16\u754c", "\uc548\ub155\ud558\uc138\uc694 \uc138\uacc4",
         "\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35 \u0e42\u0e25\u0e01 \u0e17\u0e33 \u0e01\u0e33\u0e25\u0e31\u0e07 \u0e19\u0e49\u0e33", "\u0928\u092e\u0938\u094d\u0924\u0947 \u0926\u0941\u0928\u093f\u092f\u093e \u0939\u093f\u0928\u094d\u0926\u0940", "\u0bb5\u0ba3\u0b95\u0bcd\u0b95\u0bae\u0bcd \u0b89\u0bb2\u0b95\u0bae\u0bcd \u0ba4\u0bae\u0bbf\u0bb4\u0bcd",
         "\u09a8\u09ae\u09b8\u09cd\u0995\u09be\u09b0 \u09ac\u09be\u0982\u09b2\u09be", "\u0645\u0631\u062d\u0628\u0627 \u0628\u0627\u0644\u0639\u0627\u0644\u0645", "\u05e9\u05b8\u05c1\u05dc\u05d5\u05b9\u05dd \u05e2\u05d5\u05dc\u05dd", "\u03b3\u03b5\u03b9\u03ac \u03c3\u03bf\u03c5 \u03ba\u03cc\u03c3\u03bc\u03b5", "Vi\u1ec7t Nam, pho\u031b\u0309, na\u0308ive"]


TABLE = [
    (1, "a ~ @ \u00a0 \u00e9 \u00df \u0416 \u03a9 \u05d0 \u0627 \u0905 \u0e01 \u10d0 \u13a0 \u16a0 \u2190 \u2500 \u2588 \u2800 \u20ac \u2122 \u0141 \u0259 \u02c8 \u1e9e \u2026 \u201c \u2013 \ue0b0 \ufffd \uff66 \uffe8 \U00010330 \U0001d400 \U0001f130"),
    (1, "e\u0301 a\u0308\u0323 o\u0302\u0301 \u0915\u094d \u0e01\u0e34 \u0e19\u0e49 \u05d1\u05b0 \u0628\u064e a\u200d a\ufe0e x\u20dd \u0b95\u0bcd \u0928\u0941"),
    (2, "\u0928\u093f \u0915\u094d\u0937 \u0e01\u0e33 \u0e99\u0eb3 \u0b95\u0bbe \u0995\u09c0 \u0d15\u0d4d\u0d37"),
    (2, "\u4e00 \u6f22 \u3042 \u30a2 \uac00 \u3000 \uff21 \uff01 \u3001 \u300c \U00020000 \U0002a6df \u2f00 \u3105 \ua000 \u1100 \ufe30 \u231a \u23e9 \u2614 \u26a1 \u2b50 \U0001f004"),
    (2, "\u1100\u1161 \u1112\u1161\u11ab \uac00\u11a8 \u304b\u3099 \u30cf\u309a \u6f22\U000e0100"),
    (2, "\U0001f600 \U0001f468 \U0001f44d\U0001f3fd \U0001f468\u200d\U0001f469\u200d\U0001f467\u200d\U0001f466 \U0001f3f3\ufe0f\u200d\U0001f308 \U0001f9d1\U0001f3fe\u200d\U0001f4bb \U0001f1e9\U0001f1ea \U0001f1ef\U0001f1f5 \U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f"),
    (2, "\u2764\ufe0f \u263a\ufe0f \u2602\ufe0f \u2708\ufe0f 1\ufe0f\u20e3 #\ufe0f\u20e3 \u00a9\ufe0f \u2122\ufe0f"),
    (1, "\u2764 \u263a \u2602 \u2708 \u2764\ufe0e")]


def table() -> int:
    rows = [(n, t) for n, texts in TABLE for t in (texts.split(" ") if texts else []) if t]
    for (n, t), s in zip(rows, all_of([t for _, t in rows])):
        assert s.x == n and parts(s) == [t], (t.encode("unicode_escape"), s.x, n, parts(s))
    # Without anything before it a mark has nowhere to stand
    (s,) = all_of(["\u0301x"])
    assert s.x == 1 and s.rows[0].text.strip() in ("x", "\u0301x"), s.rows[0].text
    return len(rows)


def halves() -> None:
    for what, want in (("\x1b[1;2Hx", "ax b"), ("\x1b[1;3Hx", "a xb"), ("\x1b[1;2H\x1b[X", "a  b"), ("\x1b[1;3H\x1b[X", "a  b"), ("\x1b[1;3H\x1b[P", "a b"), ("\x1b[1;3H\x1b[@", "a   b"), ("\x1b[1;3H\u6f22", "a \u6f22"), ("\x1b[1;2H\u6c49", "a\u6c49b")):
        (s,) = all_of(["a\u6f22b" + what])
        assert s.rows[0].text.rstrip() == want, (what, s.rows[0].text)
        for x, c in enumerate(s.rows[0].cells):
            assert bool(c.look & WIDE) == (x + 1 < 80 and bool(s.rows[0].cells[x + 1].look & SPACER)), (what, x)
    wraps, cut = all_of(["abcd\u6f22e", "\x1b[?7labcd\u6f22e"], cols=5)
    assert [r.text.rstrip() for r in wraps.rows[:2]] == ["abcd", "\u6f22e"], wraps.text
    assert cut.rows[0].text == "abcde" and cut.y == 0, cut.text
    (s,) = all_of(["\u6f22"], cols=1)
    assert s.cols == 1


if __name__ == "__main__":
    subprocess.run([sys.executable, "-B", ROOT / "scripts/gen_width_table.py", "--check", UCD], check=True)
    halves()
    print(f"TRM-11 PASS: {together()} lines of GraphemeBreakTest, {table() + as_the_system(LINES)} texts and {single():,} characters take as many cells as they should")

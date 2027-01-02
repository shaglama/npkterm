#!/usr/bin/env python3
"""WP-TRM-15, WP-TRM-16 (AT-TRM-12): what a program gets for a key, for the mouse, and for a window that somebody uses.

- Every key that terminfo's xterm-256color names gives what stands there.
- The protocol's own tables: Enter, Escape, Backspace, Tab and Space with every modifier, and what Ctrl makes of each character.
- Keys made up at random, with all 32 sets of flags that a program can ask for: what comes out is read back as the protocol says, and it's the key that somebody has pressed. No two different keys look the same once a program has asked for that.
- The mouse in all four ways, up to the 223rd cell and behind it.
"""

import random
import re
import subprocess

import seen
from seen import ALT, CAPS, CTRL, MOUSE_DOWN, MOUSE_MOVE, MOUSE_UP, NUM, PRESS, RELEASE, REPEAT, SHIFT, SUPER, feed, focus, key, mouse, wheel, written
from suite import Program, ROOT, count, spread

player = Program(ROOT / "tests/term_player.npk")


def play(steps: list[bytes], cols=80, rows=24) -> list[bytes]:
    """What the program gets for each step that is a key or something like it"""
    return seen.read_seen(player.batch([], [seen.case(b"".join(steps), cols, rows)], both=True)[0][-1])


def same(checks: list[tuple], before: bytes = b"") -> int:
    """Each check: what it's called, the steps, and what the last one of them has to give"""
    steps = [b"".join(c[1:-1]) for c in checks]
    got = play([before + feed(b""), *steps])
    at = 0
    for name, *mine, want in checks:
        n = sum(len([1 for _ in parts(s)]) for s in mine)
        at += n
        assert got[at - 1] == want, (name, got[at - 1], want)
    assert at == len(got)
    return len(checks)


def parts(steps: bytes):
    """The steps in it that answer"""
    at = 0
    while at < len(steps):
        n = int.from_bytes(steps[at + 1:at + 5], "little")
        if steps[at] in b"kmiwo":
            yield steps[at]
        at += 5 + n


BACKSPACE, TAB, BACK_TAB, ENTER, ESCAPE, SPACE = 0xFF08, 0xFF09, 0xFE20, 0xFF0D, 0xFF1B, 0x20
HOME, LEFT, UP, RIGHT, DOWN, PAGE_UP, PAGE_DOWN, END, BEGIN = range(0xFF50, 0xFF59)
INSERT, MENU, DELETE, F1 = 0xFF63, 0xFF67, 0xFFFF, 0xFFBE
PAD = {0xFF95: HOME, 0xFF96: LEFT, 0xFF97: UP, 0xFF98: RIGHT, 0xFF99: DOWN, 0xFF9A: PAGE_UP, 0xFF9B: PAGE_DOWN, 0xFF9C: END, 0xFF9D: BEGIN, 0xFF9E: INSERT, 0xFF9F: DELETE, 0xFF8D: ENTER}


def set_flags(n: int) -> bytes:
    return feed(f"\x1b[={n}u".encode())


# --- What terminfo promises
def terminfo() -> int:
    text = subprocess.run(["infocmp", "-1x", "xterm-256color"], capture_output=True, text=True, check=True).stdout
    caps = {m[1]: m[2].replace(r"\E", "\x1b").replace("^?", "\x7f").encode() for m in re.finditer(r"^\t(k\w+)=(\S+),$", text, re.M)}
    plain = {"kcuu1": UP, "kcud1": DOWN, "kcuf1": RIGHT, "kcub1": LEFT, "khome": HOME, "kend": END, "kich1": INSERT, "kdch1": DELETE, "kpp": PAGE_UP, "knp": PAGE_DOWN, "kbs": BACKSPACE, "kbeg": BEGIN}
    checks = [(name, key(sym), caps.pop(name)) for name, sym in plain.items()]
    checks.append(("kcbt", key(BACK_TAB, TAB, mods=SHIFT), caps.pop("kcbt")))
    by = {"": SHIFT, "3": ALT, "4": ALT | SHIFT, "5": CTRL, "6": CTRL | SHIFT, "7": CTRL | ALT}
    shifted = {"kDC": DELETE, "kEND": END, "kHOM": HOME, "kIC": INSERT, "kLFT": LEFT, "kNXT": PAGE_DOWN, "kPRV": PAGE_UP, "kRIT": RIGHT, "kUP": UP, "kDN": DOWN}
    for name, sym in shifted.items():
        for n, mods in by.items():
            if name + n in caps:
                checks.append((name + n, key(sym, mods=mods), caps.pop(name + n)))
    checks += [("kri", key(UP, mods=SHIFT), caps.pop("kri")), ("kind", key(DOWN, mods=SHIFT), caps.pop("kind"))]
    # Sixty-three keys with an F are twelve: by themselves, with Shift, Ctrl, both, Alt, and Alt and Shift
    for n in range(1, 64):
        checks.append((f"kf{n}", key(F1 + (n - 1) % 12, mods=[0, SHIFT, CTRL, CTRL | SHIFT, ALT, ALT | SHIFT][(n - 1) // 12]), caps.pop(f"kf{n}")))
    checks += [("kxIN", focus(False), focus(True), caps.pop("kxIN")), ("kxOUT", focus(False), caps.pop("kxOUT"))]
    # The rest is the number block in a way that nobody has asked for: its keys are like the others, so that they work where nobody knows about that
    left = {n for n in caps if not re.fullmatch(r"k[abc][123]|kent|kmous|kp(ADD|CMA|DIV|DOT|MUL|SUB|ZRO|5)", n)}
    assert not left, left
    checks += [(hex(pad), key(pad), play([feed(b"\x1b[?1h"), key(other)])[0]) for pad, other in PAD.items()]
    return same(checks, feed(b"\x1b[?1h\x1b=\x1b[?1004h"))


# --- The protocol's tables
TABLE = """
Enter     | 0d | 0d | 1b 0d | 0d     | 0d     | 1b 0d     | 1b 0d
Escape    | 1b | 1b | 1b 1b | 1b     | 1b     | 1b 1b     | 1b 1b
Backspace | 7f | 08 | 1b 7f | 7f     | 08     | 1b 7f     | 1b 08
Tab       | 09 | 09 | 1b 09 | 1b5b5a | 1b5b5a | 1b 1b5b5a | 1b 09
Space     | 20 | 00 | 1b 20 | 20     | 00     | 1b 20     | 1b 00
"""
CONTROLS = {" ": 0, "/": 31, "0": 48, "1": 49, "2": 0, "3": 27, "4": 28, "5": 29, "6": 30, "7": 31, "8": 127, "9": 57, "?": 127, "@": 0, "[": 27, "\\": 28, "]": 29, "^": 30, "_": 31, "~": 30, ";": 59, ",": 44, "=": 61} | {chr(97 + i): 1 + i for i in range(26)}


def tables() -> int:
    syms = {"Enter": ENTER, "Escape": ESCAPE, "Backspace": BACKSPACE, "Tab": TAB, "Space": SPACE}
    checks = []
    for line in TABLE.strip().splitlines():
        name, *cells = (x.strip() for x in line.split("|"))
        for mods, cell in zip((0, CTRL, ALT, SHIFT, CTRL | SHIFT, ALT | SHIFT, CTRL | ALT), cells):
            for locks in (0, CAPS, NUM | CAPS):
                text = " " if name == "Space" and not mods & (CTRL | ALT) else ""
                checks.append((f"{name} {mods}", key(syms[name], mods=mods | locks, text=text), bytes.fromhex(cell)))
    for c, byte in CONTROLS.items():
        checks += [(f"Ctrl+{c}", key(ord(c), mods=CTRL), bytes([byte])), (f"Ctrl+Alt+{c}", key(ord(c), mods=CTRL | ALT), b"\x1b" + bytes([byte]))]
    # Ctrl and a letter with Shift, and where C writes с; text as it is; Alt and something that isn't ASCII; Super writes nothing
    cyrillic = 0x6D3
    checks += [("Ctrl+Shift+C", key(ord("C"), ord("c"), mods=CTRL | SHIFT), b"\x03"), ("Ctrl+с", key(cyrillic, cyrillic, ord("c"), mods=CTRL), b"\x03"), ("Ctrl+ä", key(0xE4, mods=CTRL), "ä".encode()),
               ("ф", key(0x1000444, text="ф"), "ф".encode()), ("Alt+ф", key(0x1000444, mods=ALT), "\x1bф".encode()), ("Alt+Shift+a", key(ord("A"), ord("a"), mods=ALT | SHIFT), b"\x1bA"),
               ("Super+a", key(ord("a"), mods=SUPER), b""), ("€ with AltGr", key(0x20AC, ord("e"), text="€"), "€".encode()), ("two keys", key(0x1000000, 0, 0, text="é"), "é".encode()), ("an input method", written("漢字"), "漢字".encode()),
               ("7 with Num Lock", key(0xFFB7, text="7", mods=NUM), b"7"), ("Menu", key(MENU), b"\x1b[29~"), ("F13", key(F1 + 12), b"\x1b[25~"), ("F20", key(F1 + 19), b"\x1b[34~"), ("F21", key(F1 + 20), b""),
               ("Shift", key(0xFFE1), b""), ("louder", key(0x1008FF13), b""), ("let go", key(ord("a"), how=RELEASE), b""), ("let go", key(UP, how=RELEASE), b""), ("again", key(UP, how=REPEAT), b"\x1b[A"), ("again", key(ord("a"), how=REPEAT, text="a"), b"a")]
    return same(checks)


# --- Kitty's, by what its text says in so many words
def examples() -> int:
    shift_l, ctrl_l, ctrl_r, caps, num = 0xFFE1, 0xFFE3, 0xFFE4, 0xFFE5, 0xFF7F
    n = 0
    for flags, checks in {
        1: [("Escape", key(ESCAPE), b"\x1b[27u"), ("Ctrl+c", key(ord("c"), mods=CTRL | NUM), b"\x1b[99;5u"), ("Ctrl+Shift+a", key(ord("A"), ord("a"), mods=CTRL | SHIFT), b"\x1b[97;6u"), ("Alt+[", key(ord("["), mods=ALT), b"\x1b[91;3u"),
            ("Enter", key(ENTER, mods=NUM), b"\r"), ("Tab", key(TAB), b"\t"), ("Backspace", key(BACKSPACE), b"\x7f"), ("Shift+Enter", key(ENTER, mods=SHIFT), b"\x1b[13;2u"), ("Shift+Tab", key(BACK_TAB, TAB, mods=SHIFT), b"\x1b[9;2u"),
            ("A", key(ord("A"), ord("a"), mods=SHIFT, text="A"), b"A"), ("Up", key(UP), b"\x1b[A"), ("Ctrl+Up", key(UP, mods=CTRL), b"\x1b[1;5A"), ("F1", key(F1), b"\x1b[P"), ("F3", key(F1 + 2), b"\x1b[13~"), ("F13", key(F1 + 12), b"\x1b[57376u"),
            ("4 without Num Lock", key(0xFF96), b"\x1b[57417u"), ("4 with it", key(0xFFB4, mods=NUM, text="4"), b"4"), ("Enter of the number block", key(0xFF8D), b"\x1b[57414u"), ("Ctrl+4", key(0xFFB4, mods=NUM | CTRL), b"\x1b[57403;5u"),
            ("Menu", key(MENU), b"\x1b[57363u"), ("Ctrl", key(ctrl_l), b""), ("Super+a", key(ord("a"), mods=SUPER), b"\x1b[97;9u"), ("louder", key(0x1008FF13), b"\x1b[57439u")],
        3: [("let go", key(UP, how=RELEASE), b"\x1b[1;1:3A"), ("again", key(UP, mods=SHIFT, how=REPEAT), b"\x1b[1;2:2A"), ("a", key(ord("a"), how=RELEASE), b""), ("Enter", key(ENTER, how=RELEASE), b""), ("Escape", key(ESCAPE, how=RELEASE), b"\x1b[27;1:3u"),
            ("Ctrl+a", key(ord("a"), mods=CTRL, how=RELEASE), b"\x1b[97;5:3u")],
        2: [("let go", key(UP, how=RELEASE), b"\x1b[1;1:3A"), ("Up", key(UP), b"\x1b[A"), ("Ctrl+a", key(ord("a"), mods=CTRL), b"\x01"), ("let go", key(ord("a"), mods=CTRL, how=RELEASE), b"")],
        5: [("Ctrl+Shift+=", key(ord("+"), ord("="), mods=CTRL | SHIFT), b"\x1b[61:43;6u"), ("Ctrl+с", key(0x6D3, 0x6D3, ord("c"), mods=CTRL), b"\x1b[1089::99;5u"), ("Ctrl+С", key(0x6F3, 0x6D3, ord("c"), mods=CTRL | SHIFT), b"\x1b[1089:1057:99;6u")],
        8: [("a", key(ord("a"), text="a"), b"\x1b[97u"), ("Enter", key(ENTER), b"\x1b[13u"), ("a with locks", key(ord("A"), ord("a"), mods=CAPS | NUM, text="A"), b"\x1b[97;193u"), ("Ctrl", key(ctrl_l), b"\x1b[57442;5u"), ("an input method", written("é"), "é".encode()),
            ("two keys", key(0x1000000, 0, 0, text="é"), "é".encode())],
        10: [("Ctrl", key(ctrl_l), b"\x1b[57442;5u"), ("the other one", key(ctrl_r, mods=CTRL), b"\x1b[57448;5u"), ("one is let go", key(ctrl_l, mods=CTRL, how=RELEASE), b"\x1b[57442;5:3u"), ("and the other", key(ctrl_r, mods=CTRL, how=RELEASE), b"\x1b[57448;1:3u"),
             ("Shift", key(shift_l, mods=CTRL), b"\x1b[57441;6u"), ("Shift is let go", key(shift_l, mods=CTRL | SHIFT, how=RELEASE), b"\x1b[57441;5:3u"), ("Caps Lock", key(caps), b"\x1b[57358;65u"), ("is let go", key(caps, mods=CAPS, how=RELEASE), b"\x1b[57358;65:3u"),
             ("and again", key(caps, mods=CAPS), b"\x1b[57358;65u"), ("is off", key(caps, mods=CAPS, how=RELEASE), b"\x1b[57358;1:3u"), ("Num Lock", key(num), b"\x1b[57360;129u")],
        24: [("A", key(ord("A"), ord("a"), mods=SHIFT, text="A"), b"\x1b[97;2;65u"), ("a", key(ord("a"), text="a"), b"\x1b[97;;97u"), ("å", key(0xE5, ord("a"), text="å"), b"\x1b[97;;229u"), ("two keys", key(0x1000000, 0, 0, text="é"), b"\x1b[0;;233u"), ("Enter", key(ENTER, text="\r"), b"\x1b[13u"),
             ("an input method", written("漢字"), b"\x1b[0;;28450:23383u")],
    }.items():
        n += same(checks, set_flags(flags))
    return n


# --- Read back what comes out
def read_back(b: bytes, flags: int):
    """(number, shifted, base, modifiers, how, text, last) of one sequence"""
    m = re.fullmatch(rb"\x1b\[(?:(\d+)(?::(\d*))?(?::(\d+))?)?(?:;(\d*)(?::(\d))?)?(?:;([\d:]+))?([u~A-HPQS])", b)
    assert m, (b, flags)
    return int(m[1] or 1), int(m[2] or 0), int(m[3] or 0), int(m[4] or 1) - 1, int(m[5] or 1) - 1, "".join(chr(int(c)) for c in (m[6] or b"").decode().split(":") if c), m[7].decode()


LETTERS = [(ord(c.upper()), ord(c), ord(c), c, c.upper()) for c in "abcdefghijklmnopqrstuvwxyz"] + [(ord(b), ord(a), ord(a), a, b) for a, b in zip("`1234567890-=[]\\;',./", "~!@#$%^&*()_+{}|:\"<>?")]
LETTERS += [(0x6F3, 0x6D3, ord("c"), "с", "С"), (0x6E6, 0x6C6, ord("a"), "ф", "Ф"), (0xC4, 0xE4, 0xE4, "ä", "Ä"), (0x7D9, 0x7F9, ord("v"), "ω", "Ω"), (32, 32, 32, " ", " ")]
NAMED = {ESCAPE: (27, "u"), ENTER: (13, "u"), TAB: (9, "u"), BACKSPACE: (127, "u"), UP: (1, "A"), DOWN: (1, "B"), RIGHT: (1, "C"), LEFT: (1, "D"), HOME: (1, "H"), END: (1, "F"), PAGE_UP: (5, "~"), PAGE_DOWN: (6, "~"), INSERT: (2, "~"), DELETE: (3, "~"), MENU: (57363, "u"),
         0xFF61: (57361, "u"), 0xFF13: (57362, "u"), 0xFF8D: (57414, "u"), 0xFF95: (57423, "u"), 0xFF9F: (57426, "u"), 0xFF9D: (1, "E")} | {F1 + n: (57364 + n, "u") for n in range(12, 35)} | {F1: (1, "P"), F1 + 1: (1, "Q"), F1 + 2: (13, "~"), F1 + 3: (1, "S")} \
    | {F1 + n: (c, "~") for n, c in zip(range(4, 12), (15, 17, 18, 19, 20, 21, 23, 24))}


def numbered(mods: int) -> int:
    return sum(to for one, to in ((SHIFT, 1), (ALT, 2), (CTRL, 4), (SUPER, 8), (CAPS, 64), (NUM, 128)) if mods & one)


def made_up(seed: int) -> tuple[list[bytes], list]:
    r = random.Random(seed)
    flags = r.choice([1, 1 | 2, 1 | 4, 1 | 2 | 4, 8, 8 | 2, 8 | 16, 31, r.randrange(32)])
    steps, wants = [set_flags(flags)], []
    for _ in range(40):
        mods = sum(m for m in (SHIFT, ALT, CTRL, SUPER, CAPS, NUM) if r.random() < 0.25)
        how = r.choice([PRESS, PRESS, REPEAT, RELEASE])
        if r.random() < 0.6:
            big, small, base, low, high = r.choice(LETTERS)
            up = bool(mods & SHIFT) != bool(mods & CAPS and low.upper() == high and low != high)
            text = (high if up else low) if how != RELEASE and not mods & (CTRL | ALT | SUPER) else ""
            steps.append(key(big if up else small, small, base, mods, how, text))
            wants.append((flags, mods, how, "text", low, high if up else low, chr(base) if base < 128 else low, text))
        else:
            sym = r.choice(list(NAMED))
            steps.append(key(sym, mods=mods, how=how))
            wants.append((flags, mods, how, "named", sym, *NAMED[sym]))
    return steps, wants


def check(got: bytes, flags, mods, how, kind, *rest) -> None:
    moves, others, every, texts = flags & 2, flags & 4, flags & 8, flags & 16
    clear = flags & 9
    told = how if moves else PRESS
    if how == RELEASE and not moves:
        assert got == b""
        return
    plain = mods & ~(CAPS | NUM)
    if kind == "text":
        low, now, base, text = rest
        if not every and not plain & (CTRL | ALT | SUPER):
            assert got == text.encode()
            return
        if not clear:
            assert got == b"" or how != RELEASE and b"\x1b[" not in got[1:]
            return
        number, shifted, latin, said, moved, points, last = read_back(got, flags)
        assert (number, last, said, moved) == (ord(low), "u", numbered(mods if every else plain), told), (got, low)
        assert shifted == (ord(now) if others and mods & SHIFT and now != low else 0), (got, now)
        assert latin == (ord(base) if others and base != low else 0), (got, base)
        assert points == (text if texts and every else ""), (got, text)
        return
    sym, number, last = rest
    if sym in (ENTER, TAB, BACKSPACE) and not every:
        if how == RELEASE:
            assert got == b""
            return
        if not clear or not plain:
            assert got in (b"\r", b"\t", b"\x7f", b"\x08", b"\x1b[Z", b"\x1b\r", b"\x1b\t", b"\x1b\x7f", b"\x1b\x08", b"\x1b\x1b[Z"), got
            return
        assert read_back(got, flags) == (number, 0, 0, numbered(plain), told, "", last), got
    elif clear:
        assert read_back(got, flags) == (number, 0, 0, numbered(mods), told, "", last), (got, sym)
    elif got and got[:2] == b"\x1b[" and how == RELEASE:
        assert b":3" in got, got


def sessions(seeds: range) -> int:
    made = [made_up(s) for s in seeds]
    answers = player.batch([], [seen.case(b"".join(steps)) for steps, _ in made], both=seeds.start % 1000 == 0)
    n = 0
    for seed, (steps, wants), a in zip(seeds, made, answers):
        for got, want in zip(seen.read_seen(a[-1]), wants, strict=True):
            try:
                check(got, *want)
            except AssertionError as e:
                raise AssertionError(f"session {seed}, {want}: {got!r}") from e
            n += 1
    return n


# --- The mouse
def mice() -> int:
    click = [("down", mouse(MOUSE_DOWN, 1, 4, 2)), ("moves", mouse(MOUSE_MOVE, 0, 5, 2)), ("in the same cell", mouse(MOUSE_MOVE, 0, 5, 2)), ("up", mouse(MOUSE_UP, 1, 5, 2)), ("moves", mouse(MOUSE_MOVE, 0, 6, 2)),
             ("right, with everything", mouse(MOUSE_DOWN, 3, 0, 0, SHIFT | ALT | CTRL)), ("up", mouse(MOUSE_UP, 3, 0, 0)), ("wheel", mouse(MOUSE_DOWN, 4, 1, 1)), ("wheel", mouse(MOUSE_DOWN, 5, 1, 1)), ("to the left", mouse(MOUSE_DOWN, 6, 1, 1)), ("back", mouse(MOUSE_DOWN, 8, 1, 1)),
             ("far out", mouse(MOUSE_MOVE, 0, 9999, 9999)), ("let go", mouse(MOUSE_UP, 8, 79, 23))]
    sgr = [b"\x1b[<0;5;3M", b"\x1b[<32;6;3M", b"", b"\x1b[<0;6;3m", b"\x1b[<35;7;3M", b"\x1b[<30;1;1M", b"\x1b[<2;1;1m", b"\x1b[<64;2;2M", b"\x1b[<65;2;2M", b"\x1b[<66;2;2M", b"\x1b[<128;2;2M", b"\x1b[<160;80;24M", b"\x1b[<128;80;24m"]
    old = [b"\x1b[M %#", b"\x1b[M@&#", b"", b"\x1b[M#&#", b"\x1b[MC'#", b"\x1b[M>!!", b"\x1b[M#!!", b"\x1b[M`\"\"", b"\x1b[Ma\"\"", b"\x1b[Mb\"\"", b"\x1b[M\xa0\"\"", b"\x1b[M\xc0p8", b"\x1b[M#p8"]
    n = 0
    for mode, kept in (("1000", {0, 3, 5, 6, 7, 8, 9, 10, 12}), ("1002", set(range(13)) - {2, 4}), ("1003", set(range(13)) - {2})):
        for how, want in (("\x1b[?1006h", sgr), ("", old)):
            n += same([(f"{mode} {name}", step, want[i] if i in kept else b"") for i, (name, step) in enumerate(click)], feed(f"\x1b[?{mode}h{how}".encode()))
    n += same([(name, step, b"") for name, step in click] + [("the wheel", wheel(-3), b"")])
    pixels = feed(b"\x1b[?1003h\x1b[?1016h") + seen.cell_size(8, 16)
    n += same([("a pixel", mouse(MOUSE_MOVE, 0, 1, 1, pixels=(9, 17)), b"\x1b[<35;10;18M"), ("the next one", mouse(MOUSE_MOVE, 0, 1, 1, pixels=(10, 17)), b"\x1b[<35;11;18M")], pixels)
    # One byte for each place ends at the 223rd cell
    got = play([feed(b"\x1b[?1000h"), mouse(MOUSE_DOWN, 1, 222, 0), mouse(MOUSE_DOWN, 1, 223, 0)], cols=300)
    assert got == [b"\x1b[M \xff!", b""], got
    # The wheel is keys where a program has the whole screen and hasn't asked for the mouse
    n += same([("up", wheel(-2), b"\x1b[A\x1b[A"), ("down", feed(b"\x1b[?1h"), wheel(1), b"\x1bOB"), ("not any more", feed(b"\x1b[?1007l"), wheel(1), b"")], feed(b"\x1b[?1049h"))
    # A window that somebody uses or doesn't
    n += same([("nobody has asked", focus(False), b""), ("used", feed(b"\x1b[?1004h"), focus(True), b"\x1b[I"), ("still", focus(True), b""), ("not any more", focus(False), b"\x1b[O")])
    return n


if __name__ == "__main__":
    print(f"{terminfo()} keys of terminfo, {tables()} keys with modifiers, {examples()} of Kitty's and {mice()} steps with the mouse give what they should")
    n = count(10000)
    print(f"TRM-16 PASS: {sum(spread(sessions, [range(a, min(a + 500, n)) for a in range(0, n, 500)])):,} keys made up at random are read back as what somebody has pressed")

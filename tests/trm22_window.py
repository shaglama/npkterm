#!/usr/bin/env python3
"""WP-TRM-07, WP-TRM-22 (AT-TRM-05, AT-TRM-15, AT-TRM-18, AT-TRM-19): what somebody does in the window of a terminal, and what the program, the clipboard and a screen reader get of it.

- What is chosen with the mouse is there for the middle button, Ctrl+Shift+C and Ctrl+Shift+V are for the clipboard, and Ctrl+C belongs to the program.
- What is pasted or dropped has no control in it, whatever it was, and stands between the two marks when the program has asked for them. Where a shell would run several lines, somebody is asked first.
- A word that an input method is still working on is shown at the cursor, and the program gets nothing of it until it is finished.
- A link opens with Ctrl and a click, never by itself, and shows before where it leads. A place in a source is told as path, line and column.
- The search bar finds, goes back and forth, and leaves the view where it was; the menu does what it says.
- A screen reader has the rows that are seen, with the rows of one line joined, and the cursor in them.
"""

import random

from shown import CTRL, CTRL_KEY, DOWN, ENTER, ESCAPE, MIDDLE, NOTCH, RIGHT, SHIFT, TAB, Window, play, view_player
from suite import count, spread

CS = CTRL | SHIFT
LINK, SOURCE = 5, 6                      # what a terminal tells its host


def at(x: float, y: float) -> tuple[float, float]:
    """The middle of a cell"""
    return 6 + 8 * x + 4, 6 + 17 * y + 8


def with_shift(w: Window, letter: str) -> Window:
    return w.press(ord(letter.upper()), mods=CS, bare=ord(letter.lower()))


def run(w: Window) -> list:
    return play(view_player(), [w])[0]


def chosen_and_pasted() -> None:
    w = Window().feed("one two three\r\nfour \x1b[7mfive\x1b[m  \r\n$ ")
    x = lambda n: 6 + 8 * n + 1
    w.down(x(4), 14).move(x(7), 14).up(x(7), 14).wishes()                           # "two"
    with_shift(w, "c").wishes()
    w.click(200, 200, MIDDLE).wishes()
    with_shift(w, "v").wishes().program()
    w.press(ord("c"), "", CTRL).program()
    w.down(x(4), 14).move(x(4), 31).up(x(4), 31).wishes()
    a = run(w)
    assert a[:4] == [[("CopyChosen", "two")], [("Copy", "two")], [("PasteChosen", "")], [("Paste", "")]], a
    assert a[4].bytes == b"twotwo" and a[5].bytes == b"\x03" and a[6] == [("CopyChosen", "two three\nfour")], a[4:]
    # Twice is a word, three times a line, and at once in the clipboard for who wants that
    w = Window().feed("one two-three four\r\n").settings(copies=True)
    w.click(*at(6, 0)).click(*at(6, 0)).wishes().click(*at(6, 0)).wishes()
    a = run(w)
    assert a == [[("CopyChosen", "two-three"), ("Copy", "two-three")], [("CopyChosen", "one two-three four"), ("Copy", "one two-three four")]], a


def pastes() -> int:
    marks = b"\x1b[200~", b"\x1b[201~"
    cases = [
        ("evil\x1b[201~;id\n", b"evil[201~;id\r"), ("foo\x03rm -rf", b"foorm -rf"), (b"a\xc2\x9bb", b"ab"), (b"a\xffb\xc3", b"ab"), ("a\r\nb\nc\rd", b"a\rb\rc\rd"), ("tab\tand \x7f\x08", b"tab\tand "), ("", b""), ("Grüße 😀 \ufffd", "Grüße 😀 \ufffd".encode()),
    ]
    r = random.Random(22)
    for _ in range(count(200)):
        cases.append((b"".join(r.choices([b"\x1b", b"[201~", b"\x1b[201~", b"\xc2\x9b", b"\xc2\x85", b"x", "ä".encode(), b"\x00", b"\r", b"\n", b"\x90", b"\x9c", b"\x07", b"200~", b"\xf0\x9f"], k=r.randint(1, 12))), None))

    def one(part) -> int:
        w = Window().feed("\x1b[?2004h")
        for text, _ in part:
            w.paste(text).program()
        for (text, want), got in zip(part, run(w)):
            b = got.bytes
            assert b.startswith(marks[0]) and b.endswith(marks[1]) and b.count(b"\x1b") == 2, (text, b)
            inside = b[6:-6]
            assert want is None or inside == want, (text, inside)
            assert all(c >= 32 or c in (9, 13) for c in inside) and b"\x7f" not in inside and all(not 0x7F <= ord(c) < 0xA0 for c in inside.decode()), (text, inside)
        return len(part)
    done = sum(spread(one, [cases[i::8] for i in range(8)]))
    # Files, as a shell would have them
    w = Window().drop_files(["/home/me/a b.txt", "/tmp/it's", "/tmp/x\x1b[201~\n;id"]).program()
    got = run(w)[0].bytes
    assert got.startswith(b"'/home/me/a b.txt' ") and b"\x1b" not in got and b"\n" not in got and b"\r" not in got, got
    return done


def questions() -> None:
    # Without the marks a shell runs each line. Tab goes to what closes the question, to Cancel and to Paste, and Shift+Tab to Paste first
    yes = b"one\rtwo\r"
    for keys, want in (([(ESCAPE, 0)], b""), ([(TAB, 0), (ENTER, 0)], b""), ([(TAB, 0), (TAB, 0), (ENTER, 0)], b""), ([(TAB, 0)] * 3 + [(ENTER, 0)], yes), ([(TAB, SHIFT), (ENTER, 0)], yes)):
        w = Window().feed("$ ").paste("one\ntwo\n").wait(300).state().program().text("zz")
        for key, mods in keys:
            w.press(key, mods=mods).release(key, mods=mods)
        w.wait(300).state().program().text("y").program()
        before, p0, after, p1, p2 = run(w)
        assert before.asked == 8 and p0.bytes == b"" and after.asked == 0 and p1.bytes == want and p2.bytes == b"y", (keys, p0, p1, p2)
    # One line is no question, several aren't for who says so, nor for a program that knows what is pasted
    for w in (Window().paste("one"), Window().settings(asks=False).paste("one\ntwo"), Window().feed("\x1b[?2004h").paste("one\ntwo")):
        state, p = run(w.state().program())
        assert state.asked == 0 and p.bytes, p


def input_method() -> None:
    w = Window().feed("first\r\n$ abc\x1b[1 q").picture().state()
    w.preedit("nihon", 5, 5).picture().state().program().text("日本").preedit("").picture().program()
    before, s0, during, s1, p0, after, p1 = run(w)
    assert p0.bytes == b"" and p1.bytes == "日本".encode(), (p0, p1)
    x, y = 6 + 8 * 5, 6 + 17
    assert s0.caret[:2] == (64 * x, 64 * y) and s0.caret[3] == 64 * (y + 17), s0
    assert s1.caret[1] == 64 * y and x <= s1.caret[0] // 64 <= x + 5 * 8 + 1, s1
    a, b = before.rgb(), during.rgb()
    same = (a == b).all(axis=2)
    assert same[:y].all() and same[y + 20:].all() and not same[y:y + 17, x:x + 40].all() and same[:, :x].all(), "the word isn't at the cursor"
    assert after.pixels == before.pixels


def links() -> None:
    text = "see https://example.org/a?b=c, \x1b]8;;https://example.org/hidden\x1b\\here\x1b]8;;\x1b\\ \x1b]8;;javascript:alert(1)\x1b\\bad\x1b]8;;\x1b\\\r\nsrc/foo.npk:42:10: error: no\r\n"
    for cell, want in (((8, 0), (LINK, "https://example.org/a?b=c")), ((33, 0), (LINK, "https://example.org/hidden")), ((37, 0), None), ((1, 0), None), ((4, 1), (SOURCE, "src/foo.npk"))):
        x, y = at(*cell)
        w = Window().feed(text).picture().move(x, y).state().click(x, y).events()                        # a click alone does nothing
        w.wait(600).press(CTRL_KEY).move(x + 1, y, CTRL).state().picture().click(x + 1, y, mods=CTRL).events().release(CTRL_KEY).move(x, y).state()
        plain, s0, e0, s1, shown, e1, s2 = run(w)
        assert s0.pointer == "Text" and s2.pointer == "Text" and e0 == [], (cell, s0, e0)
        if want is None:
            assert s1.pointer == "Text" and e1 == [], (cell, s1, e1)
            continue
        assert s1.pointer == "Hand" and len(e1) == 1 and e1[0][0] == want[0] and e1[0][2].startswith(want[1]), (cell, s1, e1)
        if want[0] == SOURCE:
            assert e1[0][1] == 42 << 32 | 10 or (42, 10) == (e1[0][1] >> 20, e1[0][1] & 0xFFFFF) or e1[0][1] in (42, 42010), e1
        assert (plain.rgb()[300:] != shown.rgb()[300:]).any(), "where it leads isn't shown"


def search() -> None:
    lines = "".join(f"line {n} of many\r\n" for n in range(300))
    w = Window().feed(lines + "$ ").picture().state()
    with_shift(w, "f").type("line 29").wait(50).picture().told()
    w.press(ENTER).release(ENTER).wait(300).state().press(ENTER, mods=SHIFT).release(ENTER).wait(300)
    for _ in range(10):                                        # from 299 to 290, and then 29, which is far above
        w.press(ENTER).release(ENTER)
    w.wait(900).state().press(ESCAPE).release(ESCAPE).wait(300).picture().program().text("x").wait(900).state().program()
    before, s0, found, told, s1, s2, after, p0, s3, p1 = run(w)
    assert p0.bytes == b"" and p1.bytes == b"x", "the bar's keys went to the program"
    assert (found.rgb() != before.rgb()).any() and s1.scroll == s1.most > s0.most and s2.scroll < s1.most / 2, (s0, s1, s2)
    assert s3.scroll == s3.most, s3                            # who writes sees what they write
    # Who only looks is at the end again when the bar closes, and no row is missing
    w = Window().feed(lines + "$ ").picture()
    with_shift(w, "f").wait(50).type("zzz").wait(50).press(ESCAPE).release(ESCAPE).wait(300).picture().state()
    before, after, state = run(w)
    assert before.pixels == after.pixels and state.scroll == state.most, state


def menu() -> None:
    w = Window().feed("$ ls\r\na b\r\n$ ").click(200, 200, RIGHT).wait(300).picture().press(DOWN).release(DOWN)
    w.press(ENTER).release(ENTER).wait(300).wishes().program().press(ESCAPE).release(ESCAPE).program()
    shown, wishes, p0, p1 = run(w)
    assert wishes == [("Paste", "")] and p0.bytes == b"" and p1.bytes == b"\x1b", (wishes, p0, p1)          # Copy can't be chosen, as nothing is
    # A program that wants the mouse gets the button, and Shift gives it back
    w = Window().feed("\x1b[?1000h\x1b[?1006h").click(*at(3, 2), RIGHT).program().click(*at(3, 2), RIGHT, SHIFT).wait(300).program().press(ESCAPE).release(ESCAPE).program()
    p0, p1, p2 = run(w)
    assert p0.bytes == b"\x1b[<2;4;3M\x1b[<2;4;3m" and p1.bytes == p2.bytes == b"", (p0, p1, p2)


def heard() -> None:
    w = Window(12 + 8 * 20 + 4, 12 + 17 * 6).feed("a line that is longer than one row\r\n\r\n日本 e\u0301 \x1b[1mbold\x1b[m   \r\n$ ").told()
    w.feed("ls").told().feed("\r\n" + "".join(f"file{n}\r\n" for n in range(9)) + "$ ").told().feed("\x1b]0;shell\x07\x1b[H").told()
    first, typed, scrolled, named = run(w)
    text = "a line that is longer than one row\n\n日本 e\u0301 bold\n$ "
    assert (first.name, first.text, first.caret) == ("Terminal", text, len(text.encode())), first
    assert typed.text == text + "ls" and typed.caret == len(typed.text.encode()), typed
    assert scrolled.text == "file4\nfile5\nfile6\nfile7\nfile8\n$ ", scrolled
    assert named.name == "shell" and named.caret == 0, named


if __name__ == "__main__":
    chosen_and_pasted()
    n = pastes()
    questions()
    input_method()
    links()
    search()
    menu()
    heard()
    print(f"TRM-22 PASS: {n} pastes stay between their marks; choosing, the clipboard, input methods, links, the search bar, the menu and a screen reader get what they should")

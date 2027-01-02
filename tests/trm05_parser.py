#!/usr/bin/env python3
"""WP-TRM-05, WP-TRM-06, WP-TRM-08, WP-TRM-09, WP-TRM-25 (AT-TRM-04, AT-TRM-06, AT-TRM-07): what comes in may be anything.

- Bytes made up at random, and sequences with random numbers and ends: nothing of it ends the program, and it doesn't matter where one piece ends and the next begins.
- What isn't UTF-8 becomes as many U+FFFD as the Unicode Standard says, which Python's decoder knows, too. The bytes 0x80 to 0x9F, alone or as characters, are never a sequence.
- What a program gets for what it asks, byte for byte. Nothing of what it has written ever comes back to it.
- Numbers that are too large, strings without an end and frames that never end cost no more than allowed.
"""

import random
import time

import seen
from seen import feed, SHOW, SHOW_ALL
from suite import Program, ROOT, count, spread

player = Program(ROOT / "tests/term_player.npk")


def play(*steps: bytes, **more) -> list:
    return seen.read_seen(player.batch([], [seen.case(b"".join(steps), **more)])[0][4])


def one(*steps: bytes, **more) -> seen.Seen:
    return play(*steps, SHOW, **more)[0]


def text_of(s: seen.Seen) -> str:
    return "".join(r.text for r in s.rows).rstrip(" ")


INTRO = [b"\x1b[", b"\x1b[?", b"\x1b[>", b"\x1b[=", b"\x1b]", b"\x1bP", b"\x1b_G", b"\x1b_", b"\x1b^", b"\x1bX", b"\x1b", b"\x1b(", b"\x1b#", b"\xc2\x9b", b"\x9b"]
PRINTED = ["a", "xyz ", "\u00e9", "\u6f22\u5b57", "\U0001f469\u200d\U0001f467", "e\u0301", "\u0301", "\u200b", "\U0001f1e9\U0001f1ea", "\ufe0f", "\u1100\u1161\u11a8", "\U0010ffff"]


def piece(r: random.Random) -> bytes:
    k = r.random()
    if k < .2:
        return bytes(r.getrandbits(8) for _ in range(r.randint(1, 30)))
    if k < .45:
        return "".join(r.choices(PRINTED, k=r.randint(1, 20))).encode()
    if k < .55:
        return bytes(r.choices(b"\r\n\t\b\a\0\x0b\x0c\x0e\x0f\x18\x1a\x05\x7f", k=r.randint(1, 6)))
    if k < .6:
        return r.choice([b"\x1b]0;", b"\x1b]8;;http://a.b/", b"\x1b]133;A", b"\x1b]7;file:///", b"\x1b]52;c;", b"\x1b]4;1;rgb:", b"\x1b]9999;"]) + bytes(r.choices(b"abc/;:?\xc3\xa9\x80", k=r.randint(0, 200))) + r.choice([b"\a", b"\x1b\\", b"\x18", b"\x1b[m", b""])
    numbers = b"".join(r.choice([b";", b":", b";;"]) + str(r.choice([0, 1, 2, 5, r.randint(0, 50), r.randint(0, 3000), 65535, 65536, 2**31, 2**63, 10**30])).encode() for _ in range(r.randint(0, r.choice([2, 5, 40]))))[1:]
    return r.choice(INTRO) + numbers + bytes(r.choices(b" !\"#$%&'*", k=r.choice([0, 0, 0, 1, 2, 4]))) + bytes([r.choice(b"@ABCDEFGHIJKLMPSTXZ`abcdefghijklmnpqrstuwxy{|}~\\")]) + r.choice([b"", b"", b"\x1b\\"])


def sessions(seeds: range) -> int:
    """The same bytes in pieces of any size, and one after the other"""
    cases, size = [], 0
    for seed in seeds:
        r = random.Random(f"trm04 {seed}")
        data = b"".join(piece(r) for _ in range(r.randint(20, 400)))
        if r.random() < .3:
            data = bytes(r.getrandbits(8) for _ in range(len(data)))
        size += len(data)
        cut, at = [], 0
        while at < len(data):
            n = r.choice([1, r.randint(1, 20), r.randint(1, 4096)])
            cut.append(data[at:at + n])
            at += n
        more = dict(cols=r.randint(1, 100), rows=r.randint(1, 30), hot=r.choice([0, 5, 100]), cold=r.choice([0, 20, 1000]), cold_bytes=r.choice([100000, 1 << 26]))
        for steps in ([data], cut, [data[i:i + 1] for i in range(len(data))]):
            cases.append(seen.case(b"".join(map(feed, steps)) + SHOW_ALL, **more))
    answers = [a[4] for a in player.batch([], cases)]
    for i, seed in enumerate(seeds):
        assert answers[3 * i] == answers[3 * i + 1] == answers[3 * i + 2], f"session {seed} depends on where its pieces end"
    return size


def characters() -> int:
    """Bytes that aren't UTF-8, next to Python's decoder, and with every cut"""
    table = [b"\x61\xf1\x80\x80\xe1\x80\xc2\x62\x80\x63\x80\xbf\x64", b"\xc0\xaf\xe0\x80\xbf\xf0\x81\x82\x41", b"\xed\xa0\x80\xed\xbf\xbf\xed\xaf\x41", b"\xf4\x91\x92\x93\xff\x41\x80\xbf\x42", b"\xe1\x80\xe2\xf0\x91\x92\xf1\xbf\x41"]
    r = random.Random("trm04 utf8")
    some = [0x41, 0x7e, 0x80, 0x8f, 0x90, 0x9f, 0xa0, 0xbf, 0xc0, 0xc1, 0xc2, 0xdf, 0xe0, 0xe1, 0xec, 0xed, 0xee, 0xef, 0xf0, 0xf1, 0xf3, 0xf4, 0xf5, 0xff]
    table += [bytes(r.choices(some, k=r.randint(1, 12))) + b"." for _ in range(count(20000))]          # a character may still become whole at the end
    answers = player.batch([], [seen.case(feed(b) + SHOW, cols=40, rows=2) for b in table])
    n = 0
    for b, a in zip(table, answers):
        want = b.decode(errors="replace")
        if any(0x80 <= ord(c) < 0xa0 for c in want) or any(ord(c) != 0xfffd and ord(c) > 0x7f for c in want):
            continue            # characters with a width of their own, or none
        assert text_of(seen.read_seen(a[4])[0]) == want, (b, want)
        n += 1
    whole = "a\u00e9\u6f22\U0001f600z".encode()
    for i in range(len(whole) + 1):
        for k in range(i, len(whole) + 1):
            assert text_of(one(feed(whole[:i]) + feed(whole[i:k]) + feed(whole[k:]))) == whole.decode()
    s = one(feed(b"\x9b\x33\x31\x6d"))
    assert s.rows[0].text.startswith("\ufffd31m") and {c.ink for c in s.rows[0].cells} == {seen.USUAL}
    s = one(feed("a\u009b31mb\u009dx\u0090y".encode()))
    assert s.rows[0].text.startswith("a31mbxy") and {c.ink for c in s.rows[0].cells} == {seen.USUAL}
    return n


def asked() -> int:
    """(what stands there before, the question, the answer)"""
    table = [
        ("", "\x1b[c", "\x1b[?62;22c"), ("", "\x1b[0c", "\x1b[?62;22c"), ("", "\x1b[>c", "\x1b[>1;100;0c"), ("", "\x1b[=c", ""), ("", "\x1b[5n", "\x1b[0n"), ("", "\x1b[?5n", ""),
        ("ab\r\nc", "\x1b[6n", "\x1b[2;2R"), ("ab\r\nc", "\x1b[?6n", "\x1b[?2;2R"), ("\x1b[3;5r\x1b[?6hx", "\x1b[6n", "\x1b[1;2R"),
        ("", "\x1b[4$p", "\x1b[4;2$y"), ("\x1b[4h", "\x1b[4$p", "\x1b[4;1$y"), ("", "\x1b[99$p", "\x1b[99;0$y"), ("", "\x1b[?7$p", "\x1b[?7;1$y"), ("\x1b[?7l", "\x1b[?7$p", "\x1b[?7;2$y"),
        ("", "\x1b[?2026$p", "\x1b[?2026;2$y"), ("", "\x1b[?2027$p", "\x1b[?2027;3$y"), ("", "\x1b[?77777777$p", "\x1b[?65535;0$y"), ("\x1b[?1049h", "\x1b[?1049$p", "\x1b[?1049;1$y"),
        ("", "\x1b[>q", "\x1bP>|npkterm 0.1.0\x1b\\"), ("", "\x1b[?u", "\x1b[?0u"), ("\x1b[>5u", "\x1b[?u", "\x1b[?5u"), ("", "\x1b[18t", "\x1b[8;6;20t"), ("", "\x1b[14t", "\x1b[4;96;160t"), ("", "\x1b[16t", "\x1b[6;16;8t"),
        ("", "\x1b[?996n", None), ("", "\x1b]4;1;?\a", "\x1b]4;1;rgb:"), ("\x1b]4;1;#102030\a", "\x1b]4;1;?\x1b\\", "\x1b]4;1;rgb:1010/2020/3030\x1b\\"), ("\x1b]10;#ffeedd\a", "\x1b]10;?\a", "\x1b]10;rgb:ffff/eeee/dddd\a"),
        ("", "\x1bP$qm\x1b\\", "\x1bP1$r0m\x1b\\"), ("\x1b[1;3;4:3;38;5;9;48:2::1:2:3m", "\x1bP$qm\x1b\\", "\x1bP1$r0;1;3;4:3;38:5:9;48:2::1:2:3m\x1b\\"), ("\x1b[2;5r", "\x1bP$qr\x1b\\", "\x1bP1$r2;5r\x1b\\"),
        ("\x1b[5 q", "\x1bP$q q\x1b\\", "\x1bP1$r5 q\x1b\\"), ("", "\x1bP$qz\x1b\\", "\x1bP0$r\x1b\\"), ("", "\x1bP+q544e\x1b\\", "\x1bP1+r544E=787465726D2D323536636F6C6F72\x1b\\"),
        ("", "\x1bP+q436f\x1b\\", "\x1bP1+r436F=323536\x1b\\"), ("", "\x1bP+q6162\x1b\\", "\x1bP0+r\x1b\\")]
    answers = player.batch([], [seen.case(seen.cell_size(8, 16) + feed((a + b).encode()) + SHOW) for a, b, _ in table])
    for (a, b, want), got in zip(table, answers):
        said = seen.read_seen(got[4])[0].answers.decode()
        assert said in ("\x1b[?997;1n", "\x1b[?997;2n") if want is None else said.startswith(want) if want.endswith("rgb:") else said.upper() == want.upper(), (a, b, said, want)
    # What a program has written doesn't come back, in whatever way it asks
    for name in (";id\n", "$(id)", "`id`", "a;id", "\u00e9;id"):
        sets = f"\x1b]0;{name}\a\x1b]1;{name}\a\x1b]2;{name}\a\x1b]4;1;{name}\a\x1b]50;{name}\a\x1b]7;file://{name}\a\x1b]52;c;{name}\a\x1b]8;id={name};http://{name}\a"
        for asks in ("\x1b]50;?\a", "\x1b[21t", "\x1b[20t", f"\x1bP$q{name}\x1b\\", f"\x1bP+q{name.encode().hex()}\x1b\\", "\x1b]52;c;?\a", "\x05", "\x1b]0;?\a", "\x1b]7;?\a", "\x1b[1;1;1;1;1;1*y", f"\x1b_Ga=q,i=1,f={name};AAAA\x1b\\", f"\x1b_G{name}\x1b\\"):
            said = one(feed((sets + asks).encode())).answers
            assert said in (b"", b"\x1bP0$r\x1b\\", b"\x1bP0+r\x1b\\") or said.startswith(b"\x1b_G") and b"id" not in said.replace(b"invalid", b"") and b"\n" not in said, (name, asks, said)
    return len(table)


def too_much() -> None:
    title = lambda n: one(feed(b"\x1b]2;" + b"t" * n + b"\a")).events
    assert len(title(65534)) == 1 and not title(65535), "a string of 64 KiB is the longest"
    assert text_of(one(feed(b"\x1b]2;" + b"t" * 200000 + b"\aafter"))) == "after"
    s = one(feed(b"\x1b[6n" * 100000))
    assert 65000 < len(s.answers) <= 65536 and s.answers.replace(b"\x1b[1;1R", b"") == b""
    # Repeating and moving by far too much. Each of them alone would take minutes if somebody counted to the end
    began = time.monotonic()
    big = b"x\x1b[2147483647b\x1b[2147483647@\x1b[2147483647P\x1b[2147483647X\x1b[2147483647L\x1b[2147483647M\x1b[2147483647S\x1b[2147483647T\x1b[2147483647I\x1b[2147483647Z\x1b[2147483647E"
    play(feed(big * 300), SHOW, cols=240, rows=80)
    took = time.monotonic() - began
    assert took < 20, f"{took:.1f} s for 3300 sequences that ask for too much"


if __name__ == "__main__":
    n = count(2000)
    print(f"{characters():,} texts with what isn't UTF-8, and {asked()} questions have the right answers")
    too_much()
    print(f"TRM-05 PASS: {sum(spread(sessions, [range(a, min(a + 100, n)) for a in range(0, n, 100)])):,} bytes of nonsense look the same however they're cut")

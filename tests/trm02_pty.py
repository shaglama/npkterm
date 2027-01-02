#!/usr/bin/env python3
"""WP-TRM-02, WP-TRM-03, WP-TRM-04, WP-TRM-27 (AT-TRM-02, AT-TRM-03, AT-TRM-23): programs in a pseudoterminal: src/pty/pty_session.npk and src/bin/npkterm_ptyexec.npk. What a program finds around it is asked from
programs of the system and from a probe in Python, which runs in the terminal itself. Parts: session, ends, writes, speed."""

from pathlib import Path
import os
import signal
import struct
import subprocess
import sys
import tempfile
import time

from suite import ROOT, Program

TROUBLE = {1: "no trampoline", 2: "too long", 3: "no terminal", 4: "can't start"}
BOTH = "O0", "O2"
SHELL = "/bin/sh"
# What a program can say about the terminal that it is in
PROBE = r'''
import fcntl, os, signal, struct, sys, termios
t = termios.tcgetattr(0)
size = struct.unpack("4H", fcntl.ioctl(0, termios.TIOCGWINSZ, bytes(8)))
odd = [s for s in range(1, 65) if s not in (9, 19, 32, 33) and signal.getsignal(s) not in (signal.SIG_DFL, None)
       and not (s in (signal.SIGPIPE, signal.SIGXFSZ, signal.SIGINT))]
status = dict(l.split(":\t", 1) for l in open("/proc/self/status").read().splitlines() if ":\t" in l)
print("session", os.getsid(0) == os.getpid(), "front", os.tcgetpgrp(0) == os.getpgrp(), "tty", os.ttyname(os.open("/dev/tty", os.O_RDWR)) == "/dev/tty")
print("size", *size, "utf8", bool(t[0] & 0x4000), "odd", odd, "blocked", status["SigBlk"], "ignored", status["SigIgn"])
print("files", sorted(int(f) for f in os.listdir("/proc/self/fd") if int(f) > 2)[2:])
print("folder", os.getcwd())
print("privileges", status["NoNewPrivs"] == "0")
print("env", *[f"{n}={os.environ.get(n)}" for n in ("TERM", "COLORTERM", "TERM_PROGRAM", "TERM_PROGRAM_VERSION", "COLUMNS", "LINES", "WINDOWID", "TERMCAP", "MINE", "OTHER")])
print("args", sys.argv[1:], flush=True)
'''


def field(data: bytes | str) -> bytes:
    data = os.fsencode(data) if isinstance(data, str) else data
    return struct.pack("<I", len(data)) + data


class Box:
    """The player and the trampoline, at one level of optimisation."""

    def __init__(self, level: str):
        self.level = level
        self.player = PLAYER
        self.trampoline = f"{TRAMPOLINE.prefix}.{level}"

    def case(self, program: str, args: list[str] = (), steps: list = ("e",), env: list[str] = (), folder: str = "", size=(80, 24, 9, 18), bare=False, many=0, trampoline=None) -> tuple:
        data = field(self.trampoline if trampoline is None else trampoline) + field(folder) + field(program)
        data += struct.pack("<I", len(args)) + b"".join(map(field, args)) + struct.pack("<I", len(env)) + b"".join(map(field, env))
        for step in steps:
            what, *rest = step if isinstance(step, tuple) else (step,)
            data += field(what.encode() + b"".join(struct.pack("<i", r) if isinstance(r, int) else r.encode() if isinstance(r, str) else r for r in rest))
        return (*size, int(bare), many, data)

    def play(self, cases: list[tuple], around: dict | None = None) -> list[dict]:
        kept = dict(os.environ)
        os.environ.update(around or {})
        try:
            with tempfile.NamedTemporaryFile(dir=self.player.folder) as file:
                file.write(b"".join(struct.pack("<7q", len(c[-1]), *c[:-1]) + c[-1] for c in cases))
                file.flush()
                out = self.player.run(file.name, level=self.level)
        finally:
            os.environ.clear()
            os.environ.update(kept)
        seen, at = [], 0
        while at < len(out):
            size, code, sig, trouble, files = struct.unpack_from("<5q", out, at)
            data, at = out[at + 40:at + 40 + size], at + 40 + size
            one = {"code": code, "signal": sig, "trouble": trouble, "files": files}
            if data:
                n = struct.unpack_from("<I", data)[0]
                one["text"] = data[4:4 + n].decode()
                m = struct.unpack_from("<I", data, 4 + n)[0]
                one["notes"] = data[8 + n:8 + n + m]
                one["bytes"] = struct.unpack_from("<q", data, 8 + n + m)[0]
            seen.append(one)
        assert len(seen) == len(cases), (len(seen), len(cases))
        return seen

    def one(self, *args, around: dict | None = None, **more) -> dict:
        return self.play([self.case(*args, **more)], around)[0]


def session(box: Box) -> None:
    folder = tempfile.mkdtemp(dir=PLAYER.folder)
    probe = Path(folder) / "probe.py"
    probe.write_text(PROBE)
    # A host that ignores and holds back signals, and has files open that it doesn't close for others
    left = os.open("/dev/null", os.O_RDONLY)
    os.set_inheritable(left, True)
    was = signal.signal(signal.SIGHUP, signal.SIG_IGN), signal.signal(signal.SIGTSTP, signal.SIG_IGN)
    signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGUSR1, signal.SIGCHLD])
    around = {"COLUMNS": "1", "LINES": "2", "WINDOWID": "3", "TERMCAP": "x", "OTHER": "stays", "TERM": "dumb"}
    got = box.one(sys.executable, [sys.executable, "-I", str(probe), "a b", "", "ü'\"$x"], env=["MINE=of its own = yes"], folder=folder, size=(91, 17, 7, 15), around=around)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGUSR1, signal.SIGCHLD])
    signal.signal(signal.SIGHUP, was[0]), signal.signal(signal.SIGTSTP, was[1])
    os.close(left)
    text = got["text"]
    for line in ("session True front True tty True", "size 17 91 637 255 utf8 True odd [] blocked 0000000000000000", "files []", "args ['a b', '', 'ü\\'\"$x']"):
        assert line in text, (line, text)
    whole = text.replace("\n", "")
    for part in (f"folder {folder}", "TERM=xterm-256color COLORTERM=truecolor TERM_PROGRAM=npkterm", f"TERM_PROGRAM_VERSION={VERSION}", "COLUMNS=None LINES=None WINDOWID=None TERMCAP=None MINE=of its own = yes OTHER=stays"):
        assert part in whole, (part, whole)
    ignored = int(text.split("ignored ")[1].split()[0], 16)
    assert not ignored & ~(1 << signal.SIGPIPE - 1 | 1 << signal.SIGXFSZ - 1), hex(ignored)         # these two are Python's own
    # Who runs in it may become somebody else, as sudo and su do
    if "NoNewPrivs:\t0" in Path("/proc/self/status").read_text():
        assert "privileges True" in text, text
        if os.path.exists("/usr/bin/sudo"):
            got = box.one("/usr/bin/sudo", ["sudo", "-V"])
            assert got["code"] == 0 and "no new privileges" not in got["text"] and "sudo" in got["text"].lower(), got
    else:
        print("trm02: this test itself may not become anybody else, and so nothing that it starts")
    # An environment that is only what the host says
    got = box.one("/usr/bin/env", ["env"], env=["A=1", "TERM=vt100", "GONE"], bare=True)
    assert sorted(got["text"].split()) == sorted(["A=1", "TERM=vt100", "COLORTERM=truecolor", "TERM_PROGRAM=npkterm", f"TERM_PROGRAM_VERSION={VERSION}"]), got
    got = box.one("/usr/bin/env", ["env"], env=["OTHER"], around=around)
    assert "OTHER" not in got["text"]
    # A shell, what it is called, Ctrl+C, a new size, what is in front, and its folder
    got = box.one(SHELL, ["-sh"], folder=folder, env=["HOME=/nowhere", "ENV="], steps=[
        ("u", "$"), ("w", "PS1='ready> '\r"), ("u", "\nready>"), ("f",), ("w", "echo I am $0 $((6*7))\r"), ("u", "I am -sh 42\n"),
        ("w", "cd /usr; trap 'echo hup' USR1; sleep 60\r"), ("p", 300), ("f",), ("w", "\x03"), ("w", "echo after-$?\r"), ("u", "after-130"),
        ("w", "stty size\r"), ("u", "24 80"), ("r", 100, 31, 9, 18), ("w", "stty size\r"), ("u", "31 100"), ("w", "exit 5\r"), ("e",)])
    notes = got["notes"]
    assert got["trouble"] == 0 and (got["code"], got["signal"]) == (5, 0), got
    at_first = b"+i" + field(folder)
    assert notes.startswith(at_first + b"++B" + field("/usr")), (notes, at_first)
    # Where nobody may see in which folder the program in front is, as with sudo, it's that of the shell behind it
    hides = "import ctypes, os, time; os.chdir('/'); ctypes.CDLL(None).prctl(4, 0); print('hid' + 'den', flush=True); time.sleep(60)"
    got = box.one(SHELL, ["sh"], folder=folder, env=["ENV="], steps=[("w", f"{sys.executable} -I -c \"{hides}\"\r"), ("u", "hidden"), ("f",), ("w", "\x03exit\r"), "e"])
    assert got["trouble"] == 0 and b"B" + field(folder) in got["notes"], got
    # SIGWINCH reaches the program in front
    got = box.one(sys.executable, [sys.executable, "-I", "-c", "import os,signal,time\nsignal.signal(28, lambda *a: (print('now', *os.get_terminal_size(), flush=True)))\nprint('here', flush=True)\nsignal.pause()\n"],
                  steps=[("u", "here"), ("r", 70, 20, 0, 0), ("u", "now 70 20"), "e"])
    assert got["trouble"] == 0 and got["code"] == 0, got
    # Backspace takes a whole character, where the kernel edits the line
    got = box.one("/bin/cat", ["cat"], steps=[("w", "aé\x7fb\r"), ("u", "ab\nab"), ("w", "\x04"), "e"])
    assert got["trouble"] == 0 and "ab\nab" in got["text"] and got["code"] == 0, got


def ends(box: Box) -> None:
    got = box.play([box.case(SHELL, ["sh", "-c", "exit 7"]), box.case(SHELL, ["sh", "-c", "kill -TERM $$"]), box.case(SHELL, ["sh", "-c", "printf 'the last words'; kill -SEGV $$"]),
                    box.case("/nowhere/at all", ["x"]), box.case("/etc/passwd", ["x"]), box.case(SHELL, ["sh", "-c", "pwd"], folder="/not here"), box.case(SHELL, trampoline="/not/here"),
                    box.case(SHELL, ["sh", "x" * 131072]), box.case(SHELL, ["sh", *["y" * 100000] * 11]), box.case(SHELL, ["sh", "-c", "echo ${#1}", "sh", "x" * 131000])])
    assert [(g["code"], g["signal"], g["trouble"]) for g in got] == [(7, 0, 0), (128 + 15, 15, 0), (128 + 11, 11, 0), (127, 0, 0), (127, 0, 0), (0, 0, 0), (0, 0, 1), (0, 0, 2), (0, 0, 2), (0, 0, 0)], got
    assert "the last words" in got[2]["text"] and "npkterm: can't start /nowhere/at all" in got[3]["text"] and "can't start /etc/passwd" in got[4]["text"]
    assert got[5]["text"].startswith("npkterm: there is no folder /not here\n") and "131000" in got[9]["text"]
    # Many at once; and who is told to go and doesn't is made to
    got = box.play([box.case("/bin/sleep", ["sleep", "100"], many=40), box.case("/bin/sleep", ["sleep", "100"], many=1)])
    assert (got[0]["code"], got[0]["signal"]) == (40, 0) and (got[1]["code"], got[1]["signal"]) == (1, 0) and got[1]["files"] == got[0]["files"], got
    got = box.one(SHELL, ["sh", "-c", "trap '' HUP; echo ready; while :; do sleep 1; done"], steps=[("u", "ready"), "c"])
    assert 490 <= struct.unpack("<I", got["notes"])[0] < 5000 and got["signal"] == 9, got
    got = box.one(SHELL, ["sh", "-c", "echo ready; exec sleep 100"], steps=[("u", "ready"), "c"])
    assert struct.unpack("<I", got["notes"])[0] < 400 and got["signal"] == 1, got
    # Something in the background that keeps the terminal doesn't keep the end from being told
    got = box.one(SHELL, ["sh", "-c", "trap '' HUP; sleep 3 & echo mine; exit 4"])
    assert got["code"] == 4 and "mine" in got["text"], got
    # A thousand of them, and nothing of them stays
    n = 1000 if box.level == "O2" else 200
    got = box.play([box.case(SHELL, ["sh", "-c", "exit 7"])] * n)
    assert {(g["code"], g["signal"], g["trouble"]) for g in got} == {(7, 0, 0)} and len({g["files"] for g in got}) == 1, got[-1]


def writes(box: Box) -> None:
    # A paste that is larger than what the kernel takes at once arrives whole, while the program writes as much
    lines = "".join(f"{i:07d} {'z' * 50}\r" for i in range(8000))
    got = box.one(sys.executable, [sys.executable, "-I", "-c", "import hashlib,sys,tty\ntty.setraw(0)\nprint('ready', end='\\r\\n', flush=True)\nb=b''\nwhile len(b)<%d:\n  b+=sys.stdin.buffer.raw.read(65536)\nprint(hashlib.sha1(b).hexdigest(), flush=True)" % len(lines)],
                  steps=[("u", "ready"), ("w", lines), "e"])
    import hashlib
    assert hashlib.sha1(lines.encode()).hexdigest() in got["text"] and got["notes"] == b"+", got
    # Who doesn't read gets no more than a megabyte and a bit, and never a part of something
    got = box.one(SHELL, ["sh", "-c", "stty raw; echo ready; exec sleep 100"], steps=[("u", "ready"), *[("w", "x" * 300000)] * 5, ("w", "y" * 10), "c"])
    assert got["notes"][:6] == b"+++--+", got["notes"]
    # Who asks without end and never reads gets no answers without end: the player would hold them all
    got = box.one(SHELL, ["sh", "-c", "stty raw -echo; yes \"$(printf '\\033[6n')\" | head -c 3000000; echo done"], steps=["e"])
    assert got["trouble"] == 0 and "done" in got["text"], got


def speed(box: Box) -> None:
    if box.level == "O0":
        return
    with tempfile.NamedTemporaryFile(dir=PLAYER.folder) as file:
        line = b"The quick brown fox jumps over the lazy dog, and then it does so again.\n"
        file.write(line * (64 * 1024 * 1024 // len(line)))
        file.flush()
        best = 0
        for _ in range(3):
            begun = time.monotonic()
            got = box.one("/bin/cat", ["cat", file.name])
            best = max(best, got["bytes"] / (time.monotonic() - begun) / 2 ** 20)
        print(f"trm02: {best:.0f} MiB/s through a pseudoterminal into the cells")
        assert best > 10, best


PARTS = {"session": session, "ends": ends, "writes": writes, "speed": speed}
PLAYER = Program(ROOT / "tests/pty_player.npk")
TRAMPOLINE = Program(ROOT / "src/bin/npkterm_ptyexec.npk")
VERSION = [l.split('"')[1] for l in (ROOT / "nitpick.toml").read_text().splitlines() if l.startswith("version")][0]
if __name__ == "__main__":
    for name in sys.argv[1:] or PARTS:
        for level in BOTH:
            PARTS[name](Box(level))
        print(f"TRM-02 PASS: {name}")

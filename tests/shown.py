"""A terminal in a window that isn't there, for tests: a session is a list of steps, and tests/view_player.npk plays it. Needs npktest-ui beside this
repository, whose harness has the window, its clock and the processor that draws."""

from dataclasses import dataclass
import struct

from suite import ROOT, Program

CLEAN, CAPS, NUM = 0, 1, 2
SHIFT, CTRL, ALT, SUPER, REPEAT, FINE = 1, 4, 8, 64, 256, 256
LEFT, MIDDLE, RIGHT = 1, 2, 3
WISHES = "", "Copy", "Paste", "CopyChosen", "PasteChosen", "OpenLink", "Title"
NOTCH = 3456
ENTER, TAB, ESCAPE, BACKSPACE, HOME, LEFT_KEY, UP, RIGHT_KEY, DOWN, PAGE_UP, PAGE_DOWN, END, INSERT, SHIFT_KEY, CTRL_KEY = (
    0xff0d, 0xff09, 0xff1b, 0xff08, 0xff50, 0xff51, 0xff52, 0xff53, 0xff54, 0xff55, 0xff56, 0xff57, 0xff63, 0xffe1, 0xffe3)


@dataclass
class Picture:
    """What the window shows: rows of pixels, red, green and blue"""
    width: int
    height: int
    frames: int
    pixels: bytes       # BGRA

    def rgb(self):
        import numpy
        return numpy.frombuffer(self.pixels, numpy.uint8).reshape(self.height, self.width, 4)[:, :, 2::-1]

    def write(self, name) -> None:
        """As PPM"""
        with open(name, "wb") as f:
            f.write(b"P6 %d %d 255\n" % (self.width, self.height) + self.rgb().tobytes())


@dataclass
class Program_:
    """What the program has got since the last time, and how much work the window had"""
    rows_made: int
    shaped: int
    frames_held: int
    resized: int
    bytes: bytes


@dataclass
class Told:
    """What a screen reader hears"""
    name: str
    text: str
    caret: int          # bytes of the text in front of it


@dataclass
class State:
    cols: int
    rows: int
    cell_width: int     # in pixels of the screen
    cell_height: int
    scroll: int         # in 64ths of a logical pixel
    most: int
    into: int
    asked: int          # bytes that somebody wants to paste, and that wait for an answer
    frames: int
    views: int
    pointer: str
    caret: tuple | None     # where an input method should put what it offers, in 64ths of a logical pixel; None where nobody can write


class Window:
    """Steps for a session. Those that answer say so to `play`, which gives a list of the answers"""

    def __init__(self, width=640, height=400, scale=120, light=False, hot=2048, cold=100000):
        self.steps: list[tuple] = [(width, height, scale, int(light), hot, cold, b"")]
        self.answers: list = []

    def add(self, what: int, *numbers: int, text: bytes = b"", read=None) -> "Window":
        self.steps.append((what, *numbers, *[0] * (5 - len(numbers)), text))
        self.answers.append(read)
        return self

    def feed(self, data: bytes | str): return self.add(0, text=data if isinstance(data, bytes) else data.encode())
    def move(self, x: float, y: float, mods=0): return self.add(1, int(64 * x), int(64 * y), 0, 0, mods)
    def down(self, x: float, y: float, button=LEFT, mods=0): return self.add(2, int(64 * x), int(64 * y), button, 0, mods)
    def up(self, x: float, y: float, button=LEFT, mods=0): return self.add(3, int(64 * x), int(64 * y), button, 0, mods)
    def click(self, x: float, y: float, button=LEFT, mods=0): return self.down(x, y, button, mods).up(x, y, button, mods)
    def wheel(self, down: int, side=0, mods=0): return self.add(4, 0, 0, -side, -down, mods)
    def wheel_ends(self): return self.add(5)
    def text(self, text: str): return self.add(8, text=text.encode())
    def preedit(self, text: str, begin=-1, end=-1): return self.add(9, 0, 0, begin, end, text=text.encode())
    def leave(self): return self.add(13)
    def resize(self, width: int, height: int): return self.add(14, 0, 0, width, height)
    def scale(self, scale_120: int): return self.add(15, 0, 0, scale_120)
    def active(self, yes: bool): return self.add(16, 0, 0, int(yes))
    def paste(self, text: str | bytes): return self.add(17, text=text if isinstance(text, bytes) else text.encode())
    def drop_files(self, paths: list[str], x=100, y=100): return self.add(19, 64 * x, 64 * y, 1, text="\n".join(paths).encode())
    def theme(self, light: bool): return self.add(22, 0, 0, int(light))
    def clipboard(self, text: str): return self.add(29, text=text.encode())
    def press(self, sym: int, text="", mods=0, bare=None, base=None, locks=0): return self.key(40, sym, text, mods, bare, base, locks)
    def release(self, sym: int, mods=0, bare=None, base=None, locks=0): return self.key(41, sym, "", mods, bare, base, locks)

    def key(self, what: int, sym: int, text: str, mods: int, bare: int | None, base: int | None, locks: int):
        bare = sym if bare is None else bare
        return self.add(what, sym, bare, bare if base is None else base, mods, locks, text=text.encode())

    def type(self, text: str):
        for c in text:
            sym = {"\r": ENTER, "\t": TAB}.get(c, ord(c))
            bare = ord(c.lower()) if c.isascii() and c.isalpha() else sym
            self.press(sym, c, SHIFT if c.isupper() else 0, bare).release(sym, SHIFT if c.isupper() else 0, bare)
        return self

    def wait(self, ms: float): return self.add(50, int(1000 * ms))
    def settings(self, size=13, leading=1000, margin=6, copies=False, asks=True, own_colors=True, bright=False, beside=False, families=""):
        return self.add(57, size, leading, margin, copies | asks << 1 | own_colors << 2 | bright << 3 | beside << 4, text=families.encode())
    def search(self, text: str): return self.add(58, text=text.encode())
    def answer_paste(self, yes: bool): return self.add(59, int(yes))
    def focus(self, yes: bool): return self.add(60, int(yes))

    # Those with an answer
    def picture(self, frame=True):
        """What the window shows, after the next frame"""
        return self.add(51, int(frame), read=lambda a, b, c, d, pixels: Picture(a, b, c, pixels))

    def program(self): return self.add(52, read=lambda *v: Program_(*v))

    def told(self):
        def read(there, _1, _2, number, b):
            if not there:
                return None
            (n,) = struct.unpack_from("<i", b)
            return Told(b[4:4 + n].decode(), b[4 + n:].decode(), number)
        return self.add(53, read=read)

    def wishes(self):
        def read(n, _1, _2, _3, b):
            at, all = 0, []
            while at < len(b):
                kind, long = struct.unpack_from("<ii", b, at)
                all.append((WISHES[kind], b[at + 8:at + 8 + long].decode()))
                at += 8 + long
            return all
        return self.add(54, read=read)

    def state(self): return self.add(55, read=lambda a, b, c, d, v: State(a, b, c, d, *struct.unpack_from("<6q", v), ("Arrow", "Text", "Hand")[v[48]], struct.unpack_from("<4q", v, 64) if v[56] else None))

    def damage(self):
        """Where the last picture is different from the one before: boxes of pixels"""
        return self.add(61, read=lambda n, pixels, _1, _2, b: [struct.unpack_from("<4q", b, 32 * i) for i in range(n)])

    def letter_times(self, n: int):
        """Nanoseconds, of the best of n letters: to describe the window again, and to write down what is to be drawn"""
        return self.add(62, n, read=lambda describing, painting, _1, _2, b: (describing, painting))

    def events(self):
        def read(n, _1, _2, _3, b):
            at, all = 0, []
            while at < len(b):
                kind, number, long = struct.unpack_from("<iqi", b, at)
                all.append((kind, number, b[at + 16:at + 16 + long].decode()))
                at += 16 + long
            return all
        return self.add(56, read=read)


def play(player: Program, windows: list[Window], both=False) -> list[list]:
    """The answers of each session"""
    out = []
    for w in windows:
        raw = player.batch([], w.steps, both=both, many=True)
        assert len(raw) == len(w.answers), f"{len(raw)} of {len(w.answers)} steps"
        out.append([read(*r) for read, r in zip(w.answers, raw) if read])
    return out


def view_player() -> Program:
    return Program(ROOT / "tests/view_player.npk")

"""What tests/term_player.npk and tests/xterm_player.cjs say: how a terminal looks. And what they are told."""

from dataclasses import dataclass
import struct

WIDE, SPACER, KINDS = 2048, 4096, 49152
USUAL, PALETTE = 0x80000100, 0x80000000
EVENTS = "Title", "Bell", "Folder", "Copy", "Ask", "Link", "Source", "Done", "Ended", "Refused"


def feed(data: bytes) -> bytes:
    return b"f" + struct.pack("<I", len(data)) + data


def size(cols: int, rows: int) -> bytes:
    return b"s" + struct.pack("<III", 8, cols, rows)


def view(by: int) -> bytes:
    """Goes back by so many rows where it's below 0"""
    return b"v" + struct.pack("<II", 4, by + 1000000)


SHOW, SHOW_ALL = b"p" + struct.pack("<I", 0), b"e" + struct.pack("<I", 0)
CELL, WORD, LINE, BLOCK, OUTPUT = range(5)


def told(letter: str, *numbers: int) -> bytes:
    return letter.encode() + struct.pack(f"<{1 + len(numbers)}I", 4 * len(numbers), *numbers)


def choose(how: int, x: float, y: int) -> bytes:
    """Somebody begins to choose: at the cell x, or behind its middle with a half more"""
    return told("c", how, int(2 * x), y)


def choose_to(x: float, y: int) -> bytes:
    return told("d", int(2 * x), y)


CHOOSE_ALL, CHOOSE_LAST, SAY_CHOSEN, SAY_COLUMNS = told("a"), told("l"), told("t"), told("h")


def point(x: int, y: int, press=False) -> bytes:
    """Somebody points at a cell: read_pointed reads what there is"""
    return told("g", x, y, press)


def read_pointed(b: bytes) -> tuple:
    """(kind, text, line, column, [(row, from, to)]): kind is 0 for nothing, 1 for an address and 2 for a place in a file"""
    kind, line, col, long = struct.unpack_from("<4i", b)
    return kind, b[16:16 + long].decode(), line, col, list(struct.iter_unpack("<3i", b[16 + long:]))


SAY_PICTURES = told("x")


@dataclass(slots=True)
class Picture:
    id: int
    number: int
    width: int
    height: int
    pixels: bytes       # BGRA, times alpha; nothing for a large one


@dataclass(slots=True)
class Placed:
    picture: int        # which one of them
    id: int
    y: int
    x: int
    cols: int
    rows: int
    gone_above: int
    gone_below: int
    shift: tuple        # these three in parts of a cell, 65536 for a whole one
    width: int
    height: int
    part: tuple         # x, y, width and height in the picture
    layer: int


def read_pictures(b: bytes) -> tuple[int, list[Picture], list[Placed]]:
    """How many bytes they take, all of them, and the places that are seen"""
    bytes_, n = struct.unpack_from("<ii", b)
    at, all, placed = 8, [], []
    for _ in range(n):
        id, number, w, h = struct.unpack_from("<qqii", b, at)
        at += 24
        size = 4 * w * h if w * h <= 4096 else 0
        all.append(Picture(id, number, w, h, b[at:at + size]))
        at += size
    (n,) = struct.unpack_from("<i", b, at)
    for v in struct.iter_unpack("<17i", b[at + 4:]):
        placed.append(Placed(*v[:8], v[8:10], v[10], v[11], v[12:16], v[16]))
    assert len(placed) == n
    return bytes_, all, placed


def search(text: str) -> bytes:
    return b"q" + struct.pack("<I", len(text.encode())) + text.encode()


def go_to_match(back: bool) -> bytes:
    """It answers with how many there are and which one this is"""
    return told("n", back)


PRESS, REPEAT, RELEASE = range(3)
SHIFT, CAPS, CTRL, ALT, NUM, SUPER = 1, 2, 4, 8, 16, 64


def key(sym: int, bare: int | None = None, base: int | None = None, mods=0, how=PRESS, text="") -> bytes:
    """It answers with what the program gets, as all of these do"""
    text = text.encode()
    bare = sym if bare is None else bare
    return b"k" + struct.pack("<6I", 20 + len(text), sym, bare, bare if base is None else base, mods, how) + text


MOUSE_DOWN, MOUSE_UP, MOUSE_MOVE = range(3)


def mouse(how: int, button: int, x: int, y: int, mods=0, pixels=(0, 0)) -> bytes:
    return told("m", how, button, x, y, *pixels, mods)


def written(text: str) -> bytes:
    return b"i" + struct.pack("<I", len(text.encode())) + text.encode()


def wheel(rows: int) -> bytes:
    return told("w", rows + 1000000)


def focus(yes: bool) -> bytes:
    return told("o", yes)


def cell_size(width: int, high: int) -> bytes:
    return told("z", width, high)


def case(steps: bytes, cols=20, rows=6, hot=1000, cold=10000, cold_bytes=1 << 26, may_read=0) -> tuple:
    return cols, rows, hot, cold, cold_bytes, may_read, steps


@dataclass(slots=True, unsafe_hash=True)
class Cell:
    text: str
    ink: int
    paper: int
    look: int
    line: int       # the colour of the underline
    link: str


@dataclass(slots=True)
class Row:
    flags: int
    code: int
    cells: list[Cell]

    @property
    def text(self) -> str:
        return "".join(c.text for c in self.cells if not c.look & SPACER)


@dataclass(slots=True)
class Seen:
    cols: int
    x: int
    y: int
    waits: int
    modes: int
    all_rows: int
    above: int
    title: str
    folder: str
    answers: bytes
    events: list[tuple]
    rows: list[Row]

    @property
    def back(self) -> bool:
        """Somebody has gone back"""
        return bool(self.modes >> 30 & 1)

    @property
    def text(self) -> list[str]:
        return [r.text.rstrip(" ") for r in self.rows]


def read_seen(b: bytes) -> list[Seen | bytes | bool]:
    """How everything looks, for each time that somebody asked; bytes where the question was another one, and whether there was something"""
    at, all = 0, []

    def n() -> int:
        nonlocal at
        at += 4
        return int.from_bytes(b[at - 4:at], "little", signed=True)

    def word() -> bytes:
        nonlocal at
        long = n()
        at += long
        return b[at - long:at]
    while at < len(b):
        cols = n()
        if cols < 0:
            all.append(word() if cols == -1 else cols == -2)
            continue
        count, x, y, waits, modes, all_rows, above = (n() for _ in range(7))
        title, folder, answers = word().decode(), word().decode(errors="surrogateescape"), word()
        events = [(EVENTS[n()], n(), n(), word()) for _ in range(n())]
        rows = []
        for _ in range(count):
            row = Row(n(), n(), [])
            for _ in range(cols):
                long = b[at]
                text = b[at + 1:at + 1 + long].decode()
                at += 1 + long
                ink, paper, look, line, link = struct.unpack_from("<IIHIB", b, at)
                at += 15 + link
                row.cells.append(Cell(text, ink, paper, look, line, b[at - link:at].decode()))
            rows.append(row)
        all.append(Seen(cols, x, y, waits, modes, all_rows, above, title, folder, answers, events, rows))
    return all

#!/usr/bin/env python3
"""WP-TRM-23 (AT-TRM-20): the terminal as a program, in a window of a real X server, used with its keys: a shell, several terminals in a window, several windows, what somebody
is asked before something ends, the file with the settings, the options, `sudo`, and a graphics driver that dies. Needs Xvfb and xdotool, and npkgui beside
this repository. Parts: shell, tabs, windows, closing, settings, options, installed, letters, driver."""

from concurrent.futures import ThreadPoolExecutor
import importlib.util
import os
from pathlib import Path
import random
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import traceback

from suite import CACHE, ROOT, Program

GUI = ROOT.parent / "npkgui"
VULKAN = ROOT.parent / "npkvulkan"
spec = importlib.util.spec_from_file_location("x_side", GUI / "tests/x_side.py")
x_side = importlib.util.module_from_spec(spec)
spec.loader.exec_module(x_side)
TITLE, MESSAGE = "npkterm", 33
# A shell that says who it is, and nothing of this machine
RC = "PS1='$ '\nPROMPT_COMMAND=\nunset HISTFILE\n"


def programs():
    """Both in one folder, as they are where they are installed"""
    app, start = Program(ROOT / "src/bin/npkterm.npk"), Program(ROOT / "src/bin/npkterm_ptyexec.npk")
    folder = Path(tempfile.mkdtemp(prefix="npkterm-app-"))
    for level in ("O0", "O2"):
        (folder / level).mkdir()
        shutil.copy(f"{app.prefix}.{level}", folder / level / "npkterm")
        shutil.copy(f"{start.prefix}.{level}", folder / level / "npkterm-ptyexec")
    return folder


def driver() -> Path:
    done = subprocess.run([VULKAN / "scripts/build_driver.sh"], stdout=subprocess.PIPE, text=True, env=os.environ | {"NPKVULKAN_BUILD_DIR": str(CACHE / "driver")})
    assert done.returncode == 0, done.stdout
    return Path(done.stdout.split()[-1])


class Desk:
    """An X server with nobody else on it, and the program in it"""
    NAME, KIND = "npkterm", b"npkterm"

    def __init__(self, path: Path, *options, env=None, settings="", wait=True, shell="/bin/bash"):
        self.path, self.home = path, Path(tempfile.mkdtemp(prefix="npkterm-home-"))
        self.out, self.app = self.home / "out", None
        self.out.mkdir()
        (self.home / ".bashrc").write_text(RC)
        self.conf = self.home / ".config/npkterm/npkterm.conf"
        if settings:
            self.conf.parent.mkdir(parents=True)
            self.conf.write_text(settings)
        for _ in range(20):
            self.number = random.SystemRandom().randint(9001, 20000)
            self.files = [Path(f"/tmp/.X11-unix/X{self.number}"), Path(f"/tmp/.X{self.number}-lock")]
            if any(f.exists() for f in self.files):
                continue
            self.server = subprocess.Popen(["Xvfb", f":{self.number}", "-screen", "0", "1280x800x24", "-nolisten", "tcp", "-noreset", "-dpi", "96"], stderr=subprocess.DEVNULL)
            end = time.monotonic() + 20
            while not self.files[0].exists() and self.server.poll() is None and time.monotonic() < end:
                time.sleep(0.01)
            if self.server.poll() is None:
                break
        gone = "WAYLAND_DISPLAY", "XAUTHORITY", "DESKTOP_STARTUP_ID", "DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "NPKTERM_SETTINGS", "NPKGUI_RENDERER", "PROMPT_COMMAND", "ENV", "BASH_ENV"
        self.env = {k: v for k, v in os.environ.items() if k not in gone} | {"DISPLAY": f":{self.number}", "HOME": str(self.home), "SHELL": shell, "NPKGUI_RENDERER": "processor",
                                                                                 # Nobody of the desktop that the test runs on hears of it, or gets its keys
                                                                                 "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nowhere", "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=/nowhere"} | (env or {})
        self.x = x_side.X(f":{self.number}")
        self.mine = self.x.window()
        try:
            self.start(*options, wait=wait)
        except AssertionError:
            self.__exit__(None)
            raise

    def start(self, *options, wait=True):
        self.app = subprocess.Popen([self.path / self.NAME, *map(str, options)], env=self.env, cwd=self.home, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if wait:
            self.until(lambda: self.windows(), "for a window", 30)
            # In a new home the fonts are looked for while it runs already, and letters may get another size then
            self.until((self.home / ".cache/npkgui/fonts-1.index").exists, "for the fonts", 60)
            self.look_at(self.windows()[0])

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        if kind and (keep := os.environ.get("NPKTERM_PICTURES")) and self.w in self.windows():
            self.picture(Path(keep) / f"{self.number}.ppm")
        for p in (self.app, self.server):
            if p.poll() is None:
                p.terminate()
            p.wait()
        for f in self.files:
            f.unlink(missing_ok=True)
        self.app.stdout.close()
        self.app.stderr.close()
        self.x.close()
        shutil.rmtree(self.home, ignore_errors=True)

    def until(self, done, what="", seconds=15.0):
        end = time.monotonic() + seconds
        while not (v := done()):
            assert time.monotonic() < end, f"waited in vain {what}"
            time.sleep(0.01)
        return v

    # What the X server knows
    def windows(self) -> list[int]:
        out = []
        for w in self.x.children():
            try:
                if (p := self.x.prop(w, "WM_CLASS")) and self.KIND in p[1] and self.x.attributes(w)[26] == 2:
                    out.append(w)
            except AssertionError:
                pass                # it is gone already
        return out

    def title(self, w=None) -> str:
        return (self.x.prop(w or self.w, "_NET_WM_NAME") or ("", b""))[1].decode()

    def pixels(self, x, y, width, height) -> list[bytes]:
        b = self.x.pixels(self.w, x, y, width, height)
        return [b[i:i + 3] for i in range(0, len(b), 4)]

    def picture(self, path):
        _, _, width, height = self.x.place(self.w)
        b = self.x.pixels(self.w, 0, 0, width, height)
        path.write_bytes(b"P6 %d %d 255\n" % (width, height) + b"".join(b[i:i + 3][::-1] for i in range(0, len(b), 4)))

    def clipboard(self, selection="CLIPBOARD") -> bytes | None:
        self.x.convert(self.mine, selection, "UTF8_STRING")
        m = self.x.wait(lambda m: m[0] & 127 == 31)
        if struct.unpack_from("<I", m, 20)[0] == 0:
            return None
        self.x.events.clear()
        kind, data = self.x.prop(self.mine, "TEST", remove=True)
        if kind != "INCR":
            return data
        whole = b""
        while True:
            self.x.wait(lambda m: m[0] & 127 == 28 and m[16] == 0)
            _, data = self.x.prop(self.mine, "TEST", remove=True)
            if not data:
                return whole
            whole += data

    # What somebody does
    def tool(self, *words):
        subprocess.run(["xdotool", *map(str, words)], env=self.env, check=True)

    def look_at(self, w):
        self.w = w
        self.tool("windowfocus", "--sync", w)
        time.sleep(0.05)

    def key(self, *keys):
        self.tool("key", "--delay", "15", *keys)

    def line(self, text):
        self.tool("type", "--delay", "4", text)
        self.key("Return")

    def click(self, x, y, button=1):
        self.tool("mousemove", "--window", self.w, x, y, "sleep", 0.03, "click", button)

    def ask(self, command, name=None) -> str:
        """What a command prints, when the shell in front of somebody runs it"""
        name = name or f"{random.SystemRandom().randrange(1 << 40)}"
        self.line(f"({command}) >~/out/{name} 2>&1; touch ~/out/{name}.done")
        self.until((self.out / f"{name}.done").exists, f"for {command}")
        return (self.out / name).read_text().strip()

    def wish_closed(self, w=None):
        """As the button of a window manager does"""
        self.x.tell(w or self.w, "WM_PROTOCOLS", self.x.atom("WM_DELETE_WINDOW"), 0)
        self.x.sync()

    def ended(self, code=0, seconds=10):
        self.until(lambda: self.app.poll() is not None, "for the end of the program", seconds)
        assert self.app.returncode == code, (self.app.returncode, self.app.stderr.read()[-300:])

    def dialog(self) -> bool:
        """Whether there's a question in the middle: everything else is darker then"""
        assert self.w in self.windows(), "the window is gone"
        return sum(self.pixels(3, 3, 1, 1)[0]) < self.bright - 6

    def remember(self):
        self.bright = self.until(lambda: sum(self.pixels(3, 3, 1, 1)[0]), "for a picture")


def alive(pid) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except FileNotFoundError:
        return False


def shell(path):
    with Desk(path, "--size=100x30") as d:
        assert d.ask("stty size") == "30 100"
        assert d.ask('echo "$TERM $COLORTERM"') == "xterm-256color truecolor" and d.ask("tty").startswith("/dev/pts/")
        pid = int(d.ask("echo $PPID $$").split()[1])
        # Nothing stands in the way of a program that runs as somebody else
        assert d.ask("grep NoNewPrivs /proc/self/status").split()[1] == "0"
        if subprocess.run(["sudo", "-n", "true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            assert d.ask("sudo -n id -u") == "0"
        # A window of another size
        d.x.resize(d.w, 500, 300)
        d.until(lambda: d.x.place(d.w)[2:] == (500, 300))
        time.sleep(0.2)
        high, cols = map(int, d.ask("stty size").split())
        assert 55 <= cols <= 62 and 13 <= high <= 17, (cols, high)
        d.line(r"printf '\033]0;Gr\303\266\303\237e \342\210\256\007'")
        d.until(lambda: d.title() == "Größe ∮", "for a title")
        # Letters that are larger
        for _ in range(3):
            d.key("ctrl+plus")
        assert int(d.ask("stty size").split()[1]) < cols - 8
        d.key("ctrl+0")
        assert d.ask("stty size") == f"{high} {cols}"
        # Everything of it, the lines that are out of sight too
        d.line("clear; seq 1 2000; touch ~/out/counted")
        d.until((d.out / "counted").exists, "for numbers")
        d.ask("true")                           # everything before this has been seen
        d.key("ctrl+shift+a", "ctrl+shift+c")
        text = d.until(lambda: d.clipboard(), "for what was copied").decode().split("\n")
        assert [l for l in text if re.fullmatch(r"\d+", l)] == [str(i) for i in range(1, 2001)]
        # Ctrl+C reaches the program in it, and a shell that ends takes the window with it
        d.line("sleep 1000; echo $? >~/out/stopped")
        time.sleep(0.3)
        d.key("ctrl+c")
        assert d.ask("echo well") == "well"
        assert alive(pid)
        d.line("exit 3")
        d.ended()
        assert not alive(pid)


def tabs(path):
    with Desk(path, "--size=90x24") as d:
        height = lambda: int(d.ask("stty size").split()[0])
        alone = height()
        d.line("mkdir -p ~/here/there; cd ~/here/there; N=one")
        assert d.ask("echo $N") == "one"
        d.key("ctrl+shift+t")
        # The new one begins in the same folder, and there is a row of names now
        assert d.ask("pwd") == str(d.home / "here/there") and height() < alone
        d.line("N=two")
        d.key("ctrl+shift+t")
        assert d.ask("echo $N-") == "-"
        d.line("N=three")
        who = lambda: d.ask("echo $N")
        for keys, want in ((["ctrl+Next"], "one"), (["ctrl+Next"], "two"), (["ctrl+Prior", "ctrl+Prior"], "three"), (["alt+1"], "one"), (["alt+2"], "two"), (["alt+9"], "three"), (["ctrl+Tab"], "one"), (["ctrl+shift+Tab"], "three")):
            d.key(*keys)
            assert who() == want, (keys, want)
        # To another place: one, three, two
        d.key("ctrl+shift+Prior", "alt+2")
        assert who() == "three"
        d.key("alt+3")
        assert who() == "two"
        d.key("ctrl+shift+Next")                # it is the last one already
        assert who() == "two"
        # Each has its name, and the window that of the one in front
        for n, name in enumerate(("first", "second", "third"), 1):
            d.key(f"alt+{n}")
            d.line(rf"printf '\033]2;{name}\007'")
            d.until(lambda: d.title() == name, f"for the title {name}")
        d.key("alt+2")
        d.until(lambda: d.title() == "second")
        # One rings that nobody looks at: a mark is on it until somebody does
        marks = lambda n: sum(p[0] > p[2] + 60 for p in d.pixels(*spot(d, n)))       # blue, as nobody has chosen another accent colour
        before = marks(0)
        d.key("alt+1")
        gone = d.home / "gone"
        d.line(rf"until [ -e {gone} ]; do sleep 0.05; done; printf '\a'")
        d.key("alt+3")
        d.until(lambda: d.title() == "third", "for the third one")
        gone.touch()
        d.until(lambda: marks(0) > before + 20, "for the mark of a bell")
        d.key("alt+1", "alt+3")
        d.until(lambda: marks(0) == before, "for the end of the mark")
        # The pointer: another one, a new one, one that ends
        x, y, w, h = spot(d, 1)
        d.click(x + 30, y + h // 2)
        d.until(lambda: d.title() == "second", "for the second by a click")
        d.click(x + 30, y + h // 2, button=2)
        d.until(lambda: d.title() == "third", "for what comes after the one that was closed")
        d.line("exit")
        d.until(lambda: d.title() == "first")
        assert height() == alone
        d.line("exit")
        d.ended()


def spot(d, n, of=3):
    """Where the name of a terminal is, in pixels: x, y, width, height"""
    width = min(260, (d.x.place(d.w)[2] - 48) // of)
    return 4 + n * (width + 2), 38, width - 34, 30


def windows(path):
    with Desk(path, "--size=80x20") as d:
        first = d.w
        d.line("cd /usr; N=first")
        assert d.ask("echo $N") == "first"
        d.key("ctrl+shift+n")
        d.until(lambda: len(d.windows()) == 2, "for a second window")
        second = next(w for w in d.windows() if w != first)
        d.look_at(second)
        assert d.ask("pwd; echo $N-") == "/usr\n-"
        d.look_at(first)
        assert d.ask("echo $N") == "first"
        # The program goes on as long as one is there
        d.key("ctrl+shift+q")
        d.until(lambda: d.windows() == [second], "for the end of the first window")
        d.look_at(second)
        assert d.ask("echo still") == "still"
        d.key("ctrl+shift+n")
        d.until(lambda: len(d.windows()) == 2, "for a third window")
        for w in d.windows():
            d.wish_closed(w)
        d.ended()


def closing(path):
    with Desk(path, "--size=80x20") as d:
        pid = int(d.ask("echo $PPID $$").split()[1])
        d.remember()
        d.line("sleep 1000 & echo $! >~/out/back; sleep 2000")
        back = int(d.until(lambda: (d.out / "back").exists() and (d.out / "back").read_text().strip(), "for a number"))
        front = d.until(lambda: subprocess.run(["pgrep", "-P", str(pid), "-f", "sleep 2000"], stdout=subprocess.PIPE, text=True).stdout.split(), "for a program")[0]
        # Something runs: somebody is asked, and says no in three ways
        d.wish_closed()
        d.until(d.dialog, "for a question")
        d.key("Escape")
        d.until(lambda: not d.dialog(), "for the end of the question")
        d.key("ctrl+shift+w")
        d.until(d.dialog, "for a question about one terminal")
        d.key("Tab", "Tab", "Return")
        d.until(lambda: not d.dialog(), "for the end of the question")
        d.key("ctrl+shift+q")
        d.until(d.dialog, "for another question")
        d.key("Tab", "Return")
        d.until(lambda: not d.dialog(), "for the end of the question")
        assert d.windows() and alive(front) and alive(back) and d.app.poll() is None
        # And then yes: who ran there has heard of it
        d.wish_closed()
        d.until(d.dialog, "for the last question")
        d.key("shift+Tab", "Return")
        d.ended()
        d.until(lambda: not alive(pid) and not alive(front), "for the end of those who ran in it", 3)
        if alive(back):
            os.kill(back, signal.SIGKILL)
    # A program that doesn't want to end is ended
    with Desk(path, "-e", "/bin/sh", "-c", "trap '' HUP TERM; echo $$ >out/pid; while :; do sleep 0.1; done") as d:
        pid = int(d.until(lambda: (d.out / "pid").exists() and (d.out / "pid").read_text().strip(), "for a number"))
        d.remember()
        d.wish_closed()
        d.ended()
        d.until(lambda: not alive(pid), "for the end of who doesn't want to", 3)


def settings(path):
    usual = None
    with Desk(path, "--size=80x24") as d:
        usual = d.ask("stty size")
        assert usual == "24 80" and not d.conf.exists()
        d.remember()
        # The letters become larger with the keys of a slider, and everything else stays as it is usual
        d.key("ctrl+comma")
        d.until(d.dialog, "for the preferences")
        d.key("Tab", "Tab", "Tab", "Right", "Right", "Right", "Right", "Escape")
        d.until(lambda: not d.dialog(), "for the end of the preferences")
        d.until(d.conf.exists, "for the file")
        kept = dict(l.split(" = ") for l in d.conf.read_text().splitlines() if not l.startswith("#"))
        assert kept == {"font": kept["font"], "size": "17", "line-height": "100", "margin": "6", "lines": "100000", "colors-of-window": kept["colors-of-window"], "bold-is-bright": "no", "copy-what-is-selected": "no", "ask-before-paste": "yes"}, kept
        assert int(d.ask("stty size").split()[1]) < 70
        assert d.conf.stat().st_mode & 0o077 == 0 or d.conf.stat().st_mode & 0o022 == 0
        d.line("exit")
        d.ended()
        # And it is so the next time, too: as many cells, in a larger window
        width = 80 * 8 + 12
        d.start("--size=80x24")
        assert d.ask("stty size") == "24 80" and d.x.place(d.w)[2] > width + 80, d.x.place(d.w)
    # A file by somebody's own hand, with mistakes
    with Desk(path, "--size=80x24", settings="# mine\n\n size=20 \nline-height = 9999999999\nmargin = -3\nnonsense\n= 5\nlines = 50\nask-before-paste = perhaps\nfont =\ncolour = blue") as d:
        assert d.ask("stty size") == "24 80" and d.x.place(d.w)[2] > 80 * 11
        d.line("clear; seq 1 3000; touch ~/out/counted")
        d.until((d.out / "counted").exists, "for numbers")
        d.ask("true")
        d.key("ctrl+shift+a", "ctrl+shift+c")
        numbers = [int(l) for l in d.until(d.clipboard, "for what was copied").decode().split("\n") if l.isdigit()]
        assert numbers[-1] == 3000 and 70 <= len(numbers) <= 1100, len(numbers)
    # Nobody can write there: that is said, and nothing else happens
    with Desk(path, env={"NPKTERM_SETTINGS": "/proc/nowhere/npkterm.conf"}) as d:
        d.remember()
        d.key("ctrl+comma")
        d.until(d.dialog, "for the preferences")
        d.key("Tab", "Tab", "Tab", "Right", "Escape")
        d.until(lambda: not d.dialog(), "for the end of the preferences")
        assert d.ask("echo well") == "well"


def options(path):
    def run(*words):
        nowhere = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")} | {"XDG_RUNTIME_DIR": "/nowhere"}
        r = subprocess.run([path / "npkterm", *words], env=nowhere, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
        return r.returncode, r.stdout, r.stderr
    code, out, err = run("--help")
    assert code == 0 and not err and all(o in out for o in ("-e", "--working-directory", "--size", "--title", "--full-screen", "--version"))
    code, out, err = run("--version")
    assert (code, err) == (0, "") and re.fullmatch(r"npkterm \d+\.\d+\.\d+\n", out)
    for words, code, part in ((("--wide",), 64, "--wide isn't an option"), (("--size=100",), 64, "isn't a size"), (("--size=1x1",), 64, "isn't a size"), (("-e",), 64, "no program"), (("-e", "no-such-program"), 127, "no-such-program"), (("-e", "/etc/passwd"), 127, "/etc/passwd")):
        got = run(*words)
        assert got[0] == code and not got[1] and part in got[2], (words, got)
    # Without a display there's nothing to show
    if not os.access("/dev/dri/card0", os.R_OK) and not os.access("/dev/dri/card1", os.R_OK):
        code, out, err = run()
        assert code == 2 and "npkterm" in err, (code, out, err)
    # Arguments go on as they are, and the window ends with the program
    with Desk(path, "--working-directory=/usr/bin", "--title=My own", "--size=60x10", "-e", "sh", "-c", 'pwd >"$HOME/out/a"; printf "%s|" "$@" >>"$HOME/out/a"; stty size >>"$HOME/out/a"; read x', "me", "a b", "--help", "", "ü'\"") as d:
        d.until(lambda: (d.out / "a").exists() and (d.out / "a").read_text().endswith("\n"), "for a file")
        d.until(lambda: "10 60" in (d.out / "a").read_text(), "for its size", 5)
        assert (d.out / "a").read_text() == "/usr/bin\na b|--help||ü'\"|10 60\n", (d.out / "a").read_text()
        d.until(lambda: d.title() == "My own", "for the title")
        d.key("Return")
        d.ended()
    # What fails at once stays, so that somebody can read why
    with Desk(path, "-e", "sh", "-c", "echo sorry; exit 7") as d:
        def said():
            d.key("ctrl+shift+a", "ctrl+shift+c")
            return b"sorry" in (text := d.clipboard() or b"") and b"7" in text
        d.until(said, "for its code")
        assert d.app.poll() is None
        d.wish_closed()
        d.ended()


def installed(path):
    """What scripts/install.sh puts somewhere starts from there, by its link, and has the words of other languages and everything else beside it"""
    with tempfile.TemporaryDirectory(prefix="npkterm-prefix-") as folder:
        built, prefix = Path(folder) / "built", Path(folder) / "prefix"
        built.mkdir()
        shutil.copy(path / "npkterm", built / "npkterm.O2")
        shutil.copy(path / "npkterm-ptyexec", built / "npkterm_ptyexec.O2")
        said = subprocess.run([ROOT / "scripts/install.sh", prefix], env=os.environ | {"NPKTERM_BUILT": str(built)}, stdout=subprocess.PIPE, text=True, check=True).stdout
        assert said.split()[-1] == f"{prefix}/bin/npkterm" and (prefix / "lib/npkterm/bin/npkvk_drv").exists()
        entry = prefix / "share/applications/org.npkgui.npkterm.desktop"
        assert (prefix / "share/icons/hicolor/scalable/apps/org.npkgui.npkterm.svg").exists() and entry.exists()
        if shutil.which("desktop-file-validate"):
            subprocess.run(["desktop-file-validate", entry], check=True)
        with Desk(prefix / "bin", "-e", "sh", "-c", "echo; exit 7", env={"LANGUAGE": "de", "LC_ALL": "de_DE.UTF-8"}) as d:
            def said():
                d.key("ctrl+shift+a", "ctrl+shift+c")
                return b"Beendet mit dem Code 7" in (d.clipboard() or b"")
            d.until(said, "for some German")
            assert d.app.poll() is None


def letters(path):
    """The system's fonts are there without anything of npkgui's index of them, and they are found while the program runs"""
    have = subprocess.run(["fc-list", ":lang=ja", "file"], stdout=subprocess.PIPE, text=True).stdout.strip() if shutil.which("fc-list") else ""
    if not have:
        return
    with Desk(path, "--size=40x10") as d:
        d.until((d.home / ".cache/npkgui/fonts-1.index").exists, "for the index of the fonts", 30)
        d.line(r"clear; printf '\u65e5\u65e5\u65e5\n\U10fffd\U10fffd\n'; sleep 100")
        # A character that a font has isn't a box with a number in it, which is what one that no font has looks like: the edge of a box is as wide as its cells
        edge = lambda row, wide: max(sum(sum(p) > 300 for p in d.pixels(6, 42 + 17 * row + y, 8 * wide, 1)) for y in range(17))
        d.until(lambda: edge(1, 1) >= 5, "for the box of a character that no font has")
        d.until(lambda: 1 <= edge(0, 2) and d.pixels(6, 42, 16, 17) == d.pixels(22, 42, 16, 17), "for two characters that are the same")
        assert any(sum(p) > 300 for p in d.pixels(6, 42, 16, 17)) and not all(sum(p) > 300 for p in d.pixels(6, 46, 1, 10))


def dying_driver(path):
    """Numbers are printed while the driver of the graphics card is killed: none is missing, and who prints them doesn't notice"""
    env = {"NPKGUI_DRIVER": str(driver()), "NPKGUI_RENDERER": "gpu", "LP_NUM_THREADS": "2"}
    with Desk(path, "--size=80x24", env=env) as d:
        d.line("for i in $(seq 1 3000); do echo n$i; [ $((i % 10)) = 0 ] && sleep 0.01; done; touch ~/out/done")
        # Of this program, and of no other one
        drivers = lambda: [int(p) for p in subprocess.run(["pgrep", "-P", str(d.app.pid), "npkvk"], stdout=subprocess.PIPE, text=True).stdout.split()]
        one = d.until(drivers, "for the driver", 30)[0]
        time.sleep(0.5)
        assert not (d.out / "done").exists(), "the numbers were faster than the driver"
        os.kill(one, signal.SIGKILL)
        d.until((d.out / "done").exists, "for the last number", 60)
        pid = int(d.ask("echo $PPID $$").split()[1])
        d.key("ctrl+shift+a", "ctrl+shift+c")
        text = d.until(d.clipboard, "for what was copied").decode().split("\n")
        assert [l for l in text if re.fullmatch(r"n\d+", l)] == [f"n{i}" for i in range(1, 3001)]
        assert alive(pid) and d.app.poll() is None
        # What is seen is right, too: as the processor draws it
        d.line("clear; N=1")
        d.until(lambda: len(set(d.pixels(6, 42, 200, 17))) > 4, "for a picture by the processor")
        d.line("exit")
        d.ended()


PARTS = {"shell": shell, "tabs": tabs, "windows": windows, "closing": closing, "settings": settings, "options": options, "installed": installed, "letters": letters, "driver": dying_driver}


def main():
    names = sys.argv[1:] or list(PARTS)
    for tool in ("Xvfb", "xdotool"):
        if not shutil.which(tool):
            sys.exit(f"{tool} isn't here")
    folder, bad = programs(), []
    try:
        with ThreadPoolExecutor(4) as pool:
            jobs = [(name, level, pool.submit(PARTS[name], folder / level)) for name in names for level in ("O2", "O0")]
            for name, level, job in jobs:
                try:
                    job.result()
                except Exception as e:
                    at = [f for f in traceback.extract_tb(e.__traceback__) if f.filename == __file__ and f.name in (PARTS[name].__name__, name, "<lambda>")]
                    bad.append(f"{name} ({level}), line {at[0].lineno if at else '?'}: {type(e).__name__} {e}")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    assert not bad, "\n".join(bad)
    print(f"TRM-23 PASS: {', '.join(names)}, each at -O0 and -O2")


if __name__ == "__main__":
    main()

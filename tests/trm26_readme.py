#!/usr/bin/env python3
"""WP-TRM-26 (AT-TRM-22) -- the README: its program is the one in examples/, which runs a command in a window of a real X server, says how that has ended and runs it once more; and every name, option, key and language that it speaks of is there."""

from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

from suite import LEVELS, ROOT, Program
import trm23_app

TEXT = (ROOT / "README.md").read_text()
EXAMPLE = (ROOT / "examples/run_in_pane.npk").read_text()


class Runner(trm23_app.Desk):
    NAME, KIND = "run_in_pane", b"org.example.runner"


def program(path: Path):
    """Once more, as often as somebody says so, and each time with what the command says now"""
    with tempfile.TemporaryDirectory() as folder, Runner(path, f"echo ran >>{folder}/runs; read code <{folder}/code; echo $code; exit ${{code:-1}}", wait=False) as d:
        said = Path(folder)
        d.until(d.windows, "for a window", 30)
        d.look_at(d.windows()[0])
        runs = lambda: (said / "runs").read_text().count("ran") if (said / "runs").exists() else 0
        label = lambda: d.pixels(130, 40, 300, 26)
        # There is no code to read yet
        d.until(lambda: runs() == 1, "for the command")
        d.until(lambda: len(set(label())) > 1, "for its end")
        seen = {}
        for code in "7070":
            (said / "code").write_text(code)
            before = runs()
            d.click(50, 56)
            d.until(lambda: runs() == before + 1, "for the command, once more")
            time.sleep(0.3)
            d.until(lambda: len(set(label())) > 1, "for its end")
            assert seen.setdefault(code, label()) == label(), f"another text for the code {code}"
        assert seen["0"] != seen["7"]
    # What still runs ends with the window
    with tempfile.TemporaryDirectory() as folder, Runner(path, f"echo $$ >{folder}/who; exec sleep 1000") as d:
        who = Path(folder) / "who"
        d.until(lambda: who.exists() and who.read_text().strip(), "for the command")
        d.wish_closed()
        d.ended()
        assert not trm23_app.alive(int(who.read_text()))


def names() -> str:
    given = set()
    for module, some in re.findall(r'^pub use "\.\./([^"]+)"\.(\*|\{[^}]*\});', (ROOT / "src/api/npkterm_api.npk").read_text(), re.M):
        there = set(re.findall(r"^pub (?:async |thread )?(?:func|struct|enum|trait|error|fixed [\w\[\]]+):(\w+)", (ROOT / "src" / module).read_text(), re.M))
        asked = there if some == "*" else set(re.findall(r"\w+", some))
        assert asked <= there, asked - there
        given |= asked
    table = TEXT[TEXT.index("| What runs |"):TEXT.index("The pane calls no service")]
    gone = set(re.findall(r"`(\w+)`", table)) - given
    assert not gone, f"the README has names that the API hasn't: {sorted(gone)}"
    options = re.search(r'HELP = "(.*?)";', (ROOT / "src/bin/npkterm.npk").read_text())[1]
    for option in re.findall(r"`?npkterm (--?[a-z][a-z-]*)", TEXT):
        assert option in options, f"{option} isn't an option"
    source = "".join(p.read_text() for p in (ROOT / "src").rglob("*.npk"))
    keys = set(re.findall(r'shortcut\(ui, "([^"]+)"', source))
    spoken = set(re.findall(r"`([^`]+)`", re.sub(r"```.*?```", "", TEXT, flags=re.S)))
    assert keys and all(k in spoken or k.replace("Shift+", "") in spoken for k in keys), f"keys that the README doesn't name: {sorted(keys - spoken)}"
    words = len(list((ROOT / "assets/words").glob("*.po")))
    said = re.search(r"It speaks ([^.]*)\.", TEXT)[1]
    assert len(re.split(r", | and ", said)) == words + 1, said
    for link in re.findall(r"\]\((?!http|#)([^)]+)\)", TEXT):
        assert (ROOT / link).exists(), f"{link} isn't there"
    return f"{len(given)} names, {len(keys)} keys and {words + 1} languages"


def main():
    for part in re.search(r"```nitpick\n(.*?)```", TEXT, re.S)[1].strip().split("\n\n"):
        assert part in EXAMPLE, f"this isn't in examples/run_in_pane.npk:\n{part}"
    there = names()
    for tool in ("Xvfb", "xdotool"):
        if not shutil.which(tool):
            sys.exit(f"{tool} isn't here")
    example, start = Program(ROOT / "examples/run_in_pane.npk"), Program(ROOT / "src/bin/npkterm_ptyexec.npk")
    for level in LEVELS:
        with tempfile.TemporaryDirectory(prefix="npkterm-readme-") as folder:
            shutil.copy(f"{example.prefix}.{level}", Path(folder) / "run_in_pane")
            shutil.copy(f"{start.prefix}.{level}", Path(folder) / "npkterm-ptyexec")
            program(Path(folder))
    print(f"TRM-26 PASS: the program of the README at both levels, {there}")


if __name__ == "__main__":
    main()

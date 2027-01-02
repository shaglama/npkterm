#!/usr/bin/env python3
"""The blueprint against itself and against the code: every file is in the file tree and belongs to one work package, each gate belongs to one and has a result, every port has what it offers. What only shows a shell knows neither
films nor sounds nor the bus, and what works on bytes and cells knows no window. Raw pointers are only where the system is called, where a pane keeps the address of something, and where cells are moved. Types that lists hold
have names that no other repository uses: the compiler takes two of the same name for one."""

from collections import defaultdict
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PLAN = (ROOT / "research/NPKTERM-MASTER-BLUEPRINT.md").read_text()
# Everything that a program with a pane is linked with
STACK = "nitpick/lib", *(f"npk{name}/src" for name in ("audio", "bus", "compress", "gui", "img", "render-fb", "render-gpu", "render-scene", "shader", "svg", "text-bidi", "text-shape", "vulkan"))


def rows(prefix: str, count: int) -> dict[str, list[str]]:
    """The cells of a table whose first one is `PREFIXnn`; names of the plan, in brackets, left out"""
    found = {}
    for line in PLAN.splitlines():
        if m := re.match(rf"\| \*\*`({prefix}\d\d)`\*\* \|", line):
            assert m[1] not in found, f"{m[1]} is there twice"
            found[m[1]] = [re.sub(r"\([^)]*\)", "", cell).strip() for cell in line.split(" | ")]
    want = {f"{prefix}{n:02}" for n in range(1, count + 1)}
    assert set(found) == want, f"rows of {prefix}: {sorted(want ^ set(found))}"
    return found


def spelled(name: str) -> list[str]:
    """a.{b,c} is a.b and a.c, as often as there are braces"""
    m = re.fullmatch(r"(.*?)\{([^}]*)\}(.*)", name)
    return [q for part in m[2].split(",") for q in spelled(m[1] + part + m[3])] if m else [name]


# What git has, or would have
files = {str(p.relative_to(ROOT)) for folder in ("src", "tools", "scripts", "research", "roadmap", "assets", "docs", "examples", "tests", ".github") for p in (ROOT / folder).rglob("*")
         if p.is_file() and not {"__pycache__", ".pending"} & set(p.parts)} | {"LICENSE", "README.md", "nitpick.toml", ".gitignore"}

# --- Work packages, their files and gates
owner, gated = {}, set()
for wp, cells in rows("WP-TRM-", 28).items():
    for name in re.findall(r"`([^`]+)`", cells[2]):
        for one in spelled(name):
            # A folder with all that is in it, or a file
            for path in [f for f in files if f.startswith(one)] if one.endswith("/") else [one]:
                assert path not in owner, f"{path} belongs to {owner[path]} and {wp}"
                owner[path] = wp
    gates = set(re.findall(r"AT-TRM-\d\d", cells[-1]))
    assert gates, f"{wp} names no gate"
    gated |= gates
named = set(re.findall(r"^\d+\. \*\*`(AT-TRM-\d\d)`", PLAN, re.M))
assert named == gated and len(named) == 24, sorted(named ^ gated)
free = {"LICENSE", "research/NPKTERM-MASTER-BLUEPRINT.md", "roadmap/PHASE0-CHECKLIST.md"}
assert set(owner) == files - free, sorted(set(owner) ^ (files - free))
for port, cells in rows("PORT-TRM-", 11).items():
    code = "".join((ROOT / name).read_text() for name in re.findall(r"`(src/[^`]+)`", cells[1]))
    names = re.findall(r"`([A-Za-z_]\w*)`", cells[2])
    gone = [name for name in names if not re.search(rf"^pub (?:thread )?(?:async )?(?:func|struct|enum|trait|error|fixed \w+):{name}\b", code, re.M)]
    assert names and not gone, f"{port} doesn't have {gone}"

# --- The file tree
start = PLAN.index("```\nnpkterm/")
tree, folders = set(), []
for line in PLAN[start:PLAN.index("\n```", start + 5)].splitlines():
    if m := re.match(r"((?:│   |    )*)[├└]── ([\w./-]+)$", line):
        folders[len(m[1]) // 4:] = [m[2].strip("/")]
        if not m[2].endswith("/"):
            tree.add("/".join(folders))
there = {f for f in files if not f.startswith(("tests/", "assets/", "."))}
assert there == tree, f"the file tree is wrong: {sorted(there ^ tree)}"

# --- Results
said = {gate for row in re.findall(r"^\| (`AT-TRM.*?) \|", (ROOT / "roadmap/MILESTONES.md").read_text(), re.M) for gate in re.findall(r"AT-TRM-\d\d", row)}
assert said == named, sorted(said ^ named)
used = "".join(p.read_text() for p in [ROOT / "scripts/ci.sh", *(ROOT / "tests").glob("*.py")])
spoken = {f"AT-TRM-{int(n):02}" for group in re.findall(r"AT-TRM-((?:\d\d(?:\.\.\d\d)?(?:, )?)+)", used) for n in re.findall(r"\d\d", group)}
assert not spoken - named, f"nobody knows {sorted(spoken - named)}"

# --- The code
RAW = {"src/pty/pty_session.npk"}
# What works on bytes and cells has from the toolkit only what knows neither a window nor a system
ALONE = {"npkgui/src/system/os_files.npk", "npkgui/src/system/hash_index.npk", "npkgui/src/text/utf8.npk", "npkgui/src/text/segmenter.npk", "npkgui/src/ui/events.npk", "npkgui/src/host/host_types.npk", "npkgui/src/host/keymap.npk"}
KNOWN = {"parser": {"npkgui"}, "contracts": set(), "term": {"npkcompress", "npkgui", "npkimg"}, "protocols": {"npkgui"}, "pty": {"nitpick", "npkgui"}, "widget": {"npkgui", "npkimg", "npkrender-scene", "npktext-shape"}, "app": {"npkgui"}, "api": set(),
         "bin": {"nitpick", "npkgui"}, "seed": set()}
sources = {str(p.relative_to(ROOT)): re.sub(r"//.*", "", p.read_text()) for p in (ROOT / "src").rglob("*.npk")}
for name, code in sources.items():
    plain = re.sub(r'"[^"]*"', '""', code)
    assert not re.search(r"\b(flt32|flt64)\b", plain), f"{name} works with floating point"
    assert name in RAW or not re.search(r"wild_ptr|wild_slice|\bwild\b", plain), f"{name} has raw pointers"
    part, used = name.split("/")[1], {m for m in re.findall(r'^(?:pub )?use "(?:\.\./)+([^"]+)"', code, re.M) if (ROOT.parent / m.split("/")[0]).is_dir() and not (ROOT / "src" / m.split("/")[0]).is_dir()}
    others = {m.split("/")[0] for m in used} - KNOWN[part]
    assert not others, f"{name} knows {sorted(others)}"
    assert part in ("widget", "app", "bin") or {m for m in used if m.startswith("npkgui/")} <= ALONE, f"{name} knows a window"
held, lists = defaultdict(set), defaultdict(set)
for root in ROOT / "src", *(ROOT.parent / name for name in STACK):
    assert root.is_dir(), f"{root} is missing"
    for path in root.rglob("*.npk"):
        if not {"seed", "bin", "tests"} & set(path.relative_to(root).parts):
            code = re.sub(r"//.*", "", path.read_text())
            for name in re.findall(r"^(?:pub )?(?:struct|enum):(\w+)", code, re.M):
                held[name].add(str(root))
            for name in re.findall(r"\b(?:List|list_init::)<(\w+)>", code):
                lists[name].add(str(root))
twice = {name: sorted(held[name]) for name in lists if str(ROOT / "src") in held[name] and len(held[name] & lists[name]) > 1}
assert not twice, f"others have types of the same names: {twice}"
print(f"the blueprint agrees with itself and with {len(files)} files, {len(named)} gates and {len(rows('PORT-TRM-', 11))} ports")

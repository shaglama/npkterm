Model: Neon
Date: 2026-12-27
Project: `npkterm` (Linux-Native Zero-Libc PTY Engine, Hardened 14-State VT500/Kitty Parser, LZ4-Backed `16`-Byte Cell Grid & GPU/Framebuffer Terminal Emulator in Nitpick)
Target Repository: `https://github.com/shaglama/npkterm` (initial commit `35ef4e31a1e71df5e192f5c39d3d21c60255e157`, `Apache-2.0`)
Platform Scope: **100% Linux-Focused** (Zero Windows ConPTY or macOS BSD-PTY shims; `/dev/ptmx` + Linux 4.13+ `TIOCGPTPEER` race-free slave fd + `pidfd_open` + `epoll` coalescing)
Companion Repositories: `npkcompress` (`e934f11`), `npkimg` (`91ed846`), `npktext-bidi` (`389a115`), `npktext-shape` (`c7bd6c3`), `npkrender-gui` (`c3dab1e`), `npkbus` (`b0e6b5c`), `npkgui` (`80aed38`)
Mandate: `safety > correctness > performance > all else` (`100% --extra-picky=no-wildx`, zero C dependencies, total-function ANSI/VT500/Kitty state machine, `CVE-2026-26982` & `GHSA-mhff-mv4q-fp63` escape-sequence firewall, `OSC 133` `nitpick-ide` click-to-source, Z3/`npkprove` + NIKOS `SAFE`)

# `npkterm` Master Architecture & Parallel Implementation Blueprint

## 1. Executive Mandate & Linux-Native Terminal Architecture

**`shaglama/npkterm`** (`NPKTerm -- Terminal Library in Nitpick`, initial commit `35ef4e31a1e71df5e192f5c39d3d21c60255e157`) is Nitpick's **Linux-native, zero-C, escape-sequence-hardened virtual terminal engine and embeddable `npkgui` widget**. It serves simultaneously as:
1. **The Embeddable IDE Build, REPL & Proof Console** inside **`nitpick-ide`** (with native **`OSC 133` (`A/B/C/D`) FinalTerm semantic prompt tracking** and 1-click jump-to-source on `npkc`, `NIKOS`, and `npkprove` file/line/column diagnostics), and
2. **A Standalone 120-FPS Desktop Linux Terminal Emulator** (`npkterm-app`) combining `Ghostty 1.4`-class protocol fidelity ([ghostty.org](https://ghostty.org/docs/install/release-notes/1-4-0)) and `foot`-class row-damage efficiency ([foot.ini(5)](https://man.archlinux.org/man/foot.ini.5.en)) with **`100% --extra-picky=no-wildx` formal memory safety** and seamless `npkvulkan -> npkrender-fb` GPU-crash survival!

Historically, terminal emulators treat untrusted PTY byte streams (`curl`, `git log`, SSH logs, build outputs) as implicit command channels into the host desktop—leading directly to critical 2025–2026 RCE and DoS vulnerabilities (**`CVE-2026-26982`** paste/drop control-byte injection in Ghostty, **`GHSA-mhff-mv4q-fp63`** Oct 2026 Kitty graphics 4-GiB PNG alloc DoS & SHM OOB in Ghostty, **`CVE-2025-43929`** unprompted executable launch in Kitty, and **`CVE-2022-45063` / `45872`** `OSC 50` / `DECRQSS` echoback RCEs). `npkterm` treats the PTY byte stream as an **adversarial network boundary**:
- **Zero C Dependencies**: Direct Linux `sys()` calls for `/dev/ptmx`, atomic **`TIOCGPTPEER` (`0x00005441`)** slave FD creation, `TIOCSWINSZ` (`0x00005414`), and race-free **`pidfd_open`** child lifecycle tracking inside `npkgui`'s `epoll` loop.
- **Total-Function 14-State VT500 / Kitty Parser (`0` Echoback Leaks, `0` Unbounded Buffers)**: Every byte `0x00..0xFF` transitions deterministically in `O(1)` time with zero panics, zero arbitrary query-string reflection back to the PTY, strict 8-bit C1 (`0x80..0x9F`) rejection in UTF-8 mode, pre-allocation Kitty Graphics header/SHM bounds checks, and a **`100 ms` `DECSET 2026` synchronized-output watchdog**.
- **Cache-Tight `16`-Byte `TermCell` + `npkcompress` LZ4 Cold Scrollback**: `80 x 24` screen takes just `30 KiB`; cold `64`-row scrollback pages compress transparently via `npkcompress` LZ4 (`4x–8x` memory reduction on `100,000`-line compiler logs) while reflowing cleanly on window resize!

## 2. Verified Linux Kernel PTY `ioctl` ABI & Eight Terminal CVEs Defeated

### 2.1 LP64-Verified Linux Kernel PTY `ioctl` Constants (`/usr/include/termios.h`, `<asm-generic/ioctls.h>`)

Verified directly via C `sizeof` / constant extraction on x86_64 Linux LP64:

| Linux PTY `ioctl` / Syscall | Argument Layout | Exact Request Hex | Nitpick `int64` Decimal | Exact Role in `npkterm` Linux PTY Engine |
| :--- | :---: | :---: | :---: | :--- |
| `TIOCSPTLCK` | `int32` (`0` = unlock) | `0x40045431` | `1074025521` | Unlock slave PTY after opening `/dev/ptmx` (`O_RDWR \| O_NOCTTY \| O_NONBLOCK \| O_CLOEXEC`). |
| `TIOCGPTPEER` *(Linux 4.13+)* | `int32` flags (`O_RDWR \| O_NOCTTY`) | `0x00005441` | `21569` | **Primary race-free slave FD open** directly from master FD (no `/dev/pts/N` path race or chroot/namespace breakage!). |
| `TIOCGPTN` | `uint32` (`pts_num`) | `0x80045430` | `2147767344` | Query `/dev/pts/<N>` number for diagnostic display & fallback slave open. |
| `TIOCSCTTY` | `int32` (`0`) | `0x0000540E` | `21518` | Assign slave FD as controlling terminal in child process immediately after `setsid()`. |
| `TIOCGWINSZ` | `8`-byte `struct winsize` | `0x00005413` | `21523` | Query current `{ u16 ws_row, ws_col, ws_xpixel, ws_ypixel }`. |
| `TIOCSWINSZ` | `8`-byte `struct winsize` | `0x00005414` | `21524` | Atomic character + pixel resize (`SIGWINCH` + `DECSET 2048` in-band resize notification). |
| `SYS_pidfd_open` *(x86_64: `434`, aarch64: `434`)* | `(pid_t pid, uint32 flags)` | Syscall `434` | `434` | Register child shell/build process directly in `epoll` without global `SIGCHLD` signal-handler races! |

### 2.2 Eight Modern Terminal Escape-Sequence & Graphics CVEs Neutralized by `npkterm`

| CVE / Advisory | Affected Terminal | Root Cause | How `npkterm` Eliminates It by Construction |
| :--- | :--- | :--- | :--- |
| **`CVE-2026-26982`** *(Mar 2026)* | Ghostty `< 1.3.0` | Clipboard paste & drag-and-drop paths failed to strip `0x1B` (`ESC`, allowing `\x1b[201~` bracketed-paste breakout!) and `0x03` (`Ctrl+C`) -> RCE ([NVD](https://nvd.nist.gov/vuln/detail/CVE-2026-26982)). | `is_safe_bracketed_paste_byte` strips all C0 `< 0x20` (except `\t` and optional `\n`) and `0x7F` (`DEL`); bytes `>= 0x80` pass that byte filter, and `is_safe_paste_scalar` then drops C1 controls (`U+0080..U+009F`) and undecodable bytes after UTF-8 decoding. Both run on *both* paste and file/text drop, and `npkterm` shows a multiline-command confirmation bar! |
| **`GHSA-mhff-mv4q-fp63`** *(Oct 2026)* | Ghostty `<= 1.3.1` | Kitty Graphics checked PNG dimensions only *after* decoding (allocations approaching 4 GiB), did not check shared-memory size/offset (`S=`/`O=`) against the mapped object, and a `/tmp` byte-prefix check plus a symlink TOCTOU let it read or delete unintended local files ([GitHub Advisory](https://github.com/ghostty-org/ghostty/security/advisories/GHSA-mhff-mv4q-fp63)). | `validate_kitty_gfx_payload` runs on the result of `npkimg`'s non-allocating header probe (`src/codecs/probe.npk`) *before* allocating (`w, h <= 8192`, `req_bytes <= 64 MiB`), checks `shm_off <= shm_total_bytes - req_bytes`, disables `t=f`/`t=t` filesystem reads by default, and enforces `npkcompress` output caps! |
| **`CVE-2025-43929`** *(2025)* | Kitty `< 0.41.0` | Clicking filenames/URLs executed local binaries without user confirmation ([SentinelOne](https://www.sentinelone.com/vulnerability-database/cve-2025-43929/)). | `npkterm` **never** `execve`s clicked targets; `OSC 8` links display full unspoofed destination URLs and dispatch strictly through `npkbus` XDG `OpenURI` portal or `nitpick-ide` editor buffer open. |
| **`CVE-2022-45063`** & **`CVE-2022-45872`/`47583`** | `xterm < 375` (`45063`); `iTerm2 < 3.4.18` (`45872`); `mintty < 3.6.3` (`47583`) | The `OSC 50 ; ?` font query (`45063`) and the reply to an invalid `DCS $ q` (`DECRQSS`) request (`45872`, `47583`) reflected attacker-controlled bytes back to the PTY stdin -> command execution ([dgl.cx](https://dgl.cx/2023/09/ansi-terminal-security)). | **Zero arbitrary string reflection**: title/font/color-palette string readback queries are dropped; `DECRQSS` echoes only fixed compile-time integer status templates; `OSC 52` clipboard *read* (`?`) is disabled by default. |
| **`CVE-2022-24130`** | `xterm` Sixel graphics | Out-of-bounds write via crafted Sixel `!` repeat counts & raster dimensions. | Optional Sixel compatibility path routes into the exact same `64 MiB` / `8192 x 8192` pre-clamped RGBA canvas as Kitty Graphics with checked `int64` `x, y` cursors. |
| **`CSI n b` (`REP`) & `DECSET 2026` Freeze DoS** | Multiple modern VTs | `CSI 2147483647 b` repeats last glyph 2 billion times; an unclosed `CSI ? 2026 h` freezes rendering forever when a TUI crashes. | `clamp_csi_rep_count` clamps `REP` to `rows * cols` (`<= 65,536`), and `decset2026_sync_expired` flushes frame updates automatically after **`100 ms`** (the protocol fixes no timeout; [Contour](https://contour-terminal.org/release-notes/) resumes after `150 ms`). |
| **`OSC 7` Hostname SSRF / Stall** | VTs calling `gethostbyname` on `OSC 7` | `OSC 7 ; file://evil.attacker.tld/path` triggers synchronous DNS lookup / exfiltration beacon on remote SSH output. | `osc7_parse_local_cwd` compares the `OSC 7` authority strictly against cached local `uname().nodename` bytes (**zero DNS sockets**!). |
| **8-Bit C1 (`0x80..0x9F`) Smuggling** | Legacy ISO-2022 VTs | `0x9B` (`CSI`) / `0x9D` (`OSC`) bypasses UTF-8 log sanitizers that filter only `0x1B` (`ESC`). | 8-bit C1 control recognition is **permanently disabled in UTF-8 mode**; only 7-bit `ESC [` / `ESC ]` / `ESC P` enter control states. |

## 3. Data Structures, Protocols & Rendering Pipeline

### 3.1 Cache-Tight `16`-Byte `TermCell`, UAX #29 Cluster Side-Table & LZ4 Scrollback

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ TermCell (16 Bytes Exact — 4 Cells per 64-Byte CPU Cache Line!)              │
├──────────────────────┬──────────────────────┬──────────────────┬─────────────┤
│ u32 ch_or_cluster    │ u32 fg_packed        │ u32 bg_packed    │ u16 attrs   │
│ Bit 31=0: Unicode scalar │ Bit 31=0: 24-bit RGB │ Bit 31=0: 24-bit RGB │ Bold/Italic │
│ Bit 31=1: 31-bit index   │ Bit 31=1: Palette    │ Bit 31=1: Palette    │ Wide/Cont   │
│   into RowClusterPool    │   0..255 / Default   │   0..255 / Default   │ UL style    │
│                          │                      │                      │ + u16 link  │
└──────────────────────┴──────────────────────┴──────────────────┴─────────────┘
```

- **Zero-Allocation Common Case + Full Unicode 18 ZWJ Fidelity**: 99.9% of terminal cells (ASCII, single-scalar Box Drawing, CJK wide glyphs) fit inline in `ch_or_cluster` (`Bit 31 == 0`, `0` heap pointers!). Multi-scalar UAX #29 extended grapheme clusters (ZWJ family/skin-tone emoji, Indic conjuncts, VS15/VS16 presentation selectors) set `Bit 31 == 1` and index a compact per-row `RowClusterPool`.
- **Logical-Line Reflow & `npkcompress` LZ4 Cold Pages**: Each `TermRow` tracks a `wrapped_continuation: bool` flag. Resizing `cols` rejoins soft-wrapped rows and re-splits at exact `wcwidth` (`0`, `1`, `2`) boundaries while preserving cursor and selection anchors! Scrollback splits into:
  - **Hot Ring (`2,048` rows, uncompressed)**: Instant `< 50 us` mouse-wheel / touchpad kinetic scrolling.
  - **Cold Pages (`64`-row chunks compressed via `npkcompress` LZ4)**: Up to `100,000` lines in `< 16 MiB` RAM, decompressed on demand into a 4-page LRU view cache!

### 3.2 Modern TUI Protocol Suite & `nitpick-ide` `OSC 133` Integration

1. **Kitty Keyboard Protocol (`CSI > flags u`, `CSI < number u`, `CSI = flags ; mode u`, `CSI ? u`)**: Full progressive-enhancement bitmask (`DISAMBIGUATE_ESCAPE_CODES = 1`, `REPORT_EVENT_TYPES = 2`, `REPORT_ALTERNATE_KEYS = 4`, `REPORT_ALL_KEYS_AS_ESCAPE_CODES = 8`, `REPORT_ASSOCIATED_TEXT = 16`) with separate `16`-deep bounded push/pop stacks for the primary and alternate (`DECSET 1049`) screens so a crashed `nvim`/`helix` session never strands the user's shell in raw key-reporting mode ([Kitty Keyboard Spec](https://sw.kovidgoyal.net/kitty/keyboard-protocol/)).
2. **Kitty Graphics Protocol (`APC G <k=v,...> ; <base64> ST`)**: Supports `a=t/T/p/d/q`, `f=24` (RGB), `f=32` (RGBA), and `f=100` (PNG decoded via pure-Nitpick **`npkimg`**!), `z`-index layering under/over text cells, cell-clipped sub-rectangles, and `64 MiB` total per-tab GPU/CPU texture eviction LRU ([Kitty Graphics Spec](https://sw.kovidgoyal.net/kitty/graphics-protocol/)).
3. **`OSC 133` FinalTerm Semantic Prompts & `npkc`/`NIKOS` Click-to-Source**:
   - Tracks `OSC 133 ; A` (prompt start), `B` (command input start), `C` (command output start), and `D ; <exit_code>` (command finished — painting a subtle green/red gutter pill per command block and enabling `Ctrl+Shift+Up/Down` jump-between-prompts and 1-click "Copy Last Command Output"!).
   - Incremental zero-regex line scanner recognizes `path/to/file.npk:line:col` diagnostics from `npkc`, `NIKOS`, and `npkprove`, turning them into clickable links that jump directly to the exact line/column in `nitpick-ide`'s `IdeCodeEditorAnvil`!
4. **Procedural Pixel-Exact Box-Drawing, Braille & Powerline Renderer**:
   - `U+2500..U+257F` (Box Drawing), `U+2580..U+259F` (Block Elements), `U+2800..U+28FF` (Braille 2x4 dot matrices used by terminal sparklines/charts!), and `U+E0B0..U+E0D4` (Powerline arrows/dividers) are synthesized procedurally at exact integer pixel cell edges—eliminating inter-row hairline gaps and missing-glyph tofu across every font, on both `npkvulkan` and `npkrender-fb`!

## 4. Repository Layout & Frozen 11-Port Contract (`PORT-TRM-01..11`)

Aligning directly with `LICENSE`, `README.md`, `research/`, `roadmap/`, and `src/` in `shaglama/npkterm` (`35ef4e3`):

```
npkterm/
├── LICENSE                                  # Existing Apache-2.0
├── README.md                                # Linux TIOCGPTPEER PTY, 14-state VT/Kitty firewall, LZ4 scrollback & OSC 133 guide
├── nitpick.toml                             # Pure Nitpick (--extra-picky=no-wildx); links npkcompress, npkimg, npktext-*, npkrender-gui, npkbus, npkgui
├── research/
│   └── NPKTERM-MASTER-BLUEPRINT.md          # This master blueprint
├── roadmap/
│   └── MILESTONES.md                        # Track A..F parallel execution checklist & 2026 terminal CVE matrix
├── scripts/
│   ├── build.sh                             # npkc --extra-picky=no-wildx builder (libnpkterm + standalone npkterm-app)
│   ├── verify_seed.sh                       # Phase-0 seed -O0/-O2 parity + NIKOS SAFE gate
│   ├── verify_nikos_all.sh                  # NIKOS & npkprove gate across all 11 ports
│   └── run_headless_term_ci.sh              # vttest, Ghostty/Kitty CVE regression, 500 MiB/s parser throughput & pixel-golden CI
├── src/
│   ├── bin/
│   │   └── npkterm_app.npk                  # WP-TRM-23: Standalone npkterm-app executable
│   ├── contracts/
│   │   ├── term_types.npk                   # PORT-TRM-01: TermCell (16B), CellAttrs, ColorSpec, CursorShape, TermModeFlags, TermLimits, ETrm*
│   │   └── vt_actions.npk                   # PORT-TRM-02: VtAction algebraic union (PrintScalar, ExecuteC0, CsiDispatch, OscDispatch, ApcKittyGfx)
│   ├── pty_linux/
│   │   └── linux_pty_pidfd.npk              # PORT-TRM-03: Zero-libc /dev/ptmx + TIOCGPTPEER + TIOCSWINSZ + pidfd_open + 256 KiB coalesced epoll reader
│   ├── parser/
│   │   ├── vt500_state_machine.npk          # PORT-TRM-04: Total-function 14-state VT500/UTF-8 parser (8-bit C1 blocked, <=32 CSI params, <=64KiB OSC)
│   │   ├── query_firewall.npk               # PORT-TRM-05: Zero-reflection query policy & write-only OSC 52
│   │   ├── rep_sync_guard.npk               # PORT-TRM-05: clamp_csi_rep_count & decset2026_sync_expired
│   │   └── security_firewall.npk            # PORT-TRM-05: CVE-2026-26982 paste/drop sanitizer, zero-reflection query guard, REP clamp, DECSET 2026 100ms watchdog
│   ├── grid/
│   │   ├── cell_grid_reflow.npk             # PORT-TRM-06: Primary + Alt (1049) screens, UAX #29 cluster pool, wcwidth, soft-wrap reflow & row-dirty bitmask
│   │   └── lz4_scrollback.npk               # PORT-TRM-07: 2,048-row hot ring + 100,000-row npkcompress LZ4 cold-page store + sub-ms viewport search
│   ├── protocols/
│   │   ├── kitty_kbd_mouse.npk              # PORT-TRM-08: Kitty Keyboard CSI-u 16-deep stacks, SGR 1006 cell / 1016 pixel mouse, DECSET 2004 & 2048 resize
│   │   ├── kitty_graphics_canvas.npk        # PORT-TRM-09: Pre-alloc GHSA-mhff-mv4q-fp63 validator + npkimg PNG/RGB/RGBA inline placement LRU
│   │   └── osc133_ide_links.npk             # PORT-TRM-10: OSC 133 A/B/C/D prompt blocks, zero-DNS OSC 7, unspoofed OSC 8 & npkc/NIKOS diagnostic linker
│   └── widget/
│       ├── procedural_glyphs.npk            # PORT-TRM-11: draw_procedural_box_braille_powerline
│       ├── row_renderer.npk                 # WP-TRM-21: Row-dirty npkrender-gui renderer & cell shaper
│       └── terminal_anvil.npk               # PORT-TRM-11: npkgui TerminalAnvil widget + procedural Box/Braille/Powerline renderer + AT-SPI2 Role.Terminal
└── tests/
    ├── test_vt500_and_cve_firewall.npk      # CVE-2026-26982, GHSA-mhff-mv4q-fp63, CVE-2022-45063, C1 smuggling, REP 2B & DECSET 2026 timeout proofs
    ├── test_grid_reflow_and_lz4.npk         # Unicode 18 ZWJ clusters, 120->40->120 col reflow invariants & 100k-line LZ4 scrollback round-trip
    ├── test_linux_pty_tiocgptpeer.npk       # Live Linux /dev/ptmx + TIOCGPTPEER + TIOCSWINSZ + pidfd_open spawn/exit & 100 MiB burst throughput test
    └── test_procedural_glyphs_golden.npk    # Pixel-exact Box Drawing, Braille chart & Powerline seamless join verification on Vulkan & Framebuffer
```

| Port ID | Module Path | Exported Contracts | Consumers |
| :--- | :--- | :--- | :--- |
| **`PORT-TRM-01`** | `src/contracts/term_types.npk` | `TermCell` (`16` B), `CellAttrs`, `ColorSpec`, `TermModeFlags`, `TermLimits`, `ETrm*` | All `npkterm` modules, `npkgui` |
| **`PORT-TRM-02`** | `src/contracts/vt_actions.npk` | `VtAction`, `CsiParams32`, `PromptZone` (`OSC 133`), `DiagLinkSpan` | `PORT-TRM-04..11` |
| **`PORT-TRM-03`** | `src/pty_linux/linux_pty_pidfd.npk` | `LinuxPtySession` (`TIOCGPTPEER`, `TIOCSWINSZ`, `pidfd_open`, `epoll` coalescer) | `PORT-TRM-11`, `nitpick-ide` |
| **`PORT-TRM-04`** | `src/parser/vt500_state_machine.npk` | `VtParser14` (`feed_bytes` total function, UTF-8 DFA, 7-bit-only control entry) | `PORT-TRM-05..11` |
| **`PORT-TRM-05`** | `src/parser/security_firewall.npk`, `src/parser/query_firewall.npk`, `src/parser/rep_sync_guard.npk` | `is_safe_bracketed_paste_byte`, `is_safe_paste_scalar`, `sanitize_paste_payload`, `clamp_csi_rep_count`, `decset2026_sync_expired` | `PORT-TRM-08`, `PORT-TRM-11` |
| **`PORT-TRM-06`** | `src/grid/cell_grid_reflow.npk` | `TermScreenGrid`, `RowClusterPool`, `resize_with_reflow`, `take_dirty_rows` | `PORT-TRM-07..11` |
| **`PORT-TRM-07`** | `src/grid/lz4_scrollback.npk` | `Lz4ScrollbackRing` (`2,048` hot + `100,000` cold `npkcompress` rows + incremental search) | `PORT-TRM-11` |
| **`PORT-TRM-08`** | `src/protocols/kitty_kbd_mouse.npk` | `encode_key_kitty_or_legacy`, `encode_mouse_sgr1006`, `encode_inband_resize_2048` | `PORT-TRM-11` |
| **`PORT-TRM-09`** | `src/protocols/kitty_graphics_canvas.npk` | `validate_kitty_gfx_payload`, `KittyImageAtlas` (`npkimg` PNG/RGBA -> `npkrender-gui` image cache) | `PORT-TRM-11` |
| **`PORT-TRM-10`** | `src/protocols/osc133_ide_links.npk` | `Osc133Tracker`, `osc7_parse_local_cwd`, `scan_npk_diagnostic_links` | `PORT-TRM-11`, `nitpick-ide` |
| **`PORT-TRM-11`** | `src/widget/terminal_anvil.npk`, `src/widget/procedural_glyphs.npk`, `src/bin/npkterm_app.npk` | `TerminalAnvil` (`npkgui` widget), `draw_procedural_box_braille_powerline`, `npkterm-app` | `npkgui`, `nitpick-ide`, desktop users |

## 5. Parallel 26-Work-Package Execution Matrix (`WP-TRM-01..26`, 6 Concurrent Tracks)

- **Track A (`WP-TRM-01..04`) — `16`-Byte Cell Contracts & Zero-Libc Linux `TIOCGPTPEER` / `pidfd_open` PTY Engine**
- **Track B (`WP-TRM-05..09`) — Total-Function 14-State VT500 Parser & 2026 Escape-Sequence Security Firewall**
- **Track C (`WP-TRM-10..14`) — Primary/Alt Grid, UAX #29 ZWJ Clusters, Logical Reflow & `npkcompress` LZ4 Scrollback**
- **Track D (`WP-TRM-15..19`) — Kitty Keyboard, Kitty Graphics (`npkimg`), SGR Mouse & `OSC 133` IDE Diagnostic Linker**
- **Track E (`WP-TRM-20..23`) — Procedural Box/Braille/Powerline Renderer, `npkrender-gui` `TerminalAnvil` & `npkbus` AT-SPI2**
- **Track F (`WP-TRM-24..26`) — NIKOS / `npkprove` Soundness Proofs, `vttest`/CVE Suite & `500 MiB/s` Throughput CI**

A WP writes only the files its row names, plus a unit test of its own at `tests/unit/<WP ID>.npk`. Where rows share a file (`part 1`, `part 2`, ...), each part depends on the one before it, so two of them never run at the same time.

| WP ID | Track | Work Package Title | Exclusive Writable File(s) | Primary Deliverables | Prerequisites | Verification Gate |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **`WP-TRM-01`** | A | Skeleton Init & `16`-Byte `TermCell` Contracts (`PORT-TRM-01`, `02`) | `nitpick.toml`, `scripts/build.sh`, `scripts/verify_seed.sh`, `src/contracts/term_types.npk`, `src/contracts/vt_actions.npk` | `nitpick.toml`, `src/contracts/term_types.npk` (`sizeof(TermCell) == 16`), `src/contracts/vt_actions.npk` | Repo `35ef4e3` | `AT-TRM-01` |
| **`WP-TRM-02`** | A | Zero-Libc Linux `/dev/ptmx` + `TIOCGPTPEER` Spawner (`PORT-TRM-03`) | `src/pty_linux/linux_pty_pidfd.npk` (part 1) | `TIOCSPTLCK` (`0x40045431`), atomic `TIOCGPTPEER` (`0x00005441`), `setsid`, `TIOCSCTTY` (`0x0000540E`), env sanitizer | `WP-TRM-01` | `AT-TRM-02` |
| **`WP-TRM-03`** | A | `pidfd_open` Child Monitor & `TIOCSWINSZ` Pixel/Cell Resizer | `src/pty_linux/linux_pty_pidfd.npk` (part 2) | Syscall `434` `pidfd_open` `epoll` exit reaper, exit code read with `waitid(P_PIDFD, ..., WEXITED)` (`247` on x86_64; `0` `SIGCHLD` races!) + `8`-byte `winsize` (`0x00005414`) | `WP-TRM-02` | `AT-TRM-02` |
| **`WP-TRM-04`** | A | `256 KiB` Coalesced Non-Blocking PTY Reader & Write Ring | `src/pty_linux/linux_pty_pidfd.npk` (part 3), `tests/test_linux_pty_tiocgptpeer.npk` | Frame-budgeted (`<= 4 ms`) PTY burst reader that keeps up with the kernel line discipline (`>= 80%` of a read-and-discard loop) without starving `60/120 Hz` UI redraw | `WP-TRM-03` | `AT-TRM-03` |
| **`WP-TRM-05`** | B | Total-Function 14-State VT500 + UTF-8 DFA (`PORT-TRM-04`) | `src/parser/vt500_state_machine.npk` (part 1) | Table-driven Paul Williams parser, well-formed UTF-8 (`U+FFFD` replacement), 8-bit C1 (`0x80..0x9F`) rejection | `WP-TRM-01` | `AT-TRM-04` |
| **`WP-TRM-06`** | B | Bounded `CsiParams32` (`:` Subparams) & `64 KiB` OSC/DCS/APC Framing | `src/parser/vt500_state_machine.npk` (part 2) | SGR `4:3` curly underline / `38:2::r:g:b` truecolor subparameter support (empty colour-space id; the widespread `38:2:r:g:b` form is accepted too) + hard `64 KiB` string accumulator cap | `WP-TRM-05` | `AT-TRM-04` |
| **`WP-TRM-07`** | B | `CVE-2026-26982` Paste/Drop Sanitizer & Multiline Confirm (`PORT-TRM-05`) | `src/parser/security_firewall.npk` | `is_safe_bracketed_paste_byte` stripping `ESC`/`Ctrl+C`/`DEL`/NUL and `is_safe_paste_scalar` dropping decoded C1 on paste & drop + multiline preview bar | `WP-TRM-05` | `AT-TRM-05` |
| **`WP-TRM-08`** | B | Zero-Reflection Query Firewall & `OSC 52` Write-Only Toast Policy | `src/parser/query_firewall.npk` | Drops `OSC 50`/title/palette string queries (`CVE-2022-45063`), safe numeric `DA1`/`DSR`/`DECRQSS`, `OSC 52` read blocked | `WP-TRM-06` | `AT-TRM-06` |
| **`WP-TRM-09`** | B | `CSI n b` (`REP`) Clamper & `DECSET 2026` `100 ms` Sync Watchdog | `src/parser/rep_sync_guard.npk` | `clamp_csi_rep_count` (`<= rows * cols`) + `decset2026_sync_expired` auto-flush on stalled TUI frames | `WP-TRM-06` | `AT-TRM-07` |
| **`WP-TRM-10`** | C | Primary + Alternate (`DECSET 1049`) Grids & Cursor/Scroll-Region Engine | `src/grid/cell_grid_reflow.npk` (part 1) | `DECSTBM` top/bottom margins, origin mode (`DECOM`), insert/replace, `DECSC`/`DECRC` cursor save, tab stops | `WP-TRM-06` | `AT-TRM-08` |
| **`WP-TRM-11`** | C | Unicode 18 `wcwidth` & `RowClusterPool` UAX #29 Grapheme Side-Table | `src/grid/cell_grid_reflow.npk` (part 2) | East Asian Wide (`2`-cell), combining marks (`0`-cell), ZWJ emoji & VS15/VS16 width promotion (`PORT-TRM-06`) | `WP-TRM-10` | `AT-TRM-09` |
| **`WP-TRM-12`** | C | Logical-Line Soft-Wrap Reflow & Selection Anchor Preservation | `src/grid/cell_grid_reflow.npk` (part 3) | Lossless `cols` shrink/expand reflowing wrapped lines, cursor `(row, col)`, and active text selections | `WP-TRM-11` | `AT-TRM-10` |
| **`WP-TRM-13`** | C | `Lz4ScrollbackRing` (`2,048` Hot + `100,000` `npkcompress` Cold Rows, `PORT-TRM-07`) | `src/grid/lz4_scrollback.npk` (part 1) | `64`-row LZ4 block compression (`4x–8x` RAM savings), 4-page LRU decode cache & kinetic scroll viewport | `WP-TRM-12` | `AT-TRM-11` |
| **`WP-TRM-14`** | C | Incremental Scrollback Substring Search & Match Highlighter | `src/grid/lz4_scrollback.npk` (part 2), `tests/test_grid_reflow_and_lz4.npk` | Forward/backward case-smart UTF-8 search across hot & LZ4-compressed cold scrollback pages | `WP-TRM-13` | `AT-TRM-11` |
| **`WP-TRM-15`** | D | Kitty Keyboard Protocol (`CSI > flags u`) & Dual 16-Deep Stacks (`PORT-TRM-08`) | `src/protocols/kitty_kbd_mouse.npk` (part 1) | Full 5-flag Kitty progressive enhancement + independent main/alt stacks auto-popped on alt-screen exit | `WP-TRM-10` | `AT-TRM-12` |
| **`WP-TRM-16`** | D | SGR `1006` Cell/Pixel (`1016`) Mouse, `DECSET 2004` & `2048` In-Band Resize | `src/protocols/kitty_kbd_mouse.npk` (part 2) | Drag/motion/wheel encoding, Shift-bypass selection in TUIs, and Ghostty-compatible `CSI 48 ; rows ; cols ; height_px ; width_px t` resize | `WP-TRM-07`, `WP-TRM-15` | `AT-TRM-12` |
| **`WP-TRM-17`** | D | `GHSA-mhff-mv4q-fp63` Pre-Alloc Kitty Graphics Validator & `npkimg` Atlas (`PORT-TRM-09`) | `src/protocols/kitty_graphics_canvas.npk` | `validate_kitty_gfx_payload` (`<= 8192x8192`, `<= 64 MiB`, SHM bounds, `t=f/t` off by default) + PNG/RGBA placement LRU | `WP-TRM-06`, `WP-TRM-10` | `AT-TRM-13` |
| **`WP-TRM-18`** | D | `OSC 133` (`A/B/C/D`) Semantic Prompts & Zero-DNS `OSC 7` CWD (`PORT-TRM-10`) | `src/protocols/osc133_ide_links.npk` (part 1) | Exit-status gutter pills, `Ctrl+Shift+Up/Down` prompt jump, "Copy Command Output" & `uname`-matched `OSC 7` | `WP-TRM-10` | `AT-TRM-14` |
| **`WP-TRM-19`** | D | Unspoofed `OSC 8` Hyperlinks & `npkc`/`NIKOS`/`npkprove` Diagnostic Scanner | `src/protocols/osc133_ide_links.npk` (part 2) | Full-URI hover preview -> `npkbus` `OpenURI` portal (`CVE-2025-43929` safe!) + 1-click `file.npk:line:col` IDE jump | `WP-TRM-18` | `AT-TRM-15` |
| **`WP-TRM-20`** | E | Procedural Pixel-Exact Box-Drawing, Block, Braille & Powerline Synthesizer | `src/widget/procedural_glyphs.npk` | `U+2500..259F`, `U+2800..28FF`, `U+E0B0..E0D4` crisp integer-snapped vector geometry (zero font gaps/tofu!) | `WP-TRM-01` | `AT-TRM-16` |
| **`WP-TRM-21`** | E | Row-Dirty `npkrender-gui` Renderer & `npktext-bidi`/`shape` Cell Shaper | `src/widget/row_renderer.npk`, `tests/test_procedural_glyphs_golden.npk` | Per-row dirty bitmask + BiDi/HarfBuzz-parity shaping + curly/colored underlines + Vulkan/Framebuffer parity | `WP-TRM-11`, `WP-TRM-20` | `AT-TRM-17` |
| **`WP-TRM-22`** | E | `TerminalAnvil` (`npkgui` Widget, `PORT-TRM-11`), Tabs/Splits & `npkbus` AT-SPI2 | `src/widget/terminal_anvil.npk` | Embeddable IDE/desktop widget, primary/clipboard X11/Wayland selection, IME preedit & `Role.Terminal` screen-reader | `WP-TRM-04`, `WP-TRM-07..09`, `WP-TRM-14`, `WP-TRM-16`, `WP-TRM-17`, `WP-TRM-19`, `WP-TRM-21` | `AT-TRM-18`, `AT-TRM-19` |
| **`WP-TRM-23`** | E | Standalone `npkterm-app` Binary & Live `npkvulkan -> npkrender-fb` Failover | `src/bin/npkterm_app.npk` | Zero-C Linux desktop terminal executable surviving mid-session GPU driver fault without losing shell PTY! | `WP-TRM-22` | `AT-TRM-20` |
| **`WP-TRM-24`** | F | NIKOS & `npkprove` Formal Soundness Gate Across All 11 Ports | `scripts/verify_nikos_all.sh` | `SROA -> ikos-pp -> ikos-analyzer` `0` errors / `0` warnings across parser, firewall, grid, scrollback & protocols | `WP-TRM-01..23` | `AT-TRM-21` |
| **`WP-TRM-25`** | F | `1,000,000`-Byte Adversarial Fuzz, `vttest` Conformance & `-O0 == -O2` Gate | `tests/test_vt500_and_cve_firewall.npk` | Random/structured ANSI+Kitty fuzzer (`0` panics) + `vttest` cursor/wrap/charset suite + `-O0/-O2` grid parity | `WP-TRM-24` | `AT-TRM-08`, `AT-TRM-21` |
| **`WP-TRM-26`** | F | Release Packaging, `nitpick-ide` Integration Guide & `run_headless_term_ci.sh` | `README.md`, `roadmap/MILESTONES.md`, `scripts/run_headless_term_ci.sh` | Complete `README.md`, `roadmap/MILESTONES.md`, and deterministic headless Linux CI runner | `WP-TRM-25` | `AT-TRM-22` |

## 6. Verbatim Live-Verified Phase-0 Seed (`src/seed/npkterm_seed.npk`)

Compiled directly with live `npkc --extra-picky=no-wildx` (`3f8b455` and `2ab8d2c`, static zero-libc Linux ELF `-O0` exit `0` == `-O2` exit `0`) and is NIKOS-clean (`SROA -> ikos-pp -> ikos-analyzer`: **`51` checks: `45` ok, `6` unreachable, `0` errors, `0` warnings**). This covers the calls the harness makes with fixed arguments, not every input, and NIKOS does not model Nitpick traps such as `IntOverflow`; discharge `npkc --obligations` for those.

```nitpick
// Phase-0 Executable Seed & NIKOS Formal Soundness Harness for npkterm (shaglama/npkterm, Linux-only).
mod:npkterm_seed;

pub fixed int64:IOCTL_TIOCSPTLCK  = 1074025521i64; // 0x40045431 (LP64 verified)
pub fixed int64:IOCTL_TIOCGPTN    = 2147767344i64; // 0x80045430 (LP64 verified)
pub fixed int64:IOCTL_TIOCGPTPEER = 21569i64;      // 0x00005441 (Linux 4.13+ race-free slave fd!)
pub fixed int64:IOCTL_TIOCSWINSZ  = 21524i64;      // 0x00005414 (struct winsize = 8 bytes)

// 1. Pre-Allocation Kitty Graphics Protocol Geometry & SHM Bounds Validator (defeats Ghostty GHSA-mhff-mv4q-fp63 4-GiB DoS & SHM OOB!).
pub func:validate_kitty_gfx_payload = bool(int64:width_px, int64:height_px, int64:bpp, int64:shm_off, int64:shm_total_bytes, int64:max_image_bytes) pure never fails {
    if ((width_px < 1i64) || (width_px > 8192i64)) { pass false; }
    if ((height_px < 1i64) || (height_px > 8192i64)) { pass false; }
    if ((bpp != 1i64) && (bpp != 2i64) && (bpp != 3i64) && (bpp != 4i64)) { pass false; }
    int64:cap = is (max_image_bytes < 0i64) : 0i64 : (is (max_image_bytes > 67108864i64) : 67108864i64 : max_image_bytes);
    int64:req_bytes = (width_px * height_px) * bpp;
    if (req_bytes > cap) { pass false; }
    if ((shm_off < 0i64) || (shm_total_bytes < req_bytes)) { pass false; }
    if (shm_off > (shm_total_bytes - req_bytes)) { pass false; }
    pass true;
};

// 2. Hardened Bracketed-Paste (`DECSET 2004`) Byte Sanitizer (defeats Ghostty CVE-2026-26982 raw ESC / Ctrl+C paste RCE!).
// Allows printable UTF-8 (`>= 0x20`, excluding `0x7F` DEL), `\t` (`0x09`), and `\n` (`0x0A`, when `allow_multiline == true`);
// strips `0x1B` ESC (preventing `\x1b[201~` breakout!), `0x03` ETX (Ctrl+C), NUL and every other C0 control.
// Bytes `>= 0x80` pass here: whether one belongs to a character or to a C1 control is only known after UTF-8 decoding,
// so the paste path MUST also run `is_safe_paste_scalar` on each decoded scalar and drop bytes that do not decode.
pub func:is_safe_bracketed_paste_byte = bool(uint8:b, bool:allow_multiline) pure never fails {
    if (b == 9u8) { pass true; }
    if (b == 10u8) { pass allow_multiline; }
    if ((b < 32u8) || (b == 127u8)) { pass false; }
    pass true;
};

// Decoded-scalar half of the paste sanitizer: C1 controls (`U+0080..U+009F`, 8-bit CSI/OSC/DCS), surrogates and out-of-range values drop.
pub func:is_safe_paste_scalar = bool(uint32:cp, bool:allow_multiline) pure never fails {
    if (cp == 9u32) { pass true; }
    if (cp == 10u32) { pass allow_multiline; }
    if ((cp < 32u32) || (cp == 127u32)) { pass false; }
    if ((cp >= 128u32) && (cp <= 159u32)) { pass false; }
    if ((cp >= 55296u32) && (cp <= 57343u32)) { pass false; }
    pass (cp <= 1114111u32);
};

// 3. `CSI n b` (`REP`) Repeat & `DECSET 2026` Synchronized-Output Watchdog Clamper (defeats 2-billion-cell OOM & hung TUI freeze!).
pub func:clamp_csi_rep_count = int64(int64:raw_param, int64:grid_max_cells) pure never fails {
    int64:gmax = is (grid_max_cells < 1i64) : 1i64 : (is (grid_max_cells > 65536i64) : 65536i64 : grid_max_cells);
    if (raw_param <= 1i64) { pass 1i64; }
    if (raw_param > gmax) { pass gmax; }
    pass raw_param;
};

pub func:decset2026_sync_expired = bool(bool:sync_active, int64:sync_start_ms, int64:now_ms, int64:timeout_ms) pure never fails {
    if (!sync_active) { pass false; }
    int64:tmo = is (timeout_ms < 16i64) : 16i64 : (is (timeout_ms > 500i64) : 500i64 : timeout_ms);
    // A negative start or a clock that ran backwards counts as expired; past this line `0 <= start <= now`, so the subtraction cannot overflow.
    if ((sync_start_ms < 0i64) || (now_ms < sync_start_ms)) { pass true; }
    pass ((now_ms - sync_start_ms) >= tmo);
};

pub func:nikos_proof_harness = int32() never fails {
    // 1. Kitty Graphics accepts 512x512 RGBA (1,048,576 B) inside 2 MiB SHM; rejects 8192x8192x4 (256 MiB > 64 MiB cap) and SHM OOB
    if (!(raw validate_kitty_gfx_payload(512i64, 512i64, 4i64, 4096i64, 2097152i64, 67108864i64))) { pass 1i32; }
    if (raw validate_kitty_gfx_payload(8192i64, 8192i64, 4i64, 0i64, 536870912i64, 67108864i64)) { pass 2i32; }
    if (raw validate_kitty_gfx_payload(512i64, 512i64, 4i64, 1500000i64, 2097152i64, 67108864i64)) { pass 3i32; }

    // 2. Paste sanitizer rejects ESC (`27u8`) and Ctrl+C (`3u8`), allows `'A'` (`65u8`) and `\t` (`9u8`)
    if (raw is_safe_bracketed_paste_byte(27u8, true)) { pass 4i32; }
    if (raw is_safe_bracketed_paste_byte(3u8, true)) { pass 5i32; }
    if (!(raw is_safe_bracketed_paste_byte(65u8, false))) { pass 6i32; }
    // Decoded `U+009B` (8-bit CSI) is dropped; `U+00E9` survives
    if (raw is_safe_paste_scalar(155u32, true)) { pass 9i32; }
    if (!(raw is_safe_paste_scalar(233u32, true))) { pass 10i32; }

    // 3. `CSI 2000000000 b` clamps to `grid_max_cells` (`240 * 80 = 19200`), and `DECSET 2026` expires at `100 ms`
    if ((raw clamp_csi_rep_count(2000000000i64, 19200i64)) != 19200i64) { pass 7i32; }
    if (!(raw decset2026_sync_expired(true, 1000i64, 1120i64, 100i64))) { pass 8i32; }
    if (raw decset2026_sync_expired(true, 1000i64, 1050i64, 100i64)) { pass 11i32; }
    // Hostile clock values expire instead of overflowing `now - start`
    if (!(raw decset2026_sync_expired(true, 0i64 - 9223372036854775807i64, 9223372036854775807i64, 100i64))) { pass 12i32; }

    pass 0i32;
};

func:main = int32(cstring[]:argv) {
    if (argv.len < 0i64) { exit 2i32; }
    exit (raw nikos_proof_harness());
};

// Exit codes: nitpick-libs/PLAYBOOK.md section 3 (DriverLeak = 103 is this stack's own; the PLAYBOOK assigns none).
func:failsafe = int32(Error:e) {
    pick (e) {
        (OutOfBounds)       { exit 94i32; },
        (IntOverflow)       { exit 93i32; },
        (DivByZero)         { exit 97i32; },
        (DivOverflow)       { exit 98i32; },
        (ShiftRange)        { exit 115i32; },
        (LimitViolated)     { exit 109i32; },
        (DecreasesViolated) { exit 108i32; },
        (HeapOom)           { exit 92i32; },
        (HeapBadRequest)    { exit 91i32; },
        (StackExhausted)    { exit 106i32; },
        (MachineFault)      { exit 107i32; },
        (Unreachable)       { exit 95i32; },
        (WildLeak)          { exit 96i32; },
        (DriverLeak)        { exit 103i32; },
        (*)                 { exit 99i32; }
    }
    exit 9i32;
};
```

## 7. 22 Measurable Acceptance Gates (`AT-TRM-01..22`)

1. **`AT-TRM-01` (Strict Picky & `16`-Byte Cell Gate)**: `100%` of `src/` and `tests/` compile under `npkc --extra-picky=no-wildx` with `0` C dependencies, `0` `DEF-235` banned identifiers, and static layout proof `sizeof(TermCell) == 16`.
2. **`AT-TRM-02` (Zero-Libc `TIOCGPTPEER` & `pidfd_open` Lifecycle)**: Spawns `/bin/sh` via `/dev/ptmx` + `TIOCSPTLCK` (`0x40045431`) + `TIOCGPTPEER` (`0x00005441`), propagates `TIOCSWINSZ` (`0x00005414`), and reaps exit codes cleanly via `pidfd_open` (`434`) inside `epoll` + `waitid(P_PIDFD)` with zero leaked descriptors across `1,000` spawn/exit cycles.
3. **`AT-TRM-03` (`>= 500 MiB/s` Parser Throughput & PTY Bursts Without UI Starvation)**: Feeding `256 MiB` of colored compiler log output from memory through `VtParser14` completes at **`>= 500 MiB/s`**. Streaming the same log through a live PTY reaches `>= 80%` of the rate of a read-and-discard loop on the same host (the kernel line discipline sets that ceiling, roughly `80–250 MiB/s`) while maintaining `>= 60 Hz` UI responsiveness (`<= 4 ms` per-frame parser time slice).
4. **`AT-TRM-04` (Total-Function 14-State Parser & C1 Smuggling Defense)**: Feeding `10,000,000` arbitrary/adversarial bytes into `VtParser14` causes `0` panics, caps OSC/DCS buffers at `64 KiB`, and treats 8-bit C1 bytes (`0x80..0x9F`) strictly as UTF-8 data/invalid sequences rather than control introducers.
5. **`AT-TRM-05` (`CVE-2026-26982` Paste & Drag-Drop Breakout Immunity)**: Pasting or dropping `evil\x1b[201~;id\n` or `foo\x03rm -rf` strips `0x1B` and `0x03` unconditionally, keeping the entire sanitized payload confined inside `\x1b[200~...\x1b[201~`.
6. **`AT-TRM-06` (`CVE-2022-45063` / `45872` Zero-Reflection Firewall)**: Setting window title / palette / font via `OSC 0/2/4/50` and issuing `OSC 50 ; ?`, `CSI 21 t`, `DCS $ q`, or `OSC 52 ; c ; ?` reflects **`0` attacker-controlled bytes** back to the PTY master FD.
7. **`AT-TRM-07` (`CSI n b` & `DECSET 2026` DoS Bounds)**: `CSI 2147483647 b` completes in `< 100 us` (clamped to `rows * cols`), and an unclosed `CSI ? 2026 h` automatically resumes screen presentation after `100 ms`.
8. **`AT-TRM-08` (`vttest` Cursor, Margin, Wrap & Alt-Screen Conformance)**: Passes `vttest` Menus 1 (Cursor Movements), 2 (Screen Features / `DECSTBM` / `DECOM`), and `DECSET 1049` alternate-screen save/restore without cursor drift.
9. **`AT-TRM-09` (Unicode 18 UAX #29 ZWJ & CJK Wide-Cell Accuracy)**: Multi-scalar ZWJ family emoji, Indic conjuncts, VS16 emoji promotion, and CJK double-width glyphs occupy exact cell widths and survive partial overwrites cleanly.
10. **`AT-TRM-10` (Lossless Logical-Line Resize Reflow)**: Resizing an `80`-column terminal with soft-wrapped `200`-char lines down to `32` columns and back to `80` columns restores the exact original visual rows, cursor logical position, and selection highlight.
11. **`AT-TRM-11` (`npkcompress` LZ4 `100,000`-Line Scrollback Efficiency)**: `100,000` lines of `npkc`/NIKOS build logs consume **`< 16 MiB` RAM** (`>= 4x` compression over raw `16`-byte cells) with `< 1 ms` viewport seek and `< 100 ms` full-scrollback substring search (the search has to decode `~122 MiB` of `80`-column cells).
12. **`AT-TRM-12` (Kitty Keyboard Stack & SGR `1006` Mouse Isolation)**: Pushing Kitty keyboard flags inside `DECSET 1049` and sending `SIGKILL` to the TUI child leaves the primary screen's keyboard stack untouched: once `CSI ? 1049 l` arrives, the shell sees its clean keyboard state without any `CSI < u`.
13. **`AT-TRM-13` (`GHSA-mhff-mv4q-fp63` Kitty Graphics Pre-Alloc Proof)**: A `100`-byte PNG claiming `65535 x 65535` IHDR dimensions or a `512 x 512` RGBA `/dev/shm` transfer with offset `O=2000000` into a `2 MiB` object is rejected *before* allocating pixel memory, and `t=f`/`t=t` local file reads are denied by default.
14. **`AT-TRM-14` (`OSC 133` Prompt Navigation & Zero-DNS `OSC 7`)**: `OSC 133 ; A/B/C/D` marks command boundaries and exit codes accurately, and `OSC 7 ; file://remote.host/tmp` triggers **`0` network/DNS syscalls**.
15. **`AT-TRM-15` (`CVE-2025-43929` Safe `OSC 8` & 1-Click `npkc` Jump-to-Source)**: Clicking `src/foo.npk:42:10: error:` emits a typed `IdeOpenDiagnostic{ path, line: 42, col: 10 }` event without spawning any subprocess; external `https://` `OSC 8` links display full destination tooltips before `npkbus` `OpenURI` portal handoff.
16. **`AT-TRM-16` (Zero-Tofu Procedural Box-Drawing, Braille & Powerline)**: All `U+2500..259F`, `U+2800..28FF`, and `U+E0B0..E0D4` glyphs render with `0`-pixel inter-cell seams at `1.0x`, `1.25x`, `1.5x`, and `2.0x` HiDPI fractional scales without requiring patched Nerd Fonts.
17. **`AT-TRM-17` (Row-Dirty `npkrender-gui` Efficiency)**: Blinking the cursor or typing on 1 prompt line in a `160 x 50` terminal reshapes and repaints only the **`1` dirty row** (`< 0.25 ms` CPU frame time).
18. **`AT-TRM-18` (X11/Wayland Clipboard, Primary Selection & IME Preedit)**: Supports primary middle-click selection, `Ctrl+Shift+C/V` clipboard, and inline CJK/compose IME preedit anchored at the active terminal cursor cell.
19. **`AT-TRM-19` (`npkbus` AT-SPI2 `Role.Terminal` Accessibility)**: Screen readers (`Orca`) inspect visible terminal text, cursor line, and new command output deltas over `npkbus` AT-SPI2.
20. **`AT-TRM-20` (Mid-Session `npkvulkan -> npkrender-fb` GPU Crash Survival)**: Killing `npkvk_drv` during an active shell/TUI session hot-swaps `TerminalAnvil` to `npkrender-fb` with **`0` dropped PTY bytes and `0` child shell termination**.
21. **`AT-TRM-21` (NIKOS Formal Verification Gate)**: `ikos-analyzer` reports **`0` errors and `0` warnings (`SAFE`)** across `npkterm_seed.npk` (`51` checks) and all pure parser, firewall, grid, and protocol modules.
22. **`AT-TRM-22` (Headless Linux CI Gate)**: `scripts/run_headless_term_ci.sh` passes end-to-end in a container in `< 40` seconds.

Model: Neon
Date: 2026-12-27
Project: `npkterm` (Linux-Native Zero-Libc PTY Engine, Hardened 14-State VT500/Kitty Parser, LZ4-Backed `16`-Byte Cell Grid & GPU/Framebuffer Terminal Emulator in Nitpick)
Target Repository: `https://github.com/shaglama/npkterm` (initial commit `35ef4e31a1e71df5e192f5c39d3d21c60255e157`, `Apache-2.0`)
Platform Scope: **100% Linux-Focused** (Zero Windows ConPTY or macOS BSD-PTY shims; `/dev/ptmx` + Linux 4.13+ `TIOCGPTPEER` race-free slave fd + the pidfd that `clone_exec` returns + `epoll` coalescing)
Companion Repositories: `npkcompress` (`e934f11`), `npkimg` (`91ed846`), `npktext-bidi` (`389a115`), `npktext-shape` (`c7bd6c3`), `npkrender-gui` (`c3dab1e`), `npkbus` (`b0e6b5c`), `npkgui` (`80aed38`)
Mandate: `safety > correctness > performance > all else` (`100% --extra-picky=no-wildx`, zero C dependencies, total-function ANSI/VT500/Kitty state machine, `CVE-2026-26982` & `GHSA-mhff-mv4q-fp63` (unverified id) escape-sequence firewall, `OSC 133` `nitpick-ide` click-to-source, Z3/`npkprove` + NIKOS `SAFE`)

# `npkterm` Master Architecture & Parallel Implementation Blueprint

## 1. Executive Mandate & Linux-Native Terminal Architecture

**`shaglama/npkterm`** (`NPKTerm -- Terminal Library in Nitpick`, initial commit `35ef4e31a1e71df5e192f5c39d3d21c60255e157`) is Nitpick's **Linux-native, zero-C, escape-sequence-hardened virtual terminal engine and embeddable `npkgui` widget**. It serves simultaneously as:
1. **The Embeddable IDE Build, REPL & Proof Console** inside **`nitpick-ide`** (with native **`OSC 133` (`A/B/C/D`) FinalTerm semantic prompt tracking** and 1-click jump-to-source on `npkc`, `NIKOS`, and `npkprove` file/line/column diagnostics), and
2. **A Standalone 120-FPS Desktop Linux Terminal Emulator** (`npkterm-app`) combining `Ghostty 1.4`-class protocol fidelity ([ghostty.org](https://ghostty.org/docs/install/release-notes/1-4-0)) and `foot`-class row-damage efficiency ([foot.ini(5)](https://man.archlinux.org/man/foot.ini.5.en)) with **`100% --extra-picky=no-wildx` formal memory safety** and seamless `npkvulkan -> npkrender-fb` GPU-crash survival!

Historically, terminal emulators treat untrusted PTY byte streams (`curl`, `git log`, SSH logs, build outputs) as implicit command channels into the host desktop—leading directly to critical 2025–2026 RCE and DoS vulnerabilities (**`CVE-2026-26982`** paste/drop control-byte injection in Ghostty, **`GHSA-mhff-mv4q-fp63`** (unverified id; the class is Kitty-graphics allocation before validation and unchecked shared-memory bounds), **`CVE-2025-43929`** unprompted executable launch in Kitty, and **`CVE-2022-45063` / `45872`** `OSC 50` / `DECRQSS` echoback RCEs). `npkterm` treats the PTY byte stream as an **adversarial network boundary**:
- **Zero C Dependencies**: Direct Linux `sys()` calls for `/dev/ptmx`, atomic **`TIOCGPTPEER` (`0x00005441`)** slave FD creation, `TIOCSWINSZ` (`0x00005414`), and child lifecycle tracking through the pidfd that `clone_exec` returns, inside `npkgui`'s `epoll` loop. The child gets its session and controlling terminal from a small exec trampoline written in Nitpick (section 2.3), because `clone_exec` cannot call `setsid` or `TIOCSCTTY`.
- **Total-Function 14-State VT500 / Kitty Parser (`0` Echoback Leaks, `0` Unbounded Buffers)**: Every byte `0x00..0xFF` transitions deterministically in `O(1)` time with zero panics, no reflection of text the application chose back to the PTY (replies are fixed templates filled with numbers; section 3.8), strict 8-bit C1 (`0x80..0x9F`) rejection in UTF-8 mode, pre-allocation Kitty Graphics header/SHM bounds checks, and a **`100 ms` `DECSET 2026` synchronized-output watchdog**.
- **Cache-Tight `16`-Byte `TermCell` + `npkcompress` LZ4 Cold Scrollback**: `80 x 24` screen takes just `30 KiB`; cold scrollback is stored as logical lines (UTF-8 text plus attribute runs, section 3.1) in `64`-line pages compressed with `npkcompress` LZ4, so `100,000` lines of compiler log fit in `< 16 MiB` and a resize does not have to rewrite them.

## 2. Verified Linux Kernel PTY `ioctl` ABI & Eight Terminal CVEs Defeated

### 2.1 LP64-Verified Linux Kernel PTY `ioctl` Constants (`/usr/include/termios.h`, `<asm-generic/ioctls.h>`)

Verified directly via C `sizeof` / constant extraction on x86_64 Linux LP64:

| Linux PTY `ioctl` / Syscall | Argument Layout | Exact Request Hex | Nitpick `int64` Decimal | Exact Role in `npkterm` Linux PTY Engine |
| :--- | :---: | :---: | :---: | :--- |
| `TIOCSPTLCK` | `int32` (`0` = unlock) | `0x40045431` | `1074025521` | Unlock slave PTY after opening `/dev/ptmx` (`O_RDWR \| O_NOCTTY \| O_NONBLOCK \| O_CLOEXEC`). |
| `TIOCGPTPEER` *(Linux 4.13+)* | `int32` flags passed by value (`O_RDWR \| O_NOCTTY \| O_CLOEXEC`) | `0x00005441` | `21569` | **Primary race-free slave FD open** directly from master FD (no `/dev/pts/N` path race or chroot/namespace breakage!). The result is re-homed `>= 4` (`fd_above_std`) before it goes into the `clone_exec` block. |
| `TIOCGPTN` | `uint32` (`pts_num`) | `0x80045430` | `2147767344` | Query `/dev/pts/<N>` number for diagnostic display & fallback slave open. |
| `TIOCSCTTY` | `int32` (`0`) | `0x0000540E` | `21518` | Assign slave FD as controlling terminal in the child immediately after `setsid()`. Issued by the exec trampoline (section 2.3), not by the parent and not by `clone_exec`. |
| `TIOCGWINSZ` | `8`-byte `struct winsize` | `0x00005413` | `21523` | Query current `{ u16 ws_row, ws_col, ws_xpixel, ws_ypixel }`. |
| `TIOCSWINSZ` | `8`-byte `struct winsize` | `0x00005414` | `21524` | Atomic character + pixel resize (`SIGWINCH` + `DECSET 2048` in-band resize notification). |
| `TCGETS` / `TCSETS` | Kernel `struct termios`, `36` bytes (four `uint32` flag words, `c_line`, `c_cc[19]`); glibc's `60`-byte struct is a different layout | `0x00005401` / `0x00005402` | `21505` / `21506` | Set `IUTF8` (`c_iflag` bit `0x4000`) on the slave before the spawn so canonical-mode erase removes whole UTF-8 characters. |
| `SYS_pidfd_open` *(x86_64: `434`, aarch64: `434`)* | `(pid_t pid, uint32 flags)` | Syscall `434` | `434` | Not called. `clone_exec` clones with `CLONE_PIDFD` and returns the pidfd in word `[9]` of its block; that descriptor is the one registered in `epoll`, so there is no window between the clone and a later `pidfd_open` and no `SIGCHLD` handler. |

### 2.2 Eight Modern Terminal Escape-Sequence & Graphics CVEs Neutralized by `npkterm`

| CVE / Advisory | Affected Terminal | Root Cause | How `npkterm` Eliminates It by Construction |
| :--- | :--- | :--- | :--- |
| **`CVE-2026-26982`** *(Mar 2026)* | Ghostty `< 1.3.0` | Pasted and dropped text kept control characters such as `0x03` (`Ctrl+C`), which some shells act on ([NVD](https://nvd.nist.gov/vuln/detail/CVE-2026-26982)). The same class includes an `ESC` that forms `\x1b[201~` and ends bracketed paste early; `npkterm` tests that case itself (`AT-TRM-05`). | `is_safe_bracketed_paste_byte` strips all C0 `< 0x20` (except `\t` and optional `\n`) and `0x7F` (`DEL`); bytes `>= 0x80` pass that byte filter, and `is_safe_paste_scalar` then drops C1 controls (`U+0080..U+009F`) and undecodable bytes after UTF-8 decoding. Both run on *both* paste and file/text drop, and `npkterm` shows a multiline-command confirmation bar! |
| **`GHSA-mhff-mv4q-fp63`** *(unverified id; a search on 2026-12-27 did not find it)* | Reported against Ghostty | The class, whatever the id: a Kitty Graphics implementation that checks PNG dimensions only *after* decoding (allocations approaching 4 GiB), does not check shared-memory size/offset (`S=`/`O=`) against the mapped object, or lets `t=f`/`t=t`/`t=s` read or delete local files the application named. Two published kitty advisories of the same family are `CVE-2026-33633` (heap overflow on an `f=100` payload larger than the buffer) and `CVE-2026-33642` (offset checks done in wrapping `uint32` arithmetic). The requirement rests on the reproducers in `AT-TRM-13`, not on the id. | `validate_kitty_gfx_payload` runs on the result of `npkimg`'s non-allocating header probe (`src/codecs/probe.npk`) *before* allocating (`w, h <= 8192`, `req_bytes <= 64 MiB`), checks `shm_off <= shm_total_bytes - req_bytes`, disables `t=f`/`t=t` filesystem reads by default, and enforces `npkcompress` output caps! |
| **`CVE-2025-43929`** *(2025)* | Kitty `< 0.41.0` | Clicking filenames/URLs executed local binaries without user confirmation ([SentinelOne](https://www.sentinelone.com/vulnerability-database/cve-2025-43929/)). | `npkterm` **never** `execve`s clicked targets; `OSC 8` links display the full destination and are handed to the host as a `TermEvent.OpenUri`, which the host passes to the XDG `OpenURI` portal or opens as an editor buffer. |
| **`CVE-2022-45063`** & **`CVE-2022-45872`/`47583`** | `xterm < 375` (`45063`); `iTerm2 < 3.4.18` (`45872`); `mintty < 3.6.3` (`47583`) | The `OSC 50 ; ?` font query (`45063`) and the reply to an invalid `DCS $ q` (`DECRQSS`) request (`45872`, `47583`) reflected attacker-controlled bytes back to the PTY stdin -> command execution ([dgl.cx](https://dgl.cx/2023/09/ansi-terminal-security)). | **No reflection of application-chosen text**: title and font readback queries are dropped; colour queries (`OSC 4/10/11/12 ; ?`) are answered, because editors and pagers use them to detect a dark background, with a fixed template that carries only hexadecimal digits; `DECRQSS` answers only the settings listed in section 3.8 from fixed integer templates and answers anything else with the fixed invalid reply; `OSC 52` clipboard *read* (`?`) is disabled by default. |
| **`CVE-2022-24130`** | `xterm` Sixel graphics | Out-of-bounds write via crafted Sixel `!` repeat counts & raster dimensions. | Sixel is deferred: no work package builds it, and a `DCS q` string is consumed and discarded by the bounded `DCS` state. If it is added later it must draw into the same `64 MiB` / `8192 x 8192` pre-clamped RGBA canvas as Kitty Graphics with checked `int64` `x, y` cursors. |
| **`CSI n b` (`REP`) & `DECSET 2026` Freeze DoS** | Multiple modern VTs | `CSI 2147483647 b` repeats last glyph 2 billion times; an unclosed `CSI ? 2026 h` freezes rendering forever when a TUI crashes. | `clamp_csi_rep_count` clamps `REP` to `rows * cols` (`<= 65,536`), and `decset2026_sync_expired` flushes frame updates automatically after **`100 ms`** (the protocol fixes no timeout; other terminals use values between `150 ms` and `1 s`). The clock is passed in by the host on every tick, never read by `npkterm`, so `npktest-ui`'s virtual clock (`PORT-F4I-02`) drives the watchdog. |
| **`OSC 7` Hostname SSRF / Stall** | VTs calling `gethostbyname` on `OSC 7` | `OSC 7 ; file://evil.attacker.tld/path` triggers synchronous DNS lookup / exfiltration beacon on remote SSH output. | `osc7_parse_local_cwd` compares the `OSC 7` authority strictly against cached local `uname().nodename` bytes (**zero DNS sockets**!). |
| **8-Bit C1 (`0x80..0x9F`) Smuggling** | Legacy ISO-2022 VTs | `0x9B` (`CSI`) / `0x9D` (`OSC`) bypasses UTF-8 log sanitizers that filter only `0x1B` (`ESC`). | 8-bit C1 control recognition is **permanently disabled in UTF-8 mode**; only 7-bit `ESC [` / `ESC ]` / `ESC P` enter control states. A C1 control that arrives UTF-8 encoded (`0xC2 0x80..0x9F`, that is `U+0080..U+009F`) decodes correctly and is then dropped: neither printed nor executed. |

### 2.3 How the Child Gets Its Session and Controlling Terminal

`clone_exec` (`nitpick/meta/specs/BUILTIN_REFERENCE.md`, `runtime/npkrt.ll`) is the only way a Nitpick program starts a child. Its child side is a fixed sequence written in IR: `prctl(PR_SET_PDEATHSIG, SIGKILL)`, a check of the recorded parent pid, `prctl(PR_SET_NO_NEW_PRIVS, 1)`, `dup3` of the descriptors named in the block onto `0`, `1`, `2` (and `3`), `execve`, and `exit_group(127)` if anything fails. The ten-word block has no field for `setsid`, `TIOCSCTTY`, a working directory, a signal mask or signal dispositions, and the runtime forbids Nitpick code between the clone and the exec (the child is a one-thread copy that may hold the allocator lock), which also rules out a raw `sys()` clone. A shell that is given the slave as its stdio but no session and no controlling terminal has no job control, no `SIGINT` from Ctrl+C, no `SIGWINCH` and no `/dev/tty`.

The mechanism is an exec trampoline. `src/bin/npkterm_ptyexec.npk` builds a second static executable, `npkterm-ptyexec`, in Nitpick. The parent opens the slave with `TIOCGPTPEER`, names that one descriptor in words `[3]`, `[4]` and `[5]` of the block, and execs the trampoline with the real program as arguments. The trampoline is an ordinary single-threaded process and does the following with `sys()`, in this order:
1. `setsid()` (`112`).
2. `ioctl(0, TIOCSCTTY, 0)`.
3. `rt_sigprocmask(SIG_SETMASK, empty)` and `rt_sigaction(sig, SIG_DFL)` for `SIGHUP`, `SIGINT`, `SIGQUIT`, `SIGPIPE`, `SIGALRM`, `SIGTERM`, `SIGCHLD`, `SIGCONT`, `SIGTSTP`, `SIGTTIN`, `SIGTTOU` and `SIGWINCH`. The mask and ignored dispositions survive `execve`; a host started under `nohup` would otherwise hand the shell an ignored `SIGHUP`.
4. `chdir(cwd)` when a working directory was given. On failure it keeps the inherited directory and says so on fd `2`.
5. `close_range(3, ~0, 0)` (`436`, ignored on `ENOSYS`) behind the close-on-exec flags every descriptor already has.
6. `execve(program, argv, envp)`. On failure it writes one line to fd `2`, which is the terminal, and exits `127`.

Argument protocol, frozen in `PORT-TRM-03`: `argv[1]` is the protocol version `1`; `argv[2]` the working directory or the empty string; `argv[3]` the absolute program path (no `PATH` search); `argv[4]` the child's own `argv[0]`, so a login shell can be given `-bash`; `argv[5..]` the remaining child arguments. The environment is the one in the `clone_exec` block. Any other shape exits `126`.

`PtySpawnSpec.trampoline_path` is supplied by the host. When it is empty `npkterm` uses the file `npkterm-ptyexec` in the directory of `/proc/self/exe`. It is never looked up on `PATH`. A missing or non-executable trampoline fails the spawn with `ETrmNoTrampoline` before any descriptor is opened. Every binary that embeds a terminal (`nitpick-ide`, `npkterm-app`) has to be packaged with it.

What `clone_exec` brings with it, and the plan accepts:
- `NO_NEW_PRIVS` is set before the trampoline runs and cannot be cleared. Programs that gain privilege on exec (`sudo`, `su`, anything setuid or with file capabilities) fail inside the terminal. For the IDE's build and debug console that is acceptable. For `npkterm-app` as a general desktop terminal it is a serious limit, and only a change to `clone_exec` removes it.
- `PDEATHSIG` is `SIGKILL` and is tied to the thread that called `clone_exec`. Sessions are spawned from the UI loop thread, which lives as long as the process. The setting survives the trampoline's `execve`, so the shell dies with the host; the shell's own children get the kernel's `SIGHUP` when the master closes.
- Each child occupies a slot in the runtime's child registry, and a clean exit with a live slot traps `DriverLeak`. Closing a session therefore always runs, in order: close the master, `pidfd_send_signal(SIGHUP)`, wait on the pidfd for up to `500 ms`, `SIGKILL`, `waitid(P_PIDFD)`, `driver_retire(slot)`. A full registry (`EAGAIN`) is reported as `ETrmTooManySessions`.

The alternative needs the owner's approval and the plan does not assume it: a flags word in the `clone_exec` block (new session with the controlling terminal on fd `0`, a working-directory descriptor, and an opt-out of `NO_NEW_PRIVS`). It would remove the trampoline binary and the privilege limit at the cost of a runtime and specification change.

Session behaviour that `WP-TRM-02..04` implement:
- Before the spawn the parent sets `IUTF8` on the slave (`TCGETS`/`TCSETS`, section 2.1) and the initial size with `TIOCSWINSZ`.
- `read` on the master failing with `EIO` means every slave descriptor is closed. It is end of output, not an error. Child exit (the pidfd becomes readable) and end of output are separate events: after the pidfd fires the reader keeps draining until `EIO` or `EAGAIN` and then reports the exit status or the signal. A background process that keeps the slave open keeps the session readable; the widget shows the exit status and stays until the host closes it.
- A read on a pty master commonly returns about `4 KiB` or less whatever the buffer size (the line discipline's buffer is `4,096` bytes), so the frame budget is counted in time and bytes, not in reads. The budget is the host's decision and an argument of `pty_drain`: `npkgui`'s frame scheduler (`PORT-F3I-01`) gives a fixed slice when other panes are busy and may give the rest of the frame when nothing else is pending. `npkterm` checks the clock value the host supplies between reads and never exceeds the budget by more than one read and its parsing.
- Writes go through two bounded queues: `1 MiB` for keys and pastes (a paste that does not fit is refused with a notice, never cut), and `64 KiB` for replies to queries, which drops new replies when full. Without the second bound, output that repeats `CSI 6 n` at a child that never reads grows memory without limit.
- `TIOCSWINSZ` is sent at most once per frame, and only when rows, columns or the pixel size changed.
- The child's environment is the host's with `TERMCAP`, `COLUMNS`, `LINES` and `WINDOWID` removed and `TERM`, `COLORTERM=truecolor`, `TERM_PROGRAM=npkterm` and `TERM_PROGRAM_VERSION` set. The host may pass a replacement environment (`runInTerminal` in the debugger does).

### 2.4 `TERM` and terminfo

`TERM` is `xterm-256color`. That entry is installed on every Linux system and on the remote hosts reached through `ssh`; an entry of our own would have to be installed on each of them. No terminfo file ships in the first release, and a `npkterm` entry is deferred. The value is a promise to behave as the entry says. What applications rely on from it, all of it in section 3.4: `am` with `xenl` (pending wrap), `bce` (erase with the current background), `smcup`/`rmcup` (`1049`), `csr`, `ich`/`dch`/`il`/`dl`/`ech`/`rep`/`indn`/`rin`, `smir`/`rmir`, `smkx`/`rmkx` (`DECCKM` with `DECKPAM`), `smacs`/`rmacs` and `sgr0` (they send `ESC ( 0` and `ESC ( B`, so the DEC Special Graphics set is required), `civis`/`cnorm`, `u6`/`u7` (cursor position report), and 256-colour `SGR`. Direct colour is announced through `COLORTERM`.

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

- **Zero-Allocation Common Case + Full Unicode 18 ZWJ Fidelity**: 99.9% of terminal cells (ASCII, single-scalar Box Drawing, CJK wide glyphs) fit inline in `ch_or_cluster` (`Bit 31 == 0`, `0` heap pointers!). Multi-scalar UAX #29 extended grapheme clusters (ZWJ family/skin-tone emoji, Indic conjuncts, VS15/VS16 presentation selectors) set `Bit 31 == 1` and index a compact per-row `RowClusterPool`. A cluster is at most `32` scalars; further combining scalars are dropped.
- **`attrs` bit layout (frozen in `PORT-TRM-01`)**: bits `0..7` bold, faint, italic, blink, inverse, invisible, strikethrough, overline; bits `8..10` underline style (`0` none, `1` single, `2` double, `3` curly, `4` dotted, `5` dashed); bit `11` first cell of a width-2 cluster; bit `12` the spacer cell after it; bit `13` the cell has an underline colour; bits `14..15` semantic kind from `OSC 133` (`0` output, `1` prompt, `2` input). The cell has no room for the underline colour itself (`SGR 58`): it is kept per row in `RowExtras`, a list of `(first_col, last_col, colour)` ranges, at most `64` per row, after which the underline takes the foreground colour. `link` indexes a per-session table of interned `OSC 8` targets (`0` is none, at most `65,535` live entries; when the table is full a new link is not recorded and its text prints plain).
- **Screen rows**: each screen is a ring of row handles. A full-screen scroll rotates the ring and a scroll inside `DECSTBM` margins moves handles; neither copies cells. A `TermRow` carries its length (last written column), a `wrapped_continuation` flag, a content version (the renderer's cache key) and its `OSC 133` mark bits.
- **Hot ring (`2,048` rows, uncompressed cells)**: rows that leave the top of the primary screen enter it, so wheel scrolling near the bottom never decompresses.
- **Cold pages**: rows that leave the hot ring are joined into logical lines (a row and its `wrapped_continuation` successors) and appended to the open page transcoded, not as raw cells: per line a header (cell count, flags, mark bits, exit code if any), the text as UTF-8, and run-length runs of `(fg, bg, attrs, link)`. A width-2 cluster is one entry and spacer cells are not stored. A page closes at `64` logical lines or `256 KiB` of transcoded data, whichever comes first, and is compressed as one LZ4 block (`PORT-CMP-10`). Raw `16`-byte cells of ASCII text compress poorly with LZ4, because the three constant bytes after each character are shorter than its minimum match of four; that is why the page is transcoded first. `100,000` lines of `80`-column log are about `6..8 MiB` of UTF-8 before LZ4. An uncompressed index keeps, per page, its first line number and size, and per line its cell count and a has-wide flag (`8` bytes per line).
- **Limits**: scrollback is bounded by lines (default `100,000`) and by bytes of compressed pages (default `64 MiB`); the oldest page is dropped when either is exceeded. A logical line is at most `1 MiB` of cells (a program that never sends a newline); past that it is split as if a newline had arrived. A 4-page LRU holds decoded pages for the viewport. The alternate screen (`DECSET 1049`) has no scrollback.
- **Reflow on resize**: only a change of columns reflows. The primary screen and the hot ring are rewrapped at once: soft-wrapped rows are rejoined and split at the new width, a width-2 cluster that does not fit in the last column moves whole to the next row, and the cursor, the saved cursor (`DECSC`), selection anchors and `OSC 133` marks keep their position inside their logical line. Cold pages hold logical lines and are not touched: their row count at the new width is `max(1, ceil(cells / cols))` from the index for lines without wide clusters and is corrected when a page with wide clusters is decoded, so the scrollbar extent can be a few rows off until then. The alternate screen is cropped or padded, never rewrapped. Scroll margins reset to the full screen and tab stops extend every `8` columns. Resizes are coalesced to one per frame.

### 3.2 Modern TUI Protocol Suite & `nitpick-ide` `OSC 133` Integration

1. **Kitty Keyboard Protocol (`CSI > flags u`, `CSI < number u`, `CSI = flags ; mode u`, `CSI ? u`)**: Full progressive-enhancement bitmask (`DISAMBIGUATE_ESCAPE_CODES = 1`, `REPORT_EVENT_TYPES = 2`, `REPORT_ALTERNATE_KEYS = 4`, `REPORT_ALL_KEYS_AS_ESCAPE_CODES = 8`, `REPORT_ASSOCIATED_TEXT = 16`) with separate `16`-deep bounded push/pop stacks for the primary and alternate (`DECSET 1049`) screens so a crashed `nvim`/`helix` session never strands the user's shell in raw key-reporting mode ([Kitty Keyboard Spec](https://sw.kovidgoyal.net/kitty/keyboard-protocol/)). A push onto a full stack evicts the oldest entry, and a pop that empties the stack resets all flags, as the protocol requires. With no flags set, `encode_key_kitty_or_legacy` produces the xterm encoding that `TERM=xterm-256color` promises: `DECCKM` and `DECKPAM` variants of the cursor and keypad keys, `CSI 1 ; <mod> <letter>` and `CSI <n> ; <mod> ~` for modified function keys, `ESC` before a key pressed with `Alt`, the C0 mapping for `Ctrl`, and `0x7F` for Backspace.
2. **Kitty Graphics Protocol (`APC G <k=v,...> ; <base64> ST`)**: Supports `a=t/T/p/d/q`, `f=24` (RGB), `f=32` (RGBA), and `f=100` (PNG decoded via pure-Nitpick **`npkimg`**!), `z`-index layering under/over text cells, cell-clipped sub-rectangles, and `64 MiB` total per-tab GPU/CPU texture eviction LRU ([Kitty Graphics Spec](https://sw.kovidgoyal.net/kitty/graphics-protocol/)). First-release subset: direct transmission only (`t=d`; `t=f`, `t=t` and `t=s` are answered with an error, section 3.8), chunked payloads (`m=1`), `o=z` payloads inflated through `npkcompress` with the image's byte size as the output cap, quiet levels (`q`), placement in cells with `c`/`r` scaling and `x,y,w,h` source rectangles, and deletion by all, by id and by placement. A placement is anchored to the line it was drawn on, scrolls with it and is dropped when that line leaves the hot ring. Animation, Unicode placeholders and relative placements are deferred.
3. **`OSC 133` FinalTerm Semantic Prompts & `npkc`/`NIKOS` Click-to-Source**:
   - Tracks `OSC 133 ; A` (prompt start), `B` (command input start), `C` (command output start), and `D ; <exit_code>` (command finished — painting a subtle green/red gutter pill per command block and enabling `Ctrl+Shift+Up/Down` jump-between-prompts and 1-click "Copy Last Command Output"!).
   - A zero-regex line scanner recognizes `path/to/file.npk:line:col` diagnostics from `npkc`, `NIKOS`, and `npkprove` (and the same `path:line[:col]` shape from other tools), turning them into clickable links that jump directly to the exact line/column in `nitpick-ide`'s `IdeCodeEditorAnvil`. The scanner is not on the output path: it runs on the rows that are visible, when they are painted or hovered, caches its result under the row's content version, reads at most the first `1,024` cells of a logical line and reports at most `8` spans per line. It does not touch the file system; whether the path exists is the host's question.
   - Marks are stored as row bits and travel into cold pages and through reflow; the exit code of `D` is kept with the line. A host that runs a command without a shell (the IDE's task runner) sets the same marks through `term_mark_command_start` and `term_mark_command_end(exit_code)` in `PORT-TRM-10`, since no shell is there to emit `OSC 133`.
4. **Procedural Pixel-Exact Box-Drawing, Braille & Powerline Renderer**:
   - `U+2500..U+257F` (Box Drawing), `U+2580..U+259F` (Block Elements), `U+2800..U+28FF` (Braille 2x4 dot matrices used by terminal sparklines/charts!), and `U+E0B0..U+E0D4` (Powerline arrows/dividers) are synthesized procedurally at exact integer pixel cell edges—eliminating inter-row hairline gaps and missing-glyph tofu across every font, on both `npkvulkan` and `npkrender-fb`!

### 3.3 Parser Contract (`PORT-TRM-04`)

`VtParser14` is Paul Williams' DEC-compatible state machine with its fourteen states: `ground`, `escape`, `escape_intermediate`, `csi_entry`, `csi_param`, `csi_intermediate`, `csi_ignore`, `dcs_entry`, `dcs_param`, `dcs_intermediate`, `dcs_passthrough`, `dcs_ignore`, `osc_string`, `sos_pm_apc_string`. It differs from the published table in these points, all of them required:
- UTF-8 is decoded in `ground` only. Bytes `>= 0x80` there go through a decoder that follows the Unicode rule of maximal subparts: one `U+FFFD` per ill-formed subsequence, with overlong forms, surrogates and values above `U+10FFFF` ill-formed. A sequence split across two `feed_bytes` calls is carried in the parser state. `ESC`, `CAN` or `SUB` in the middle of a sequence emits `U+FFFD` and is then processed. The table's transitions from anywhere on `0x80..0x9F` are removed.
- Inside `OSC`, `DCS` and `APC` strings bytes `>= 0x80` are payload. `OSC` ends at `ST` (`ESC \`) or `BEL`; `DCS` and `APC` end at `ST` only. `CAN`, `SUB`, or `ESC` followed by anything but `\`, abort the string without dispatch.
- `sos_pm_apc_string` records which introducer opened it. An `APC` string whose first byte is `G` is collected for Kitty Graphics; `SOS`, `PM` and other `APC` strings are consumed and dropped.
- Limits: at most `32` parameters and sub-parameters together in one `CSI` or `DCS` (later ones are ignored and the sequence still dispatches), each value saturating at `65,535`; at most `2` intermediates (a third sends the sequence to the ignore state); `OSC` and `DCS` strings at most `64 KiB`; an `OSC 52` payload at most `1 MiB`; a Kitty Graphics chunk at most `64 KiB` (the protocol's own chunks are `4,096` bytes), with the image limits of section 3.2 on the total. A string over its limit is discarded whole when its terminator arrives. It is never dispatched truncated: a cut hyperlink target or clipboard payload must not be acted on.
- Interface: `feed_bytes(parser, bytes, actions_out) -> (bytes_consumed, action_count)` fills a caller-provided fixed array and returns when the array is full or the input is used up. There is no callback and no allocation. A run of printable ASCII (`0x20..0x7E`) in `ground` becomes one `PrintAsciiRun{offset, len}` action; the end of the run is found eight bytes at a time with `uint64` range tests (or `simd<uint8, 16>` comparisons with a reduction; no shuffle is needed). String payloads are reported as `(offset, len)` into the parser's own buffer and stay valid until the next call. `VtAction` has the variants `PrintAsciiRun`, `PrintScalar`, `ExecuteC0`, `EscDispatch`, `CsiDispatch`, `DcsDispatch`, `OscDispatch` and `ApcKittyGfx`.

### 3.4 Control Functions in the First Release

`WP-TRM-10` owns the functions that act on the grid; `WP-TRM-08`, `15`, `16`, `18` and `19` own the others as their rows say. A sequence that is not listed is parsed and ignored.
- C0: `BEL` (an event to the host, at most one per `100 ms`), `BS`, `HT`, `LF`/`VT`/`FF`, `CR`, `SO`/`SI`. `ENQ` gets no answer.
- `ESC`: `7`/`8` (`DECSC`/`DECRC`), `D` (`IND`), `E` (`NEL`), `H` (`HTS`), `M` (`RI`), `c` (`RIS`), `=`/`>` (`DECKPAM`/`DECKPNM`), `(` `)` `*` `+` with `B` or `0` (designate ASCII or DEC Special Graphics into `G0..G3`), `# 8` (`DECALN`).
- `CSI`, cursor and editing: `CUU CUD CUF CUB CNL CPL CHA CUP HVP VPA HPA`, `CHT CBT TBC`, `ED` (`0..3`; `3` clears the scrollback), `EL`, `ECH`, `ICH`, `DCH`, `IL`, `DL`, `SU`, `SD`, `REP`, `DECSTBM`, `DECSTR` (`CSI ! p`), `DECSCUSR` (`CSI Ps SP q`), and `CSI s` / `CSI u` without parameters (save and restore cursor).
- Modes: `4` (`IRM`), `20` (`LNM`). Private modes: `1` (`DECCKM`), `6` (`DECOM`), `7` (`DECAWM`), `12` (cursor blink), `25` (`DECTCEM`), `47`/`1047`/`1048`/`1049`, `1000`/`1002`/`1003` (mouse press, drag, any motion), `1004` (focus in and out, `CSI I` / `CSI O`), `1006` (SGR mouse encoding), `1016` (SGR pixel positions), `1007` (the wheel sends arrow keys on the alternate screen), `2004` (bracketed paste), `2026` (synchronized output), `2027` (grapheme clustering, reported as permanently set), `2031` (colour-scheme change notification), `2048` (in-band resize). With a mouse mode set and `1006` reset, reports use the legacy `CSI M` form, limited to column and row `223`. Modes `1005` and `1015` are not implemented.
- `SGR`: `0`, `1 2 3 4 5 7 8 9`, `21` (double underline), `22..29`, `30..37`, `40..47`, `90..97`, `100..107`, `38`/`48`/`58` with `5;n` and `2;r;g;b` in the semicolon and the colon forms, `39 49 59`, `53`/`55` (overline), and `4:0..4:5`.
- Pending wrap: with `DECAWM` set, printing in the last column leaves the cursor there and sets a pending-wrap flag, and the next printable character wraps first. Cursor movement and the erase and edit functions clear the flag; `DECSC` saves it. Erase, insert, delete and scroll fill with the current background colour and otherwise default attributes.
- `OSC`: `0`/`1`/`2` (title: controls stripped, at most `1,024` bytes, delivered as an event), `4`/`10`/`11`/`12` set and query, `104`/`110`/`111`/`112` reset, `7`, `8`, `52`, `133`. Title stack `CSI 22 ; 0..2 t` / `CSI 23 ; 0..2 t`, `8` deep.
- Reports: section 3.8.
- Deferred, parsed and ignored until a work package is added: `DECSLRM` left and right margins, `DECSCA`/`DECSED`/`DECSEL` protection, rectangular-area operations, Sixel, `OSC 9`/`777` notifications, Kitty text sizing, `OSC 5522`, implicit BiDi reordering.

### 3.5 Character Width and Grapheme Clusters

- Cluster boundaries are UAX #29 extended grapheme clusters at Unicode `18.0.0`. `npkterm` carries no break tables of its own: it uses `npkgui`'s segmenter (`PORT-GUI-04`) one scalar at a time, `(state, scalar) -> (state, boundary)`. ASCII bypasses it.
- Width comes from `npkterm`'s own table, `src/grid/width_table_u18.npk`, generated from `EastAsianWidth.txt`, `emoji-data.txt` and `DerivedGeneralCategory.txt` of UCD `18.0.0`; the generator and the SHA-256 of its three inputs are committed with it. A scalar has width `0` if its category is `Mn`, `Me` or `Cf` (except `U+00AD`) or it is a Hangul medial or final jamo (`U+1160..U+11FF`); width `2` if its East Asian Width is `W` or `F` or it has `Emoji_Presentation`; otherwise `1`. East Asian Ambiguous is `1`.
- A cluster's width is the width of its first scalar, raised to `2` when the cluster contains `U+FE0F` after an `Emoji` scalar and left alone by `U+FE0E`. A pair of regional indicators is one cluster of width `2`. A zero-width scalar with nothing to attach to (at the start of a row, or after a control) takes no cell and is dropped.
- A width-2 cluster that would start in the last column wraps first when `DECAWM` is set, leaving that cell blank, and is clipped to one cell when it is reset. Overwriting either half of a width-2 cluster blanks the other half.
- Applications measure text with their own tables, and where those disagree with the terminal's the cursor drifts. `DECRQM` for mode `2027` answers `3` (permanently set), which tells an application that asks that a cluster is one unit here.

### 3.6 Selection, Copy and Search

- Selection modes: character (drag), word (double click; a word is a run of cells outside the separator set, by default whitespace and the ASCII punctuation other than `_ - . / ~`), logical line (triple click), rectangular block (`Alt` drag), and command output (the `OSC 133` output zone under the pointer). `Shift` forces selection while the application has a mouse mode set.
- Anchors are `(absolute line id, cell offset)`, so a selection survives scrolling output and reflow. It is cleared when a cell inside it is overwritten or its line leaves the scrollback.
- Copied text joins soft-wrapped rows without a newline, drops the trailing blank cells of each logical line, skips spacer cells and emits each cluster once. A block selection ends every row with a newline.
- Search is substring search over logical lines, so a match can span a soft wrap; it ignores case unless the needle has an upper-case letter. Hot rows are searched as cells. A cold page is LZ4-decoded and its UTF-8 text scanned without rebuilding cells. The search runs for at most `2 ms` per frame and reports progress, so it never holds the UI. Regular-expression search is deferred.

### 3.7 From the Grid to the Renderer

The terminal does not run paragraph layout (`PORT-GUI-05`) over cells. Per frame:
1. A row whose content version changed since its last paint is rebuilt; every other row reuses its cached draw fragment. A fragment is the row's background rectangles (adjacent cells of one background merged), its glyph runs (one `push_glyph_run` per longest span of one font and one foreground colour, because `GlyphRunCmd` carries a single colour), its decorations and its procedural glyphs.
2. A cell that holds one scalar maps to a glyph through a per-font cache from scalar to glyph id filled from `cmap` (`PORT-SHAPE-06`), with a direct table for `U+0020..U+00FF`. No shaping runs for such cells. Only spans that contain multi-scalar clusters, or scalars of scripts that need shaping, go to `npktext-shape` (`PORT-SHAPE-13`), one span at a time, and the result is placed on the grid: the glyphs of a cluster are positioned inside its own cells and never advance by the font's advance. Programming ligatures are off in the first release.
3. Cell width and height are whole physical pixels: the width is the advance of `U+0030` at the configured size times the scale, rounded; the height is ascent plus descent plus line gap, rounded. A fallback-font glyph wider than its cells is scaled down to fit. Fonts and fallback come from `npkgui`'s `FontCollection` (`PORT-GUI-03`); rasterization and the glyph atlas belong to the renderer (`PORT-RGUI-06`, `PORT-GUI-09`) and `npkterm` does not touch them.
4. The widget emits every row's fragment to `SceneBuilder` each frame and `diff_scene_damage` finds no damage in the unchanged ones. The cursor, the selection and search highlights are separate overlay rectangles, so a cursor blink changes no row fragment.
5. While `DECSET 2026` is active the widget keeps presenting the fragments of the last completed frame.

Procedural glyphs (section 3.2, item 4) are emitted as rectangles and paths, with horizontally adjacent rectangles of one colour merged. Implicit BiDi reordering of rows is deferred, and `npktext-bidi` is not called in the first release.

### 3.8 Replies to Queries and the Rules for Untrusted Output

Everything the child writes is untrusted. A reply is written to the child's input, where a shell reads it as if it had been typed, so every reply is a fixed template whose variable parts are decimal or hexadecimal digits that the terminal produces itself. An `OSC` reply ends with the terminator its query used.

| Query | Reply | Variable part |
| :--- | :--- | :--- |
| `CSI c` (`DA1`) | `CSI ? 62 ; 22 c` | none |
| `CSI > c` (`DA2`) | `CSI > 1 ; <version> ; 0 c` | the version number |
| `CSI 5 n` | `CSI 0 n` | none |
| `CSI 6 n`, `CSI ? 6 n` | `CSI <row> ; <col> R`, `CSI ? <row> ; <col> R` | digits |
| `CSI Ps $ p`, `CSI ? Ps $ p` (`DECRQM`) | `CSI Ps ; <0..4> $ y`, `CSI ? Ps ; <0..4> $ y` | the mode number as parsed (saturated at `65,535`) and one digit |
| `CSI > q` (`XTVERSION`) | `DCS > \| npkterm <version> ST` | the version |
| `CSI ? u` | `CSI ? <flags> u` | digits |
| `CSI 14 t`, `CSI 16 t`, `CSI 18 t` | `CSI 4 ; <h> ; <w> t`, `CSI 6 ; <h> ; <w> t`, `CSI 8 ; <rows> ; <cols> t` | digits |
| `CSI ? 996 n` | `CSI ? 997 ; <1 or 2> n` (dark or light) | one digit |
| `OSC 4 ; <n> ; ?`, `OSC 10 ; ?`, `OSC 11 ; ?`, `OSC 12 ; ?` | `OSC 4 ; <n> ; rgb:RRRR/GGGG/BBBB`, `OSC 10 ; rgb:...` and so on | the index as digits, twelve hexadecimal digits |
| `DCS $ q <setting> ST` (`DECRQSS`) | for `m`, `r` and `SP q`: `DCS 1 $ r <value> <setting> ST`, built from terminal state; for anything else `DCS 0 $ r ST` | digits and `;` |
| `DCS + q <hex names> ST` (`XTGETTCAP`) | for `TN`, `Co`, `colors` and `RGB`: `DCS 1 + r <name> = <value> ST` in hexadecimal; for anything else `DCS 0 + r ST` | the name is encoded again from the terminal's own table, never copied from the request |
| Kitty Graphics commands | `APC G i=<id> ; OK ST`, or `; E<NAME>:<fixed text>` | ids as digits |

Never answered: `CSI 21 t` and `CSI 20 t` (title and icon-label reports), `OSC 50 ; ?` (font), `ENQ`, `DECRQCRA` checksums, and `OSC 52` reads unless the host enabled them.

Other rules:
- Clipboard (`OSC 52`): a write is accepted only from the focused terminal and only for targets `c`, `p` and `s`. The decoded text passes the same control-character filter as a paste, and the write is a host event that the embedding application may show or veto. A read is off by default; where the host enables reads, each request still needs the user's confirmation.
- No file transfer: `OSC 1337 ; File=`, Kitty's file-transfer `OSC 5113` and ZMODEM start strings are consumed and ignored. Kitty Graphics accepts direct data only; `t=f`, `t=t` and `t=s` answer `EINVAL`, because each of them has the terminal open, and for two of them delete, an object the application names.
- Hyperlinks (`OSC 8`): a target is at most `2,083` bytes and an `id` at most `250`; longer ones are dropped. Activation is a `TermEvent.OpenUri` to the host with the full target, which the widget shows before the host acts. Schemes other than `http`, `https`, `mailto` and `file` (the last only with an empty or local host) raise no event. The widget never starts a process.
- Window operations other than the three size reports and the title stack are ignored.
- Paste and drop: section 2.2 and the seed. In the filtered text `LF` becomes `CR`. Without bracketed paste, a paste of more than one line asks for confirmation first.
- Host names in `OSC 7` and `OSC 8` are compared as bytes with the local node name and never resolved.

## 4. Repository Layout & Frozen 11-Port Contract (`PORT-TRM-01..11`)

Aligning directly with `LICENSE`, `README.md`, `research/`, `roadmap/`, and `src/` in `shaglama/npkterm` (`35ef4e3`):

```
npkterm/
├── LICENSE                                  # Existing Apache-2.0
├── README.md                                # Linux TIOCGPTPEER PTY, 14-state VT/Kitty firewall, LZ4 scrollback & OSC 133 guide
├── nitpick.toml                             # Pure Nitpick (--extra-picky=no-wildx); links npkcompress, npkimg, npktext-shape, npkrender-gui, npkgui; npkbus only in the npkterm-app binary
├── research/
│   └── NPKTERM-MASTER-BLUEPRINT.md          # This master blueprint
├── roadmap/
│   └── MILESTONES.md                        # Track A..F parallel execution checklist & 2026 terminal CVE matrix
├── scripts/
│   ├── build.sh                             # npkc --extra-picky=no-wildx builder (libnpkterm + standalone npkterm-app)
│   ├── verify_seed.sh                       # Phase-0 seed -O0/-O2 parity + NIKOS SAFE gate
│   ├── verify_nikos_all.sh                  # NIKOS & npkprove gate across all 11 ports
│   ├── gen_width_table.py                   # WP-TRM-11: generates src/grid/width_table_u18.npk from UCD 18.0.0 (input SHA-256 pinned)
│   ├── check_syscalls.sh                    # WP-TRM-26: lists the syscall numbers src/ uses and fails on any network syscall
│   └── run_headless_term_ci.sh              # recorded vttest replays, paste/graphics regression inputs, parser throughput & pixel-golden CI
├── src/
│   ├── bin/
│   │   ├── npkterm_ptyexec.npk              # WP-TRM-27: exec trampoline (setsid, TIOCSCTTY, signal reset, chdir, execve), section 2.3
│   │   └── npkterm_app.npk                  # WP-TRM-23: Standalone npkterm-app executable
│   ├── contracts/
│   │   ├── term_types.npk                   # PORT-TRM-01: TermCell (16B), CellAttrs, ColorSpec, CursorShape, TermModeFlags, TermLimits, ETrm*
│   │   └── vt_actions.npk                   # PORT-TRM-02: VtAction union (PrintAsciiRun, PrintScalar, ExecuteC0, EscDispatch, CsiDispatch, DcsDispatch, OscDispatch, ApcKittyGfx)
│   ├── pty_linux/
│   │   └── linux_pty_pidfd.npk              # PORT-TRM-03: Zero-libc /dev/ptmx + TIOCGPTPEER + TIOCSWINSZ + clone_exec of the trampoline + its pidfd + 256 KiB coalesced epoll reader
│   ├── parser/
│   │   ├── vt500_state_machine.npk          # PORT-TRM-04: Total-function 14-state VT500/UTF-8 parser (8-bit C1 blocked, <=32 CSI params, <=64KiB OSC)
│   │   ├── query_firewall.npk               # PORT-TRM-05: Zero-reflection query policy & write-only OSC 52
│   │   ├── rep_sync_guard.npk               # PORT-TRM-05: clamp_csi_rep_count & decset2026_sync_expired
│   │   └── security_firewall.npk            # PORT-TRM-05: paste/drop sanitizer (is_safe_bracketed_paste_byte, is_safe_paste_scalar, sanitize_paste_payload)
│   ├── grid/
│   │   ├── cell_grid_reflow.npk             # PORT-TRM-06: Primary + Alt (1049) screens, UAX #29 cluster pool, wcwidth, soft-wrap reflow & row-dirty bitmask
│   │   ├── width_table_u18.npk              # WP-TRM-11: generated Unicode 18.0.0 width table (section 3.5)
│   │   ├── selection.npk                    # WP-TRM-28: selection modes, anchors and copy-text extraction (section 3.6)
│   │   └── lz4_scrollback.npk               # PORT-TRM-07: 2,048-row hot ring + 100,000-line cold store of transcoded, LZ4-compressed logical lines + search
│   ├── protocols/
│   │   ├── kitty_kbd_mouse.npk              # PORT-TRM-08: Kitty Keyboard CSI-u 16-deep stacks, SGR 1006 cell / 1016 pixel mouse, DECSET 2004 & 2048 resize
│   │   ├── kitty_graphics_canvas.npk        # PORT-TRM-09: Pre-alloc GHSA-mhff-mv4q-fp63 validator + npkimg PNG/RGB/RGBA inline placement LRU
│   │   └── osc133_ide_links.npk             # PORT-TRM-10: OSC 133 A/B/C/D prompt blocks, zero-DNS OSC 7, unspoofed OSC 8 & npkc/NIKOS diagnostic linker
│   └── widget/
│       ├── procedural_glyphs.npk            # PORT-TRM-11: draw_procedural_box_braille_powerline
│       ├── row_renderer.npk                 # WP-TRM-21: Row-dirty npkrender-gui renderer & cell shaper
│       └── terminal_anvil.npk               # PORT-TRM-11: npkgui TerminalAnvil widget, TermEvent, AccessNode tree (Role.Terminal) handed to npkgui
└── tests/
    ├── perf_baseline.toml                   # WP-TRM-26: per-runner recorded numbers for the timing gates (section 7)
    ├── fixtures/                            # WP-TRM-25: recorded byte streams and golden grids (vttest menus, TUI sessions)
    ├── test_vt500_and_cve_firewall.npk      # paste/drop control bytes, Kitty graphics pre-allocation, query reflection, C1 smuggling, REP 2B & DECSET 2026 timeout
    ├── test_grid_reflow_and_lz4.npk         # Unicode 18 ZWJ clusters, 120->40->120 col reflow invariants & 100k-line LZ4 scrollback round-trip
    ├── test_linux_pty_tiocgptpeer.npk       # Live Linux /dev/ptmx + TIOCGPTPEER + TIOCSWINSZ + trampoline spawn/exit through the clone_exec pidfd & burst throughput test
    └── test_procedural_glyphs_golden.npk    # Pixel-exact Box Drawing, Braille chart & Powerline seamless join verification on Vulkan & Framebuffer
```

| Port ID | Module Path | Exported Contracts | Consumers |
| :--- | :--- | :--- | :--- |
| **`PORT-TRM-01`** | `src/contracts/term_types.npk` | `TermCell` (`16` B), `CellAttrs` (bit layout of section 3.1), `RowExtras`, `ColorSpec`, `TermModeFlags`, `TermLimits`, `ETrm*` | All `npkterm` modules, `npkgui` |
| **`PORT-TRM-02`** | `src/contracts/vt_actions.npk` | `VtAction` (the eight variants of section 3.3), `CsiParams32`, `PromptZone` (`OSC 133`), `DiagLinkSpan` | `PORT-TRM-04..11` |
| **`PORT-TRM-03`** | `src/pty_linux/linux_pty_pidfd.npk` | `PtySpawnSpec { program, argv, envp, cwd, rows, cols, cell_w_px, cell_h_px, trampoline_path }`, `LinuxPtySession`, `pty_spawn`, `pty_master_fd` and `pty_pidfd` (for the host's `epoll`), `pty_drain(session, budget) -> bytes`, `pty_write`, `pty_write_reply`, `pty_resize`, `pty_close`, `PtyEvent` (`OutputEof`, `ChildExited{status, signal}`), and the trampoline argument protocol of section 2.3 | `PORT-TRM-11`, `nitpick-ide` |
| **`PORT-TRM-04`** | `src/parser/vt500_state_machine.npk` | `VtParser14`, `feed_bytes(parser, bytes, actions_out) -> (bytes_consumed, action_count)` (total function, UTF-8 decoding, 7-bit-only control entry, limits of section 3.3) | `PORT-TRM-05..11` |
| **`PORT-TRM-05`** | `src/parser/security_firewall.npk`, `src/parser/query_firewall.npk`, `src/parser/rep_sync_guard.npk` | `is_safe_bracketed_paste_byte`, `is_safe_paste_scalar`, `sanitize_paste_payload`, `clamp_csi_rep_count`, `decset2026_sync_expired` | `PORT-TRM-08`, `PORT-TRM-11` |
| **`PORT-TRM-06`** | `src/grid/cell_grid_reflow.npk` | `TermScreenGrid`, `RowClusterPool`, `resize_with_reflow`, `take_dirty_rows` | `PORT-TRM-07..11` |
| **`PORT-TRM-07`** | `src/grid/lz4_scrollback.npk` | `Lz4ScrollbackRing` (`2,048` hot rows + `100,000` cold logical lines in LZ4 pages, `scrollback_rows_at_width`, `scrollback_search_step`) | `PORT-TRM-11` |
| **`PORT-TRM-08`** | `src/protocols/kitty_kbd_mouse.npk` | `encode_key_kitty_or_legacy`, `encode_mouse_sgr1006`, `encode_mouse_legacy_x10`, `encode_focus_1004`, `encode_inband_resize_2048` | `PORT-TRM-11` |
| **`PORT-TRM-09`** | `src/protocols/kitty_graphics_canvas.npk` | `validate_kitty_gfx_payload`, `KittyImageAtlas` (`npkimg` PNG/RGBA -> `npkrender-gui` image cache) | `PORT-TRM-11` |
| **`PORT-TRM-10`** | `src/protocols/osc133_ide_links.npk` | `Osc133Tracker`, `term_mark_command_start`, `term_mark_command_end`, `osc7_parse_local_cwd`, `scan_npk_diagnostic_links` | `PORT-TRM-11`, `nitpick-ide` |
| **`PORT-TRM-11`** | `src/widget/terminal_anvil.npk`, `src/widget/procedural_glyphs.npk`, `src/bin/npkterm_app.npk` | `TerminalAnvil` (`npkgui` widget; `terminal_spawn(PtySpawnSpec)`, `terminal_tick(now_us)`, `terminal_paste`, `terminal_copy_selection`), `TermEvent` (`OpenUri`, `OpenDiagnostic{path, line, col, cwd}`, `TitleChanged`, `CwdChanged`, `Bell`, `ClipboardWrite`, `ChildExited`), `draw_procedural_box_braille_powerline`, `npkterm-app` | `npkgui`, `nitpick-ide`, desktop users |

The widget library does not import `npkbus`. Opening a link, showing a notification and bridging the accessibility tree to AT-SPI2 are the host's work: the widget raises `TermEvent`s and hands `npkgui` an `AccessNode` tree (`PORT-TK-09`); clipboard, primary selection and IME come from `npkgui` (`PORT-TK-08`); tabs and splits are `npkgui`'s `Tabs` and `SplitPane`. Only `src/bin/npkterm_app.npk` calls `npkbus` (`portal_open_uri`, `PORT-BUS-10`). The widget never reads a clock: the host passes `now_us` to `terminal_tick`, which drives the `DECSET 2026` watchdog, cursor blink and the bell limit.

## 5. Parallel 28-Work-Package Execution Matrix (`WP-TRM-01..28`, 6 Concurrent Tracks)

- **Track A (`WP-TRM-01..04`, `WP-TRM-27`) — `16`-Byte Cell Contracts, Zero-Libc Linux `TIOCGPTPEER` PTY Engine & Exec Trampoline**
- **Track B (`WP-TRM-05..09`) — Total-Function 14-State VT500 Parser & 2026 Escape-Sequence Security Firewall**
- **Track C (`WP-TRM-10..14`, `WP-TRM-28`) — Primary/Alt Grid, UAX #29 ZWJ Clusters, Logical Reflow, Selection & `npkcompress` LZ4 Scrollback**
- **Track D (`WP-TRM-15..19`) — Kitty Keyboard, Kitty Graphics (`npkimg`), SGR Mouse & `OSC 133` IDE Diagnostic Linker**
- **Track E (`WP-TRM-20..23`) — Procedural Box/Braille/Powerline Renderer, `npkrender-gui` `TerminalAnvil` & Accessibility Tree**
- **Track F (`WP-TRM-24..26`) — NIKOS / `npkprove` Soundness Proofs, Recorded `vttest` Replays, Regression Inputs & Throughput CI**

A WP writes only the files its row names, plus a unit test of its own at `tests/unit/<WP ID>.npk`. Where rows share a file (`part 1`, `part 2`, ...), each part depends on the one before it, so two of them never run at the same time.

| WP ID | Track | Work Package Title | Exclusive Writable File(s) | Primary Deliverables | Prerequisites | Verification Gate |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **`WP-TRM-01`** | A | Skeleton Init & `16`-Byte `TermCell` Contracts (`PORT-TRM-01`, `02`) | `nitpick.toml`, `scripts/build.sh` (part 1), `scripts/verify_seed.sh`, `src/contracts/term_types.npk`, `src/contracts/vt_actions.npk` | `nitpick.toml`, `src/contracts/term_types.npk` (`sizeof(TermCell) == 16`, the `attrs` layout, `RowExtras`), `src/contracts/vt_actions.npk` | Repo `35ef4e3` | `AT-TRM-01` |
| **`WP-TRM-02`** | A | Zero-Libc Linux `/dev/ptmx` + `TIOCGPTPEER` Spawner (`PORT-TRM-03`) | `src/pty_linux/linux_pty_pidfd.npk` (part 1) | `pty_spawn`: `TIOCSPTLCK` (`0x40045431`), atomic `TIOCGPTPEER` (`0x00005441`), `IUTF8`, initial `TIOCSWINSZ`, environment of section 2.3, `clone_exec` of `npkterm-ptyexec` with the slave on stdio (the trampoline does `setsid` and `TIOCSCTTY`), parent closes its slave copy; every failure path closes what it opened | `WP-TRM-01`, `WP-TRM-27` | `AT-TRM-02`, `AT-TRM-23` |
| **`WP-TRM-03`** | A | pidfd Child Monitor, Session Teardown & `TIOCSWINSZ` Pixel/Cell Resizer | `src/pty_linux/linux_pty_pidfd.npk` (part 2) | Exit reaper on the pidfd that `clone_exec` returned (no `pidfd_open`), exit code read with `waitid(P_PIDFD, ..., WEXITED)` (`247` on x86_64; `0` `SIGCHLD` races!), `pty_close` in the order of section 2.3 ending in `driver_retire`, + `8`-byte `winsize` (`0x00005414`) sent at most once per frame | `WP-TRM-02` | `AT-TRM-02` |
| **`WP-TRM-04`** | A | `256 KiB` Coalesced Non-Blocking PTY Reader & Write Ring | `src/pty_linux/linux_pty_pidfd.npk` (part 3), `tests/test_linux_pty_tiocgptpeer.npk` | `pty_drain(session, budget)`: reads and feeds the parser until the time or byte budget the host passed is spent or the master would block, so a flood cannot starve `60/120 Hz` UI redraw (the kernel blocks the writer meanwhile; nothing is dropped); `EIO` as end of output and drain-after-exit; the `1 MiB` input queue and the `64 KiB` reply queue with partial-write and `EAGAIN` handling | `WP-TRM-03` | `AT-TRM-03` |
| **`WP-TRM-05`** | B | Total-Function 14-State VT500 + UTF-8 DFA (`PORT-TRM-04`) | `src/parser/vt500_state_machine.npk` (part 1) | Table-driven Paul Williams parser as changed by section 3.3: UTF-8 decoding with maximal-subpart `U+FFFD` replacement and carry across calls, 8-bit C1 (`0x80..0x9F`) rejection, decoded `U+0080..U+009F` dropped, batch `feed_bytes` with `PrintAsciiRun` | `WP-TRM-01` | `AT-TRM-04` |
| **`WP-TRM-06`** | B | Bounded `CsiParams32` (`:` Subparams) & `64 KiB` OSC/DCS/APC Framing | `src/parser/vt500_state_machine.npk` (part 2) | SGR `4:3` curly underline / `38:2::r:g:b` truecolor subparameter support (empty colour-space id; the widespread `38:2:r:g:b` form is accepted too) + the string limits of section 3.3 (`64 KiB`, `1 MiB` for `OSC 52`), over-long strings discarded whole, `APC G` collection | `WP-TRM-05` | `AT-TRM-04` |
| **`WP-TRM-07`** | B | `CVE-2026-26982` Paste/Drop Sanitizer & Multiline Confirm (`PORT-TRM-05`) | `src/parser/security_firewall.npk` | `is_safe_bracketed_paste_byte` stripping `ESC`/`Ctrl+C`/`DEL`/NUL and `is_safe_paste_scalar` dropping decoded C1 on paste & drop + multiline preview bar | `WP-TRM-05` | `AT-TRM-05` |
| **`WP-TRM-08`** | B | Zero-Reflection Query Firewall & `OSC 52` Write-Only Toast Policy | `src/parser/query_firewall.npk` | The reply table and the rules of section 3.8: fixed templates for `DA1`/`DA2`/`DSR`/`DECRQM`/`XTVERSION`/size reports/colour queries/`DECRQSS`/`XTGETTCAP`, no answer to title and font queries (`CVE-2022-45063` class), `OSC 52` write policy and read blocked | `WP-TRM-06` | `AT-TRM-06` |
| **`WP-TRM-09`** | B | `CSI n b` (`REP`) Clamper & `DECSET 2026` `100 ms` Sync Watchdog | `src/parser/rep_sync_guard.npk` | `clamp_csi_rep_count` (`<= rows * cols`) + `decset2026_sync_expired` auto-flush on stalled TUI frames | `WP-TRM-06` | `AT-TRM-07` |
| **`WP-TRM-10`** | C | Primary + Alternate (`DECSET 1049`) Grids & Cursor/Scroll-Region Engine | `src/grid/cell_grid_reflow.npk` (part 1) | The grid functions of section 3.4: row-handle ring, `DECSTBM` top/bottom margins, origin mode (`DECOM`), pending wrap, erase with current background, insert/replace, `DECSC`/`DECRC` cursor save, tab stops, `G0..G3` with DEC Special Graphics, `SGR` state | `WP-TRM-06` | `AT-TRM-08` |
| **`WP-TRM-11`** | C | Unicode 18 `wcwidth` & `RowClusterPool` UAX #29 Grapheme Side-Table | `src/grid/cell_grid_reflow.npk` (part 2), `src/grid/width_table_u18.npk`, `scripts/gen_width_table.py` | The width rules of section 3.5: East Asian Wide (`2`-cell), combining marks (`0`-cell), ZWJ emoji & VS16 width promotion (`PORT-TRM-06`), cluster boundaries through `npkgui` `PORT-GUI-04` | `WP-TRM-10` | `AT-TRM-09` |
| **`WP-TRM-12`** | C | Logical-Line Soft-Wrap Reflow & Selection Anchor Preservation | `src/grid/cell_grid_reflow.npk` (part 3) | Lossless `cols` shrink/expand reflowing wrapped lines of the primary screen and hot ring, cursor `(row, col)`, saved cursor and `OSC 133` marks, with the rules of section 3.1 (alternate screen cropped, margins reset, one reflow per frame) | `WP-TRM-11` | `AT-TRM-10` |
| **`WP-TRM-13`** | C | `Lz4ScrollbackRing` (`2,048` Hot + `100,000` `npkcompress` Cold Rows, `PORT-TRM-07`) | `src/grid/lz4_scrollback.npk` (part 1) | Logical-line transcoding (UTF-8 text + attribute runs), `64`-line LZ4 pages, the per-line index and `scrollback_rows_at_width`, line and byte limits, 4-page LRU decode cache & kinetic scroll viewport | `WP-TRM-12` | `AT-TRM-11` |
| **`WP-TRM-14`** | C | Incremental Scrollback Substring Search & Match Highlighter | `src/grid/lz4_scrollback.npk` (part 2), `tests/test_grid_reflow_and_lz4.npk` | Forward/backward case-smart UTF-8 substring search across hot rows & LZ4-compressed cold pages, time-sliced at `2 ms` per frame (section 3.6) | `WP-TRM-13` | `AT-TRM-11` |
| **`WP-TRM-15`** | D | Kitty Keyboard Protocol (`CSI > flags u`) & Dual 16-Deep Stacks (`PORT-TRM-08`) | `src/protocols/kitty_kbd_mouse.npk` (part 1) | Full 5-flag Kitty progressive enhancement + independent main/alt stacks auto-popped on alt-screen exit | `WP-TRM-10` | `AT-TRM-12` |
| **`WP-TRM-16`** | D | SGR `1006` Cell/Pixel (`1016`) Mouse, `DECSET 2004` & `2048` In-Band Resize | `src/protocols/kitty_kbd_mouse.npk` (part 2) | Mouse modes `1000`/`1002`/`1003` with SGR (`1006`), SGR-pixel (`1016`) and legacy `CSI M` encodings, wheel and `1007` alternate scroll, focus reports (`1004`), Shift-bypass selection in TUIs, bracketed-paste framing around `sanitize_paste_payload`, and Ghostty-compatible `CSI 48 ; rows ; cols ; height_px ; width_px t` resize | `WP-TRM-07`, `WP-TRM-15` | `AT-TRM-12` |
| **`WP-TRM-17`** | D | `GHSA-mhff-mv4q-fp63` Pre-Alloc Kitty Graphics Validator & `npkimg` Atlas (`PORT-TRM-09`) | `src/protocols/kitty_graphics_canvas.npk` | `validate_kitty_gfx_payload` (`<= 8192x8192`, `<= 64 MiB`, SHM bounds) run on `npkimg`'s header probe before any allocation, the first-release subset of section 3.2 (`t=d` only; `t=f`, `t=t`, `t=s` answer `EINVAL`), fixed-template replies + PNG/RGBA placement LRU | `WP-TRM-06`, `WP-TRM-10` | `AT-TRM-13` |
| **`WP-TRM-18`** | D | `OSC 133` (`A/B/C/D`) Semantic Prompts & Zero-DNS `OSC 7` CWD (`PORT-TRM-10`) | `src/protocols/osc133_ide_links.npk` (part 1) | Mark bits on rows that survive scrollback and reflow, exit-status gutter pills, `Ctrl+Shift+Up/Down` prompt jump, "Copy Command Output", host-set marks (`term_mark_command_start`/`_end`) & `uname`-matched `OSC 7` | `WP-TRM-10` | `AT-TRM-14` |
| **`WP-TRM-19`** | D | Unspoofed `OSC 8` Hyperlinks & `npkc`/`NIKOS`/`npkprove` Diagnostic Scanner | `src/protocols/osc133_ide_links.npk` (part 2) | `OSC 8` link table with the limits and scheme list of section 3.8, full-URI hover preview -> `TermEvent.OpenUri` (the host calls the `OpenURI` portal; the widget starts no process, the `CVE-2025-43929` class) + lazy visible-row scanner and `TermEvent.OpenDiagnostic` for `file.npk:line:col` | `WP-TRM-18` | `AT-TRM-15` |
| **`WP-TRM-20`** | E | Procedural Pixel-Exact Box-Drawing, Block, Braille & Powerline Synthesizer | `src/widget/procedural_glyphs.npk` | `U+2500..259F`, `U+2800..28FF`, `U+E0B0..E0D4` crisp integer-snapped vector geometry (zero font gaps/tofu!) | `WP-TRM-01` | `AT-TRM-16` |
| **`WP-TRM-21`** | E | Row-Dirty `npkrender-gui` Renderer & Cell Glyph Mapper | `src/widget/row_renderer.npk`, `tests/test_procedural_glyphs_golden.npk` | The pipeline of section 3.7: cached per-row fragments keyed by content version, scalar-to-glyph cache with shaping only for cluster and complex-script spans, whole-pixel cell metrics, curly/colored underlines + Vulkan/Framebuffer parity | `WP-TRM-11`, `WP-TRM-20` | `AT-TRM-17` |
| **`WP-TRM-22`** | E | `TerminalAnvil` (`npkgui` Widget, `PORT-TRM-11`), `TermEvent` & Accessibility Tree | `src/widget/terminal_anvil.npk` | Embeddable IDE/desktop widget: session wiring, `TermEvent`s, clipboard and primary selection and IME preedit through `npkgui` `PORT-TK-08`, scrollbar and scroll-to-bottom on input, `Role.Terminal` `AccessNode` tree through `PORT-TK-09` (tabs and splits are `npkgui` widgets, not built here) | `WP-TRM-04`, `WP-TRM-07..09`, `WP-TRM-14`, `WP-TRM-16`, `WP-TRM-17`, `WP-TRM-19`, `WP-TRM-21`, `WP-TRM-28` | `AT-TRM-18`, `AT-TRM-19` |
| **`WP-TRM-23`** | E | Standalone `npkterm-app` Binary & Live `npkvulkan -> npkrender-fb` Failover | `src/bin/npkterm_app.npk` | Zero-C Linux desktop terminal executable surviving mid-session GPU driver fault without losing shell PTY; the only module that calls `npkbus`; documents the `NO_NEW_PRIVS` limit of section 2.3 | `WP-TRM-22` | `AT-TRM-20` |
| **`WP-TRM-24`** | F | NIKOS & `npkprove` Formal Soundness Gate Across All 11 Ports | `scripts/verify_nikos_all.sh` | `SROA -> ikos-pp -> ikos-analyzer` `0` errors / `0` warnings across parser, firewall, grid, scrollback & protocols | `WP-TRM-01..23`, `WP-TRM-27`, `WP-TRM-28` | `AT-TRM-21` |
| **`WP-TRM-25`** | F | `10,000,000`-Byte Adversarial Fuzz, Recorded `vttest` Replays & `-O0 == -O2` Gate | `tests/test_vt500_and_cve_firewall.npk`, `tests/fixtures/` | Random/structured ANSI+Kitty fuzzer with a fixed seed (`0` panics) + recorded byte streams of the `vttest` cursor/wrap/charset menus and of TUI sessions with golden grids + `-O0/-O2` grid parity | `WP-TRM-24` | `AT-TRM-04`, `AT-TRM-08`, `AT-TRM-21` |
| **`WP-TRM-26`** | F | Release Packaging, `nitpick-ide` Integration Guide & `run_headless_term_ci.sh` | `README.md`, `roadmap/MILESTONES.md`, `scripts/run_headless_term_ci.sh`, `scripts/check_syscalls.sh`, `tests/perf_baseline.toml` | Complete `README.md`, `roadmap/MILESTONES.md`, deterministic headless Linux CI runner, the syscall list check and the per-runner timing baselines | `WP-TRM-25` | `AT-TRM-14`, `AT-TRM-22` |
| **`WP-TRM-27`** | A | PTY Exec Trampoline `npkterm-ptyexec` | `src/bin/npkterm_ptyexec.npk`, `scripts/build.sh` (part 2: second executable) | The six steps and the argument protocol of section 2.3, exit `126` on a malformed command line and `127` on a failed `execve` | `WP-TRM-01` | `AT-TRM-23` |
| **`WP-TRM-28`** | C | Selection Model & Copy-Text Extraction | `src/grid/selection.npk` | Character, word, line, block and command-output selection on `(line id, cell offset)` anchors, clearing on overwrite, copy text as section 3.6 defines it | `WP-TRM-12` | `AT-TRM-10`, `AT-TRM-24` |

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

## 7. 24 Measurable Acceptance Gates (`AT-TRM-01..24`)

How the gates are run. Every gate is a headless test: input bytes are fed to the parser and grid, or events to `npkgui`'s `HeadlessTestHost`, and the result is compared with a committed expectation. Timing thresholds are for the reference host, an x86-64 desktop core of 2020 or later at `-O2` on one thread, taken as the median of five runs. On any other runner the job compares with the number recorded for that runner in `tests/perf_baseline.toml` and fails on a regression of more than `15%`; the absolute thresholds are checked on a reference host before a release. A gate that needs a live PTY skips with a message when `/dev/ptmx` cannot be opened (some containers), and a gate that names a screen reader or a GPU driver says below what CI checks instead.

1. **`AT-TRM-01` (Strict Picky & `16`-Byte Cell Gate)**: `100%` of `src/` and `tests/` compile under `npkc --extra-picky=no-wildx` with `0` C dependencies, `0` `DEF-235` banned identifiers, and static layout proof `sizeof(TermCell) == 16`.
2. **`AT-TRM-02` (Zero-Libc `TIOCGPTPEER` & pidfd Lifecycle)**: Spawns `/bin/sh -c 'exit 7'` through `npkterm-ptyexec` via `/dev/ptmx` + `TIOCSPTLCK` (`0x40045431`) + `TIOCGPTPEER` (`0x00005441`), propagates `TIOCSWINSZ` (`0x00005414`), and reads exit status `7` through the pidfd that `clone_exec` returned + `waitid(P_PIDFD)`. After `1,000` spawn/exit cycles the count of entries in `/proc/self/fd` equals the count before the first, and the test process then exits `0` (a registry slot left behind would turn that into `DriverLeak`, exit `103`). A child killed by `SIGKILL` reports the signal, and a missing trampoline reports `ETrmNoTrampoline` with no descriptor opened.
3. **`AT-TRM-03` (`>= 500 MiB/s` Parser Throughput & PTY Bursts Without UI Starvation)**: Feeding `256 MiB` of colored compiler log output from memory through `VtParser14` completes at **`>= 500 MiB/s`**. The corpus is a committed `1 MiB` sample of `npkc` diagnostics with `SGR` colour repeated `256` times; the measurement is `feed_bytes` filling its action array with the actions discarded. The same corpus through parser and grid together (every action applied, scrollback on) completes at `>= 100 MiB/s`. Streaming it through a live PTY, with `pty_drain` given `4 ms` of each `16.7 ms` frame by the test's own frame loop, delivers `>= 10 MiB/s` of wall-clock throughput, no call overruns its budget by more than `0.5 ms`, and the final grid and scrollback equal those of the in-memory run (no byte lost; the kernel holds the writer back when the terminal is behind). Given the whole frame less `2 ms`, the policy of a host with nothing else pending, it delivers `>= 40 MiB/s`. The earlier wording of this gate, `>= 80%` of a read-and-discard loop, cannot be met by any reader that also parses: with a discard loop at rate `R` and a parser and grid at rate `P` the best ratio is `P / (R + P)` even with the whole frame, which is under `30%` for `R = 250 MiB/s` and `P = 100 MiB/s`.
4. **`AT-TRM-04` (Total-Function 14-State Parser & C1 Smuggling Defense)**: Feeding `10,000,000` bytes from a fixed-seed generator (uniform random bytes, then structured sequences with random parameters and terminators) into `VtParser14` and the grid, in chunks of random size from `1` to `4,096`, reaches `failsafe` `0` times, and the same stream fed one byte at a time leaves an identical grid. An `OSC` of `64 KiB + 1` bytes dispatches nothing. `0x9B 0x33 0x31 0x6D` produces `U+FFFD` followed by the text `31m` and no colour change; `0xC2 0x9B` produces no cell and no state change. A UTF-8 sequence split at every possible point across two calls decodes as it does unsplit, and each example of "U+FFFD Substitution of Maximal Subparts" in chapter 3 of the Unicode Standard yields the number of `U+FFFD` the standard shows.
5. **`AT-TRM-05` (`CVE-2026-26982` Paste & Drag-Drop Breakout Immunity)**: Pasting or dropping `evil\x1b[201~;id\n` or `foo\x03rm -rf` strips `0x1B` and `0x03` unconditionally, keeping the entire sanitized payload confined inside `\x1b[200~...\x1b[201~`: the bytes written to the master contain exactly one `\x1b[200~` and one `\x1b[201~`, the first and the last. A paste holding `0xC2 0x9B` loses those two bytes, and one holding an invalid UTF-8 byte loses that byte. A paste larger than the free space of the `1 MiB` input queue writes nothing and raises the notice event.
6. **`AT-TRM-06` (`CVE-2022-45063` / `45872` Zero-Reflection Firewall)**: Setting window title / palette / font via `OSC 0/2/4/50` to a string holding `;id\n` and then issuing `OSC 50 ; ?`, `CSI 21 t`, `DCS $ q <that string> ST`, `DCS + q <its hex> ST` or `OSC 52 ; c ; ?` writes to the PTY master only `DCS 0 $ r ST` and `DCS 0 + r ST`, and no byte of the string. Each query in the table of section 3.8 produces exactly the reply listed there, byte for byte, for a fixed terminal state. `100,000` copies of `CSI 6 n` sent to a session whose child never reads leave at most `64 KiB` queued.
7. **`AT-TRM-07` (`CSI n b` & `DECSET 2026` DoS Bounds)**: `CSI 2147483647 b` on a `240 x 80` grid performs at most `19,200` cell writes (a counter in the test build) and completes in `< 2 ms`, and an unclosed `CSI ? 2026 h` resumes presentation on the first `terminal_tick` whose `now_us` is `100 ms` or more after the mode was set, with the clock supplied by the test.
8. **`AT-TRM-08` (`vttest` Cursor, Margin, Wrap & Alt-Screen Conformance)**: `vttest` is interactive and judged by eye, so it is not run in CI. Its output for Menus 1 (Cursor Movements), 2 (Screen Features / `DECSTBM` / `DECOM`) and 8 (insert/delete) at `80 x 24` is recorded once into `tests/fixtures/`, together with the grid `xterm` shows after each screen (text, attributes and cursor position), and each recorded stream replayed into the parser and grid must reproduce its golden grid exactly. The same is done for recorded sessions of `vim`, `less`, `htop` and `tmux` under `TERM=xterm-256color` (alternate screen entry and exit, scroll regions, DEC Special Graphics, pending wrap, `bce`). A difference from `xterm` that is intended is listed in the fixture's notes with its reason.
9. **`AT-TRM-09` (Unicode 18 UAX #29 ZWJ & CJK Wide-Cell Accuracy)**: A committed table of at least `200` strings with their expected cell widths (ASCII, combining sequences, CJK, Hangul jamo sequences, ZWJ family emoji, flags, `U+2764 U+FE0F`, Indic conjuncts, a lone combining mark at column `0`) is printed and the cursor column after each matches. Every line of `GraphemeBreakTest.txt` (Unicode `18.0.0`) that holds no control character lands in the number of clusters the file gives. Overwriting the first or the second cell of a width-2 cluster leaves the other cell blank, and a width-2 cluster printed in the last column wraps with `DECAWM` set and is clipped with it reset.
10. **`AT-TRM-10` (Lossless Logical-Line Resize Reflow)**: Resizing an `80`-column terminal with soft-wrapped `200`-char lines down to `32` columns and back to `80` columns restores the exact original visual rows, cursor logical position, `OSC 133` marks and selection highlight; the same holds with `3,000` such lines so that some are in cold pages, and with lines holding width-2 clusters at the wrap column. The text copied from a selection over a wrapped line is identical at all three widths. The alternate screen keeps its top-left `32 x 24` cells and is not rewrapped.
11. **`AT-TRM-11` (`npkcompress` LZ4 `100,000`-Line Scrollback Efficiency)**: `100,000` lines of `npkc`/NIKOS build logs (the corpus of `AT-TRM-03`, lines of `40..120` cells) occupy **`< 16 MiB`** in cold pages, index and hot ring together, as summed by the store's own byte accounting, with `< 1 ms` to bring any line into view (one page decode) and `< 100 ms` of CPU time in total for a substring search over all of it (about `8 MiB` of UTF-8 after LZ4 decoding), spread over frames as section 3.6 says. Every line read back equals the line written, cell for cell, including attributes, links and marks. A stream of `10 MiB` without a newline is split into lines of at most `1 MiB` of cells and memory stays under the byte limit.
12. **`AT-TRM-12` (Kitty Keyboard Stack & SGR `1006` Mouse Isolation)**: Pushing Kitty keyboard flags inside `DECSET 1049` and sending `SIGKILL` to the TUI child leaves the primary screen's keyboard stack untouched: once `CSI ? 1049 l` arrives, the shell sees its clean keyboard state without any `CSI < u`. A seventeenth push evicts the oldest entry. A committed table of key events with their expected bytes passes for flags `0` (the xterm encoding, with `DECCKM` and `DECKPAM` set and reset), `1`, `3` and `31`. A press, drag, release and wheel step at cell `(10, 5)` produce the exact `1006`, `1016` and legacy reports for each of modes `1000`, `1002` and `1003`; focus changes produce `CSI I` and `CSI O` only with `1004` set; a size change with `2048` set produces `CSI 48 ; rows ; cols ; height_px ; width_px t`.
13. **`AT-TRM-13` (`GHSA-mhff-mv4q-fp63` (unverified id) Kitty Graphics Pre-Alloc Proof)**: A `100`-byte PNG sent with `t=d` that claims `65535 x 65535` in its IHDR, and an `f=32` image declaring `s=8192,v=8192` (`256 MiB`), are refused with an error reply while the allocator's byte counter has not risen by more than `64 KiB`. `validate_kitty_gfx_payload` rejects a `512 x 512` RGBA shared-memory transfer with offset `2000000` into a `2 MiB` object. `t=f`, `t=t` and `t=s` commands answer `EINVAL` and the test's `openat` and `unlink` counters stay at `0`. A chunked transfer whose chunks sum to more than the declared size, and an `o=z` payload that inflates past it, are refused. A valid `2 x 2` PNG is placed and its four pixels read back from the canvas.
14. **`AT-TRM-14` (`OSC 133` Prompt Navigation & Zero-DNS `OSC 7`)**: A recorded session of three commands with `OSC 133 ; A/B/C/D` yields three zones with the right first and last lines and exit codes `0`, `1` and `130`; the zones are unchanged after `5,000` further lines (the marks are then in cold pages) and after a reflow; marks set through `term_mark_command_start`/`_end` give the same zones. `OSC 7 ; file://remote.host/tmp` changes no working directory and raises no event. `scripts/check_syscalls.sh` lists every syscall number used under `src/` and fails if `socket`, `connect`, `sendto`, `sendmsg` or `bind` appears in the widget library, which is how the absence of network access is checked.
15. **`AT-TRM-15` (`CVE-2025-43929` Safe `OSC 8` & 1-Click `npkc` Jump-to-Source)**: Clicking `src/foo.npk:42:10: error:` emits `TermEvent.OpenDiagnostic{ path: "src/foo.npk", line: 42, col: 10, cwd }` and clicking an `https://` `OSC 8` link emits `TermEvent.OpenUri` with the full target after the hover preview showed the same bytes; in both cases the test's `clone_exec` counter stays at `0`. An `OSC 8` target of `2,084` bytes, and one with the scheme `javascript:`, raise no event. Printing `100,000` lines of diagnostics while the view is scrolled away runs the scanner `0` times.
16. **`AT-TRM-16` (Zero-Tofu Procedural Box-Drawing, Braille & Powerline)**: All `U+2500..259F`, `U+2800..28FF`, and `U+E0B0..E0D4` glyphs render with `0`-pixel inter-cell seams at `1.0x`, `1.25x`, `1.5x`, and `2.0x` HiDPI fractional scales without requiring patched Nerd Fonts. Method: a `4 x 4` block of each line-drawing glyph is rendered headless through `npkrender-fb` at each scale, and every pixel row or column that a line crosses is checked to hold the line colour from the first cell edge to the last; the full sheet is also compared with a committed golden image.
17. **`AT-TRM-17` (Row-Dirty `npkrender-gui` Efficiency)**: Typing one character on the prompt line of a `160 x 50` terminal rebuilds **`1` row fragment** (the renderer's rebuild counter) and the frame's `DirtyRegion` lies within that row's rectangle; a cursor blink rebuilds `0` fragments and damages one cell. A full screen of ASCII in one font calls the shaper `0` times. The widget's paint phase for the one-row case takes `< 0.25 ms`.
18. **`AT-TRM-18` (X11/Wayland Clipboard, Primary Selection & IME Preedit)**: Driven through `HeadlessTestHost` events: a drag selection sets the primary selection, a middle click pastes it, `Ctrl+Shift+C` and `Ctrl+Shift+V` copy to and paste from the clipboard (the paste arrives on the master filtered and bracketed when `2004` is set), and an IME preedit string is drawn at the cursor cell, writes nothing to the master until it is committed, and reports the cursor cell rectangle to the host for the candidate window. The X11 and Wayland transports themselves are `npkgui`'s gates.
19. **`AT-TRM-19` (`Role.Terminal` Accessibility)**: The `AccessNode` tree the widget hands to `npkgui` (`PORT-TK-09`) holds one `Role.Terminal` node whose text is the visible rows with soft wraps joined, a caret offset that matches the cursor, and, after new output, a text-inserted update that covers exactly the new text; updates are coalesced to one per frame and capped at `4 KiB` of announced text. CI asserts on that tree. Reading it with `Orca` over AT-SPI2 is a manual check before a release and is covered for the whole stack by `AT-F3I-16`.
20. **`AT-TRM-20` (Mid-Session `npkvulkan -> npkrender-fb` GPU Crash Survival)**: Killing `npkvk_drv` during an active shell/TUI session hot-swaps `TerminalAnvil` to `npkrender-fb` with **`0` dropped PTY bytes and `0` child shell termination**: a child that prints a numbered line every millisecond shows no gap in its numbers across the switch, and its pidfd is not readable afterwards. On a runner without a Vulkan driver (software or hardware) the test injects `EDriverFault` through the renderer's supervisor instead of killing a process.
21. **`AT-TRM-21` (NIKOS Formal Verification Gate)**: `ikos-analyzer` reports **`0` errors and `0` warnings (`SAFE`)** across `npkterm_seed.npk` (`51` checks) and all pure parser, firewall, grid, and protocol modules.
22. **`AT-TRM-22` (Headless Linux CI Gate)**: `scripts/run_headless_term_ci.sh` passes end-to-end in a container in `< 40` seconds, not counting the `256 MiB` throughput runs of `AT-TRM-03` and the `10,000,000`-byte fuzz of `AT-TRM-04`, which run in a separate job.
23. **`AT-TRM-23` (Session, Controlling Terminal & Job Control)**: A child spawned through `npkterm-ptyexec` (the work package's own test binary, run as the child with a probe argument) reports that `getsid(0) == getpid()`, that `tcgetpgrp(0) == getpgrp()`, that opening `/dev/tty` succeeds, that `SIGINT`, `SIGTSTP` and `SIGHUP` have the default disposition and the signal mask is empty even when the test parent ignored and blocked them, and that its working directory is the one in `PtySpawnSpec`. Writing `0x03` to the master ends a running `sleep 60` with `SIGINT`; a `pty_resize` delivers `SIGWINCH` and `TIOCGWINSZ` in the child returns the new size. A nonexistent program path shows the trampoline's one-line message in the terminal and exit status `127`. `IUTF8` is set on the slave.
24. **`AT-TRM-24` (Selection Modes & Copied Text)**: For a committed grid with soft-wrapped lines, width-2 clusters, a ZWJ emoji and trailing blanks, each of the five selection modes of section 3.6 yields the committed text: wrapped rows joined without a newline, trailing blanks dropped, each cluster once, block rows ended by newlines. A selection scrolled `3,000` lines into the scrollback still copies the same text, and printing over one of its cells clears it.

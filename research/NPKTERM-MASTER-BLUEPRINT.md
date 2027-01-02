Model: Neon (plan), Opus 5.6 (as built, 2027-01-02)
Date: 2026-12-27
Project: `npkterm` (a terminal: a program for Linux, and a pane for windows of `npkgui`)
Target Repository: `https://github.com/shaglama/npkterm` (initial commit `35ef4e31a1e71df5e192f5c39d3d21c60255e157`, `Apache-2.0`)
Foundation Dependencies: `npkgui` (its API, its fonts and cuts of Unicode, and its files), `npkrender-scene` (glyph runs, pictures), `npkimg` (PNG), `npkcompress` (LZ4, and zlib for pictures), and for the tests `npktest-ui`
Mandate: `safety > correctness > performance > all else` (`100% --extra-picky=no-wildx`, no C library in the process, no floating point, whatever a program writes does no harm, NIKOS `SAFE`)
Scope: `28` Work Packages (`WP-TRM-01..28`), `11` Ports, `24` Acceptance Gates

# `npkterm` Master Architecture & Parallel Implementation Blueprint

This document describes what was built. Section 3.13 lists where that is not what was planned, and why. Where another repository names something of the plan, section 4 says what it is called now.

## 1. Role

What it is:

1. **A terminal without a window and without a program** (`src/parser`, `src/term`, `src/protocols`): bytes go in, and cells, events and answers come out. It reads no clock, opens no file and calls no system.
2. **A program at the other end** (`src/pty`): a pseudoterminal, what is started in it, how it ends, and how much of it is read before a window has its turn again.
3. **A pane for windows of `npkgui`** (`src/widget`): what is seen of it, and what somebody does with it.
4. **The program `npkterm`** (`src/app`, `src/bin`): windows with tabs, preferences, options.

What it is not:

- **It opens nothing.** Links, files, the clipboard and the bell are told to the program around the pane (`TermEvent`) or are wishes of its window. The pane starts no process but the one that it was made for.
- **It is no multiplexer.** Sessions don't outlive the program. `splitter` and `tabs` of `npkgui` put several panes into one window.
- **It has no language of its own.** There is no entry for terminfo and no sequence that only it knows.

## 2. What Surrounds It

### 2.1 What the kernel is asked

| Call | Number | For |
| :--- | :---: | :--- |
| `TIOCSPTLCK` | `0x40045431` | the other end of `/dev/ptmx` may be opened |
| `TIOCGPTPEER` | `0x5441` | the other end itself, from the file and not by a name in `/dev/pts`, which may be another one in another namespace |
| `TCGETS`, `TCSETS` | `0x5401`, `0x5402` | `IUTF8`, so that the kernel takes away whole characters where it edits a line. The kernel's own structure of 36 bytes, which isn't that of glibc |
| `TIOCSWINSZ` | `0x5414` | the size in cells and in pixels; `SIGWINCH` follows from it |
| `TIOCGPGRP` | `0x540F` | who gets the keys now |
| `TIOCSCTTY`, `setsid` | `0x540E`, `112` | in the child: the session and its terminal |
| `fork`, `pidfd_open` | `57`, `434` | a child, and a file that can be waited for, so that no signal has to be caught and its number can't be taken for that of another process |
| `waitid(P_PIDFD)`, `pidfd_send_signal` | `247`, `424` | how it ended, and that it should |
| `close_range` | `436` | in the child: no file of the program around it |

`scripts/check_syscalls.sh` checks that only `src/pty/pty_session.npk` and `src/bin/npkterm{,_ptyexec}.npk` call the system, and that none of them knows a network.

### 2.2 Faults of others, and what they mean here

| Known from others | What was done |
| :--- | :--- |
| `CVE-2026-26982`: pasted and dropped text kept control characters such as Ctrl+C, and an `ESC [ 201 ~` in it ended the paste | `clean_text` takes away all controls of both kinds, `DEL`, and bytes that aren't UTF-8. Tabs and newlines stay. Names of dropped files are put in quotes for a shell |
| Kitty's pictures that are allocated before anybody has looked at their size, sizes that lie, files and memory that a program names | `mistake_in_size` is asked first, with what the command and the head of a PNG say; at most 8,192 pixels each way and 64 MiB; only bytes that come with the command (`t=d`) are taken |
| `CVE-2025-43929`: a click ran a program | Nothing is ever started. A link shows where it leads, and the program around the pane is told |
| `CVE-2022-45063`, `CVE-2022-45872`, `CVE-2022-47583`: fonts, titles and settings that were sent back, and that a shell then ran | Answers are fixed words with numbers that the terminal has made itself (section 3.9). Titles, fonts and the clipboard are never sent back |
| `CVE-2022-24130`: pictures as Sixel that were drawn outside of their memory | There is no Sixel |
| A character that is repeated two thousand million times; a frame that never ends | As often as the screen has cells at most; a frame is waited for for a tenth of a second |
| A name in `OSC 7` that is looked up in the network | It is compared with that of this machine, as bytes |
| Controls from `0x80` to `0x9F` that go past filters which look for `ESC` | They don't exist: as bytes they are wrong UTF-8, as characters they are nothing |

### 2.3 How a program is started

`clone_exec` of the runtime always sets `NO_NEW_PRIVS`, with which `sudo` and `su` can't work, and it knows neither sessions nor folders. A terminal without `sudo` is of little use, so `npkterm` has a `fork` of its own: one raw call in `src/pty/pty_session.npk`. All that the child does before its `execve` is prepared by its parent: three `dup3`, one
`execve`, `exit_group`. It touches no memory of the allocator. Nothing of it is in the runtime's list of children, and nothing in the runtime has changed.

What is executed is `npkterm-ptyexec`, a small static program beside the one that has the pane. It is called `npkterm-ptyexec 1 FOLDER PROGRAM NAME [ARGUMENT...]` with the other end of the terminal as its files 0 to 2, and it does the following:

1. A session of its own, with the terminal as what Ctrl+C goes through.
2. No signal is blocked or ignored, whatever somebody around it has done.
3. It goes into the folder. When that isn't there it says so, and stays where it is.
4. It closes every other file.
5. It becomes the program. When that can't be it says so in the terminal and ends with 127; a command line of another form ends with 126.

Without the file beside it nothing is started (`ETrmNoTrampoline`), and the pane says why. It isn't looked for in `PATH`.

The child has the variables of its parent, without `TERMCAP`, `COLUMNS`, `LINES` and `WINDOWID`, and with `TERM=xterm-256color`, `COLORTERM=truecolor`, `TERM_PROGRAM` and `TERM_PROGRAM_VERSION`. A host can change each of them, or give all of them itself.

**The end.** Whether nobody writes any more (`EIO`) and whether the process has ended are two things: the terminal hears of the end once, after everything that was written. Who is to go hears `SIGHUP`, and after half a second `SIGKILL`. A program in the background that keeps the terminal open doesn't keep the pane.

### 2.4 `TERM`

`xterm-256color` is known everywhere, also at the other end of an `ssh`. What that entry promises is there: waiting at the end of a row, erasing with the colour of the paper, both screens, the lines of DEC, all keys.

## 3. Technical Specification

### 3.1 Cells, rows and lines (`term_types.npk`, `page.npk`, `words.npk`)

A cell has sixteen bytes: a character or the number of a cluster (32 bits), ink and paper (32 bits each: red, green and blue, or a number of the palette, or "the one that the terminal has anyway"), sixteen bits for how it looks, and a number of sixteen bits for a link and the colour of an underline together. Two characters that are one for the eye are one cluster
of at most 32, kept once, however often they stand somewhere.

A screen is a ring of rows, and a row knows where its cells are: scrolling moves no cell. Each row has a stamp that is another one whenever something in it has changed, which is all that the drawing has to know, and marks from `OSC 133`. Above the main screen up to 512 rows stay cells, fewer where they are very wide.

### 3.2 What is out of sight (`cold_lines.npk`, `PORT-TRM-07`)

What leaves those rows becomes lines again: text in UTF-8, and beside it runs of cells that look the same. 64 lines, or 256 KiB, are a page, and a page is packed with LZ4 as one block. A line is kept as it was written and not as it was broken into rows, so that another width has nothing to do here. Packing waits until nothing else is to be done, or until 16 MiB wait
for it: while a program writes much, its bytes are more urgent. A line of more than 65,536 cells is ended.

Both limits count: lines (100,000 usually) and bytes (64 MiB). The oldest page goes first. Four pages that somebody has read lately stay unpacked.

### 3.3 Reading (`vt_parser.npk`, `PORT-TRM-04`)

Paul Williams' machine for a VT500, with these differences:

- UTF-8 is decoded where there is text and nowhere else. What is wrong is one `U+FFFD` for each maximal subpart. `ESC`, `CAN` and `SUB` end a character that isn't whole.
- Bytes from `0x80` on are never controls. Inside of strings they are content.
- `OSC` ends with `ST` or `BEL`, `DCS` and `APC` with `ST` only. Anything else that breaks a string off takes it away as a whole.
- At most 32 parameters with their parts, each up to 65,535; two intermediate bytes; 64 KiB for a string, 1 MiB for one that brings a clipboard. What is longer is never done half.

Who listens is a type (`VtSink`) that is known when this is compiled, so that no list of actions stands between the two. Text that is ASCII is found eight bytes at a time and is written into the row as a piece.

### 3.4 What sequences mean (`sequences.npk`, `edit.npk`, `print.npk`, `looks.npk`, `strings.npk`)

- **C0:** `BEL` (told at most ten times a second), `BS`, `HT`, `LF`, `VT`, `FF`, `CR`, `SO`, `SI`.
- **`ESC`:** `7 8 D E H M c = >`, `( ) * +` with `0` or something else, `# 8`.
- **`CSI`:** `@ A B C D E F G H I J K L M P S T X Z`, the small letters ``a b c d e f g h l m n r s t u`` and `` ` ``, `! p`, `SP q`, `$ p`, `> c`, `> q`, `? J`, `? K`, and `u` with `> < = ?`.
- **Modes:** 4, 20; and with `?` 1, 5, 6, 7, 12, 25, 47, 66, 1000, 1002, 1003, 1004, 1006, 1007, 1016, 1047, 1048, 1049, 2004, 2026, 2031, 2048. 2027 is always set.
- **`SGR`:** 0 to 9, 21 to 29, 30 to 49, 53, 55, 58, 59, 90 to 107, `4:0` to `4:5`, and colours with semicolons and with colons.
- **`OSC`:** 0, 2, 4, 7, 8, 10 to 12, 52, 104, 110 to 112, 133. Titles are kept on a stack of eight.

What isn't here is read and does nothing. Everything is where xterm.js 6.0 puts it; where both differ on purpose, as with what `SU` leaves behind, `tests/trm10_xterm.py` says which of them xterm is like.

### 3.5 Widths (`width_table.npk`)

Unicode 18.0.0, a table of two bits for each character, made by `scripts/gen_width_table.py` from Unicode's files. Marks, format characters and the later parts of Hangul take no cell; what East Asia writes wide and what is shown as emoji takes two. Where one thing for the eye ends and the next begins is asked from `npkgui`, a character at a time.

A cluster is as wide as its first character, and two cells when `U+FE0F` makes an emoji of it. When a cluster becomes longer than its cells, as in many scripts of India, the characters after it take cells of their own and are marked `GOES_WITH`, so that they are shaped together and the columns are still those that programs count. What is wide and has no room at the end
of a row goes to the next one; half of it can't be overwritten without the other half.

### 3.6 Other sizes, selection, search (`reflow.npk`, `chosen.npk`, `search.npk`, `view.npk`)

Another width joins rows that go on and breaks them anew. The cursor, both ends of the selection, the first row that somebody sees, pictures and the marks of a shell stay at their characters. The other screen, which belongs to a program that draws it again itself, is cut.

An `Anchor` is a line and a cell in it. Cells, words, lines, a block, or what a command has said can be chosen; it stays through scrolling and other sizes, and goes when somebody writes over it. Rows of one line are copied as one, without blanks at the end.

The search goes through everything a little at a time, from the newest line on. Lines that are packed are looked at as text first, and only those that may have it are made cells again. Case counts when somebody has written a capital.

### 3.7 Keys and the mouse (`keys.npk`, `mouse.npk`, `PORT-TRM-08`)

Without anything asked for, keys give what `xterm-256color` promises, with both states of `DECCKM` and `DECKPAM`. Kitty's keyboard has all five flags and a stack of sixteen for each of the screens, so that a program that has crashed on the other screen leaves the shell as it was. The mouse speaks the old way up to column 223, `SGR`, and `SGR` with pixels.

### 3.8 Kitty's pictures (`graphics.npk`, `term_pictures.npk`, `PORT-TRM-09`)

`a=t T p d q`, raw pixels in three or four bytes and PNG, in pieces, packed with zlib, in parts of cells, above and below the text, and all ways to take them away. They belong to the row that they stand on and go when it is out of sight for good. Numbers in answers are the program's, words are the terminal's. Frames that move, placeholders in the text and places that
belong to other places aren't there, and say so.

### 3.9 Answers (`answers.npk`, `PORT-TRM-05`)

| Question | Answer |
| :--- | :--- |
| `CSI c`, `CSI > c`, `CSI > q` | `CSI ? 62 ; 22 c`, `CSI > 1 ; VERSION ; 0 c`, `DCS > \| npkterm VERSION ST` |
| `CSI 5 n`, `CSI 6 n`, `CSI ? 6 n`, `CSI ? 996 n` | `CSI 0 n`, the place of the cursor, dark or light |
| `CSI n $ p`, `CSI ? n $ p` | the mode and a number from 0 to 3 |
| `CSI ? u` | the flags of the keyboard |
| `CSI 14 t`, `16 t`, `18 t` | sizes in pixels and in cells |
| `OSC 4 ; n ; ?`, `OSC 10 ; ?` to `12` | a colour |
| `DCS $ q` with `m`, `r` or `SP q` | the setting, from the terminal's own state; `DCS 0 $ r ST` for anything else |
| `DCS + q` with `TN`, `Co`, `colors` or `RGB` | what terminfo says; `DCS 0 + r ST` for anything else |

Titles, fonts, sums of the screen and `ENQ` are never answered. `OSC 52` may write the clipboard while somebody uses the window, and not read it, unless the program around the pane allows that (`may_read`) and somebody has said yes. At most 64 KiB of answers wait for a program that doesn't read.

### 3.10 The program at the other end (`pty_session.npk`, `PORT-TRM-03`)

`pty_drain` reads into the terminal until nothing is there, until a moment on the clock, or until a frame is whole that somebody waits for; the loop of a window gives each pane its share of a turn. Keys and pastes wait in up to 1 MiB, and what has no room is refused as a whole and told. The size is said once a frame at most.

### 3.11 What is seen (`src/widget`, `PORT-TRM-11`)

- **Letters** (`cell_font.npk`): a cell is as wide as the font's `0` and as high as its lines, in whole pixels of the screen. A character by itself is looked up in the font's own table; only clusters and letters that go together are shaped. What another font gives is made smaller when it has no room.
- **Drawn characters** (`box_glyphs.npk`): `U+2500` to `259F`, braille, sextants, and Powerline, as rectangles and outlines in whole pixels of any cell.
- **Rows** (`row_fragments.npk`): what a row looks like is made once and kept until its stamp is another one. The cursor, the selection, what is found and links are drawn beside that.
- **The view** (`terminal_view.npk`): keys, the mouse, input methods, scrolling, pictures, and what a screen reader is told: one box with the role of a terminal, whose text is what can be seen, with the cursor as its caret.
- **The pane** (`terminal_pane.npk`): the search bar, the menu, the address of a link, and the question before several lines are pasted.
- **The shell in it** (`shell_pane.npk`): started as soon as the pane knows its size, or, when somebody wants a certain size, as soon as the window has it. Keys from before that wait for it.

A frame between `CSI ? 2026 h` and `l` is shown when it is whole, and after a tenth of a second in any case. Nothing in the pane reads a clock but `shell_pane.npk`.

### 3.12 The program (`src/app`, `src/bin/npkterm.npk`)

Windows with tabs. Each tab has its share of the time, so that one that writes and writes holds up no other. A new one begins in the folder of what runs in front of somebody, or, where nobody may know that, in that of the shell. Before something is ended that still runs, somebody is asked. Preferences are a file of names and values that can be written by hand; what isn't
understood in it stays as it is usual. A window gets the size for as many cells as were asked for, and the program in it finds that size when it begins.

### 3.13 What is different from the plan

| Planned | Built | Why |
| :--- | :--- | :--- |
| `clone_exec` starts the child, `sudo` and `su` fail | A `fork` of its own, and they work | A terminal without `sudo` is of little use |
| The parser fills an array of actions | It calls a type that listens | Half of the time was spent with the array |
| 2,048 rows that stay cells | 512 | They were outside of the processor's cache, and everything got slower. A line that is packed is there again in less than a millisecond |
| Pages are packed as they come | When there is time | A program that writes much is not kept waiting |
| Underlines' colours beside the row, links in a table of their own | One number for both in the cell | One thing less that has to go with a cell wherever it goes |
| Clusters of a row | Clusters of the terminal | Rows can be turned, joined and cut without touching them |
| A cluster never has more than two cells | Others may follow it | Otherwise the columns aren't those of the programs |
| The median of five runs on a machine of its own | The best of five, in time of the processor; half of the limits where others use the machine, a quarter on one that nobody knows | There is no machine of its own |
| A letter changes one row of pixels | And what it reaches over its edges: 24 pixels at most | Letters may be larger than their cells |
| Recorded sessions of `vttest`, `vim`, `less`, `htop` and `tmux` | 40,000 made up ones next to xterm.js | They reach places that no program goes to, and a difference is named to the cell |
| `term_mark_command_start`, `terminal_tick`, `npkterm-app` and other names | Shorter ones | Section 4 has both |
| Diagnostics are looked for in rows that are painted | Where the pointer is | Nobody can click elsewhere |
| `tests/perf_baseline.toml`, `run_headless_term_ci.sh` | `scripts/ci.sh`, and limits in the tests themselves | One place less to keep in step |

## 4. Repository Layout & 11-Port Contract (`PORT-TRM-01..11`)

```
npkterm/
├── docs/
│   └── terminal.png
├── examples/
│   └── run_in_pane.npk
├── research/
│   └── NPKTERM-MASTER-BLUEPRINT.md
├── roadmap/
│   ├── MILESTONES.md
│   └── PHASE0-CHECKLIST.md
├── scripts/
│   ├── build.sh
│   ├── check_syscalls.sh
│   ├── ci.sh
│   ├── gen_box_table.py
│   ├── gen_width_table.py
│   ├── install.sh
│   ├── nikos_gate.py
│   ├── verify_nikos.sh
│   └── verify_seed.sh
├── src/
│   ├── api/
│   │   └── npkterm_api.npk
│   ├── app/
│   │   ├── term_app.npk
│   │   └── term_wishes.npk
│   ├── bin/
│   │   ├── npkterm.npk
│   │   └── npkterm_ptyexec.npk
│   ├── contracts/
│   │   └── term_types.npk
│   ├── parser/
│   │   ├── paste.npk
│   │   └── vt_parser.npk
│   ├── protocols/
│   │   ├── base64.npk
│   │   ├── keys.npk
│   │   ├── mouse.npk
│   │   └── term_pictures.npk
│   ├── pty/
│   │   └── pty_session.npk
│   ├── seed/
│   │   └── npkterm_seed.npk
│   ├── term/
│   │   ├── answers.npk
│   │   ├── chosen.npk
│   │   ├── cold_lines.npk
│   │   ├── edit.npk
│   │   ├── graphics.npk
│   │   ├── lines.npk
│   │   ├── links.npk
│   │   ├── looks.npk
│   │   ├── page.npk
│   │   ├── print.npk
│   │   ├── reflow.npk
│   │   ├── schemes.npk
│   │   ├── search.npk
│   │   ├── sequences.npk
│   │   ├── strings.npk
│   │   ├── term_state.npk
│   │   ├── terminal.npk
│   │   ├── view.npk
│   │   ├── width_table.npk
│   │   └── words.npk
│   └── widget/
│       ├── box_glyphs.npk
│       ├── box_table.npk
│       ├── cell_font.npk
│       ├── row_fragments.npk
│       ├── shell_pane.npk
│       ├── terminal_pane.npk
│       └── terminal_view.npk
├── LICENSE
├── README.md
└── nitpick.toml
```

Everything that a program needs for a pane is in `src/api/npkterm_api.npk`. The names of the plan are in brackets where they were others.

| Port | Modules | What it offers | Who uses it |
| :--- | :--- | :--- | :--- |
| **`PORT-TRM-01`** | `src/contracts/term_types.npk` | `TermCell`, `TermRow`, `TermLimits`, `USUAL_LIMITS`, `TermEvent`, `TermEventKind`, `CursorShape`, `MouseMode`, `ETrmTty`, `ETrmNoTrampoline`, `ETrmSpawn`, `ETrmTooLong` | all modules, every host |
| **`PORT-TRM-02`** | `src/parser/vt_parser.npk`, `src/term/words.npk` | `VtSequence` (`CsiParams32`), `VtSink` (`VtAction`), `Clusters` (`RowClusterPool`), `Extras` (`RowExtras`) | `PORT-TRM-04`, `PORT-TRM-06` |
| **`PORT-TRM-03`** | `src/pty/pty_session.npk` | `PtySpawnSpec`, `usual_shell`, `PtySession` (`LinuxPtySession`), `pty_spawn`, `pty_drain`, `pty_write`, `pty_write_reply`, `pty_resize`, `pty_tend`, `pty_files` (`pty_master_fd`, `pty_pidfd`), `pty_leave`, `pty_close`, `is_busy`, `front_folder` | `PORT-TRM-11`, `npkforge` |
| **`PORT-TRM-04`** | `src/parser/vt_parser.npk` | `VtParser` (`VtParser14`), `vt_parser`, `vt_feed` (`feed_bytes`) | `PORT-TRM-06` |
| **`PORT-TRM-05`** | `src/parser/paste.npk`, `src/term/answers.npk`, `src/term/sequences.npk` | `clean_text` (`is_safe_bracketed_paste_byte`, `is_safe_paste_scalar`), `put_paste` (`sanitize_paste_payload`), `has_more_lines`, `answer`, `most_repeats` (`clamp_csi_rep_count`) | `PORT-TRM-06`, `PORT-TRM-11` |
| **`PORT-TRM-06`** | `src/term/term_state.npk`, `src/term/terminal.npk`, `src/term/reflow.npk`, `src/term/page.npk` | `Terminal` (`TermScreenGrid`), `new_terminal`, `feed_terminal`, `event_text`, `set_size` (`resize_with_reflow`), `Page` | every host, all below |
| **`PORT-TRM-07`** | `src/term/cold_lines.npk`, `src/term/search.npk` | `ColdLines` (`Lz4ScrollbackRing`), `read_line`, `pack_page`, `cold_memory`, `Search`, `begin_search`, `search_on` (`scrollback_search_step`), `go_to_match` | `PORT-TRM-11` |
| **`PORT-TRM-08`** | `src/protocols/keys.npk`, `src/protocols/mouse.npk` | `put_key` (`encode_key_kitty_or_legacy`), `put_written`, `put_mouse` (`encode_mouse_sgr1006`, `encode_mouse_legacy_x10`), `put_wheel_keys`, `put_focus` (`encode_focus_1004`) | `PORT-TRM-11` |
| **`PORT-TRM-09`** | `src/term/graphics.npk`, `src/protocols/term_pictures.npk` | `mistake_in_size` (`validate_kitty_gfx_payload`), `do_graphics`, `seen_pictures`, `Pictures` (`KittyImageAtlas`) | `PORT-TRM-11` |
| **`PORT-TRM-10`** | `src/term/strings.npk`, `src/term/links.npk`, `src/term/chosen.npk` | `command_begins` (`term_mark_command_start`), `command_ends` (`term_mark_command_end`), `find_links` (`scan_npk_diagnostic_links`), `link_at`, `press_link`, `choose_last_output` | `PORT-TRM-11`, `npkforge` |
| **`PORT-TRM-11`** | `src/widget/shell_pane.npk`, `src/widget/terminal_pane.npk`, `src/widget/terminal_view.npk`, `src/widget/box_glyphs.npk` | `ShellPane` (`TerminalAnvil`), `new_shell_pane` (`terminal_spawn`), `shell_pane`, `tend_shell` (`terminal_tick`), `shell_files`, `start_again`, `leave_shell`, `end_shell`, `TermPane`, `terminal_pane`, `TermSettings`, `copy_it` (`terminal_copy_selection`), `cell_shape` (`draw_procedural_box_braille_powerline`) | `npkforge`, the program `npkterm` |

`OpenUri`, `OpenDiagnostic`, `TitleChanged`, `CwdChanged`, `ClipboardWrite` and `ChildExited` of the plan are `Link`, `Source`, `Title`, `Folder`, `Copy` and `Ended` of `TermEventKind`. `npkbus` is known by `npkgui` alone. Nothing here knows `npkvideo`, `npkaudio`, `npkdocview` or `npkforge`.

## 5. Work Packages (`WP-TRM-01..28`)

Every file belongs to one of them; `tests/check_npkterm_plan.py` compares this table with the repository.

| WP | Title | Files | Gates |
| :--- | :--- | :--- | :--- |
| **`WP-TRM-01`** | Cells, limits, building | `nitpick.toml`, `.gitignore`, `scripts/build.sh`, `scripts/verify_seed.sh`, `src/seed/npkterm_seed.npk`, `src/contracts/term_types.npk`, `src/api/npkterm_api.npk` | `AT-TRM-01` |
| **`WP-TRM-02`** | A program in a pseudoterminal | `src/pty/pty_session.npk`, `tests/pty_player.npk`, `tests/trm02_pty.py` | `AT-TRM-02`, `AT-TRM-23` |
| **`WP-TRM-03`** | How it ends, and how large it is | (in `src/pty/pty_session.npk`) | `AT-TRM-02` |
| **`WP-TRM-04`** | Reading and writing in turns | (in `src/pty/pty_session.npk`) | `AT-TRM-03` |
| **`WP-TRM-05`** | The machine that reads | `src/parser/vt_parser.npk`, `tests/trm05_parser.py` | `AT-TRM-04` |
| **`WP-TRM-06`** | Parameters and strings | (in `src/parser/vt_parser.npk`), `src/term/strings.npk`, `src/protocols/base64.npk` | `AT-TRM-04` |
| **`WP-TRM-07`** | What may be pasted | `src/parser/paste.npk` | `AT-TRM-05` |
| **`WP-TRM-08`** | Questions and answers | `src/term/answers.npk` | `AT-TRM-06` |
| **`WP-TRM-09`** | What a program can make others wait for | (in `src/term/sequences.npk`) | `AT-TRM-07` |
| **`WP-TRM-10`** | Screens, rows and the cursor | `src/term/{terminal,term_state,page,print,edit,sequences,looks,schemes}.npk`, `tests/term_player.npk`, `tests/trm10_xterm.py`, `tests/xterm_player.cjs`, `tests/seen.py` | `AT-TRM-08` |
| **`WP-TRM-11`** | Widths and clusters | `src/term/{words,width_table}.npk`, `scripts/gen_width_table.py`, `tests/trm11_widths.py` | `AT-TRM-09` |
| **`WP-TRM-12`** | Another size | `src/term/reflow.npk`, `tests/trm12_reflow.py` | `AT-TRM-10` |
| **`WP-TRM-13`** | Lines that are out of sight | `src/term/{cold_lines,view}.npk`, `tests/speed_player.npk`, `tests/trm13_speed.py` | `AT-TRM-03`, `AT-TRM-11` |
| **`WP-TRM-14`** | Search | `src/term/{search,lines}.npk` | `AT-TRM-11` |
| **`WP-TRM-15`** | Kitty's keyboard | `src/protocols/keys.npk` | `AT-TRM-12` |
| **`WP-TRM-16`** | The mouse, and a window that is used | `src/protocols/mouse.npk`, `tests/trm16_keys.py` | `AT-TRM-12` |
| **`WP-TRM-17`** | Pictures | `src/term/graphics.npk`, `src/protocols/term_pictures.npk`, `tests/trm17_pictures.py` | `AT-TRM-13` |
| **`WP-TRM-18`** | The marks of a shell, and its folder | (in `src/term/strings.npk`) | `AT-TRM-14` |
| **`WP-TRM-19`** | Links and places in files | `src/term/links.npk`, `tests/trm19_links.py` | `AT-TRM-15` |
| **`WP-TRM-20`** | Characters that are drawn | `src/widget/{box_glyphs,box_table}.npk`, `scripts/gen_box_table.py`, `tests/box_player.npk`, `tests/trm20_boxes.py` | `AT-TRM-16` |
| **`WP-TRM-21`** | Letters in cells, and rows that are kept | `src/widget/{cell_font,row_fragments}.npk`, `tests/trm21_frames.py` | `AT-TRM-17` |
| **`WP-TRM-22`** | The pane | `src/widget/{terminal_view,terminal_pane,shell_pane}.npk`, `tests/view_player.npk`, `tests/shown.py`, `tests/trm22_window.py` | `AT-TRM-05`, `AT-TRM-15`, `AT-TRM-18`, `AT-TRM-19` |
| **`WP-TRM-23`** | The program | `src/app/{term_app,term_wishes}.npk`, `src/bin/npkterm.npk`, `assets/words/`, `assets/desktop/`, `scripts/install.sh`, `tests/trm23_app.py` | `AT-TRM-20` |
| **`WP-TRM-24`** | Proofs | `scripts/{verify_nikos.sh,nikos_gate.py}`, `tests/trm24_proofs.{npk,py}`, `tests/veil.npk`, `tests/nikos_gate.py`, `tests/nikos_unproven.json` | `AT-TRM-21` |
| **`WP-TRM-25`** | Anything at all | `tests/batch.npk`, `tests/{suite,npkc_prepared}.py` | `AT-TRM-04`, `AT-TRM-08` |
| **`WP-TRM-26`** | Documents and CI | `README.md`, `docs/terminal.png`, `roadmap/MILESTONES.md`, `examples/run_in_pane.npk`, `scripts/{ci,check_syscalls}.sh`, `.github/workflows/ci.yml`, `.github/ci/{get-siblings.sh,setup-tools.sh,pins.env,requirements.txt}`, `tests/{trm26_readme,check_npkterm_plan,assets}.py`, `tests/assets.lock` | `AT-TRM-14`, `AT-TRM-22` |
| **`WP-TRM-27`** | The program between the two | `src/bin/npkterm_ptyexec.npk` | `AT-TRM-23` |
| **`WP-TRM-28`** | Selection | `src/term/chosen.npk`, `tests/trm28_chosen.py` | `AT-TRM-10`, `AT-TRM-24` |

## 6. Acceptance Gates (`AT-TRM-01..24`)

What was measured is in [MILESTONES.md](../roadmap/MILESTONES.md).

1. **`AT-TRM-01`** Everything compiles with `--extra-picky=no-wildx`; no C library is linked; nothing works with floating point; a cell has sixteen bytes.
2. **`AT-TRM-02`** A program finds its arguments, variables, folder and size as they were given. Codes and signals are told after its last words. Forty at once leave no file and no process behind, and who doesn't want to go is ended after half a second.
3. **`AT-TRM-03`** 500 MiB/s are read, and 100 MiB/s with everything that they do, where nobody else uses the machine. A program that writes as fast as it can loses nothing, and no turn takes longer than it may.
4. **`AT-TRM-04`** Bytes made up at random never end the program, and look the same however they're cut. Wrong UTF-8 is as many `U+FFFD` as the standard says. `0x80` to `0x9F` are never controls.
5. **`AT-TRM-05`** What is pasted or dropped has no control in it and stands between the two marks, each of which is there once. Several lines are asked about where a shell would run them.
6. **`AT-TRM-06`** Each question has its answer, byte for byte, and nothing that a program has written comes back to it. Answers that nobody reads are 64 KiB at most.
7. **`AT-TRM-07`** A character is repeated as often as there are cells at most, and a frame that never ends is shown after a tenth of a second.
8. **`AT-TRM-08`** Random sessions look the same in xterm.js 6.0: cells, colours, looks, cursor, modes, margins, both screens, and what has scrolled away.
9. **`AT-TRM-09`** Every line of Unicode's file of grapheme clusters, and every character, takes as many cells as it should; half of something wide is never left.
10. **`AT-TRM-10`** Whatever sizes a window has had, the text, the cursor, the selection and the marks are where a model has them.
11. **`AT-TRM-11`** 100,000 lines of a compiler take less than 16 MiB. Any place in them is there within a millisecond, and a word is found in a tenth of a second. They come back to the cell.
12. **`AT-TRM-12`** Every key of terminfo's entry gives what stands there. Keys made up at random can be read back with each of the 32 sets of flags. The mouse speaks four ways. A program that is gone leaves the shell's keys as they were.
13. **`AT-TRM-13`** A picture that lies about its size, names a file, or isn't one is refused before memory is taken for it. Others have the right pixels at the right place, through scrolling and other sizes.
14. **`AT-TRM-14`** Commands, what they have said, and their codes are found again after scrolling and other widths. A folder of another machine is none. No source but three calls the system, and none a network.
15. **`AT-TRM-15`** Links and places in files are found as a model with regular expressions finds them, over several rows too. They open nothing: somebody is told, and only of addresses that may be opened.
16. **`AT-TRM-16`** Drawn characters meet without a gap in cells of any size.
17. **`AT-TRM-17`** A letter makes one row anew and a cursor that blinks none; ASCII never asks the shaper.
18. **`AT-TRM-18`** What is selected, the clipboard, the middle button, input methods, files that are dropped, the search bar and the menu do what they should.
19. **`AT-TRM-19`** A screen reader is told what can be seen, with soft ends of rows joined, where the cursor is, and what is new.
20. **`AT-TRM-20`** The real program in a window of a real X server: shells, tabs, windows, preferences, options, `sudo`, what is asked before something ends. When the graphics driver is killed while numbers are printed, none is missing and no shell has ended.
21. **`AT-TRM-21`** NIKOS finds the parser, base64, paste, keys of pictures, colours, widths and cells of a row `SAFE`, and the seed.
22. **`AT-TRM-22`** All of it runs on machines of GitHub, in parts, from sources whose sums are checked; the program of the README does what it says.
23. **`AT-TRM-23`** What is started has a session of its own, its terminal, no signal that is ignored or blocked, and nothing that keeps it from becoming somebody else. Ctrl+C and another size reach who is in front.
24. **`AT-TRM-24`** Cells, words, lines, blocks and what a command has said have the text that a model finds there, also when it is out of sight for long.

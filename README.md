# npkterm

[![CI](https://github.com/shaglama/npkterm/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/shaglama/npkterm/actions/workflows/ci.yml)

A terminal in [Nitpick](https://github.com/alternative-intelligence-cp/nitpick), made with [npkgui](https://github.com/shaglama/npkgui): a program for Linux, and a pane that other programs put into their windows. Without a C library.

![A window with two terminals: a listing in colours, places in files, a picture, and text in many scripts](docs/terminal.png)

- **What a program writes is never trusted.** Nothing that arrives can type, run or open anything, or read the clipboard. What a program is told when it asks is made of fixed words and numbers, and never of its own text. What is pasted can't end the paste by itself, and where a shell would run several
  lines at once, somebody is asked first.
- **The same cells as elsewhere.** Forty thousand sessions made up at random look the same in [xterm.js](https://xtermjs.org), cell for cell. `TERM` is `xterm-256color`, which every machine knows, and what that name promises is there.
- **All of Unicode 18.** Characters made of several, emoji, wide ones, and a font for every script that the system has one for. Lines, blocks, braille and the arrows of Powerline are drawn in whole pixels, so that they meet at any size.
- **Modern programs find what they look for:** Kitty's keyboard and its pictures, 24-bit colours, curly and coloured underlines, links, the mouse in pixels, and frames that are only shown when they're whole.
- **Nothing that was said is lost when the window changes.** 100,000 lines fit into less than 16 MiB, are broken into rows anew for every width, and are searched in a moment. A shell that marks its prompts gets more: a jump from one command to the next, and a copy of what the last one has said.
- **Places in files** in what a compiler writes, like `src/main.npk:12:5`, can be clicked, and the program around the terminal hears of it.
- **The graphics driver may die.** It is a process of its own. When it goes, the processor draws on, and no shell notices.
- **`sudo` works**, as does everything else that a terminal has to let through.

## The program

```sh
scripts/install.sh              # into ~/.local, or the folder that one names
npkterm -e htop                 # a program instead of a shell
```

It takes some minutes to build, and needs what is listed [below](#how-it-is-tested). `npkterm --help` names the options; what it looks like is in Preferences, and in `~/.config/npkterm/npkterm.conf`. Its font is the one that the desktop has for terminals, until somebody names another. It speaks English, Chinese, Dutch, French, German, Italian, Japanese, Polish, Portuguese, Russian, Spanish and Swedish.

| Keys | |
| :--- | :--- |
| `Ctrl+Shift+C`, `Ctrl+Shift+V` | Copy, paste. What is selected is pasted with the middle button or `Shift+Insert` |
| `Ctrl+Shift+T`, `Ctrl+Shift+N` | Another terminal in this window, or in a new one, in the same folder |
| `Ctrl+Shift+W`, `Ctrl+Shift+Q` | Close the terminal, close the window. When something still runs there, it asks |
| `Ctrl+Tab`, `Ctrl+PageUp`, `Ctrl+PageDown`, `Alt+1` to `Alt+9` | To another terminal. With `Shift`, `Ctrl+PageUp` and `Ctrl+PageDown` move this one |
| `Ctrl+Shift+F` | Search in everything that was said |
| `Shift+PageUp`, `Shift+PageDown`, `Shift+Home`, `Shift+End` | Back and forth |
| `Ctrl+Shift+Up`, `Ctrl+Shift+Down` | To the prompt before and after, when the shell marks them |
| `Ctrl++`, `Ctrl+-`, `Ctrl+0` | Larger, smaller, as it was |
| `Ctrl+,`, `F11` | Preferences, full screen |
| `Ctrl+F6` | Out of the terminal to the next part of the window, as `Tab` belongs to the program |

With the mouse, two clicks select a word, three a line, and `Alt` a block. `Ctrl` and a click open a link, which shows where it leads before. Where a program has the mouse, `Shift` takes it back.

## A terminal in a window of your own

Check out this repository next to npkgui and the repositories that [npkgui needs](https://github.com/shaglama/npkgui#readme), and import its one public file by a relative path. This window runs a command, says how it has ended, and runs it once more:

```nitpick
use "../../npkgui/src/api/npkgui_api.npk".*;
use "../src/api/npkterm_api.npk".*;

struct:Runner = { ShellPane:shell; string:said; };
impl:Runner:Program = {
    func:view = NIL(Runner->:self, Ui->:ui) never fails {
        // What the terminal has told since the last time
        int64:i = 0i64;
        while (i < self.shell.term.events.count) decreases (self.shell.term.events.count - i) {
            TermEvent:e = self.shell.term.events[i];
            fixed uint8[]:text = raw event_text(@self.shell.term, e);
            string:s = string_concat(string_from_bytes(text.ptr, text.len), "");
            if (e.kind == TermEventKind.Ended) { self.said = `It has ended with the code &{e.a}.`; }
            else if (e.kind == TermEventKind.Source) { self.said = `Line &{e.a} of &{s}`; }        // somebody has clicked on a place in a file
            else if (e.kind == TermEventKind.Link) { drop wish(ui, WishKind.OpenLink, string_bytes(s), 0i64); }
            i = i + 1i64;
        }
        drop events_are_done(@self.shell.pane.view, @self.shell.term);

        drop title_bar(ui, "Runner", raw frame_of(ui));
        drop row(ui, 8i64);
            if (raw main_button(ui, "Once more")) { self.said = ""; drop start_again(ui, @self.shell); }
            drop label(ui, self.said);
        drop close_box(ui);
        drop fill_column(ui, 0i64);
            discard(raw shell_pane(ui, "Output", @self.shell));
        drop close_box(ui);
        pass NIL;
    };
    // What the window's loop waits for besides the window, and what is done when something is there
    func:files = NIL(Runner->:self, List<WaitFile>->:out) never fails { drop shell_files(@self.shell, out); pass NIL; };
    func:tend = bool(Runner->:self, int64:until) never fails { pass (raw tend_shell(@self.shell, until)); };
    func:ends = NIL(Runner->:self) never fails { drop end_shell(@self.shell); pass NIL; };
};
```

[`examples/run_in_pane.npk`](examples/run_in_pane.npk) is the whole program. `npkterm-ptyexec` has to be beside it: a small program that starts what runs in the terminal, and becomes it.

| | |
| :--- | :--- |
| What runs | `usual_shell` gives a `PtySpawnSpec`: a program, its arguments, variables and folder. `start_again` runs it once more, `leave_shell` and `end_shell` end it, `is_busy` says whether something runs in the shell |
| How it looks | `TermSettings`: the font, its size, whether colours are those of the window, whether somebody is asked before several lines are pasted |
| How much is kept | `TermLimits`, usually `USUAL_LIMITS` |
| What the program around it hears | `TermEvent`: a title, the bell, another folder, a link, a place in a file, a command or the program itself that has ended. Nothing of it does anything by itself |
| The menu | `open_pane_menu` is true while the pane's menu is open: entries of your own go there |
| Without a process | `new_terminal` and `feed_terminal`: bytes go in, and `terminal_pane` shows what comes of them. `command_begins` and `command_ends` mark what one command has said |

The pane calls no service of the desktop and opens no file. A screen reader is told what the terminal shows, and what is new in it.

## What it doesn't have

- Sixel and iTerm's pictures, left and right margins, protected cells and rectangles. They are read and do nothing.
- Lines that are read from the right are shown in the order in which they were written, as in most terminals. Letters of Arabic aren't joined across cells.
- Ligatures of fonts for programmers.
- Panes side by side: `splitter` of npkgui does that in a program of your own, and tmux in this one.
- Windows and macOS.

## How it is tested

| | |
| :--- | :--- |
| Sequences | 40,000 random sessions next to xterm.js 6.0: cells, colours, cursor, modes and what has scrolled away |
| Anything at all | Bytes made up at random, cut at any place, do no harm and look the same; what isn't UTF-8 is replaced as Unicode says |
| Widths | Unicode's own file of characters that belong together, and every character there is |
| Lines | Random windows that grow and shrink, next to a model: text, cursor, selection and prompts stay where they were |
| Keys | Every key of terminfo's `xterm-256color`, the protocol's own tables, and keys made up at random that are read back |
| Pictures | In all formats and pieces; those that lie about their size cost no memory |
| Programs | Sessions, job control, signals, sizes, ends, `sudo`, and who doesn't want to go, with real programs |
| The window | The real program under a real X server, with tabs, windows, preferences, the clipboard, and a driver that is killed |
| Speed | 500 MiB/s are read, and 88 MiB/s with everything that they do, on a processor of 2017; typing a letter draws one row |
| Proofs | NIKOS: what reads the bytes of a program reads and writes nothing outside, whatever they are |

[MILESTONES.md](roadmap/MILESTONES.md) has the numbers for each gate.

```sh
python3 tests/assets.py                 # xterm.js and Unicode's files, into ~/.cache/npkterm
python3 tests/suite.py --references     # numpy and Pillow
scripts/ci.sh                           # every gate
```

It needs Linux on x86-64, LLVM 20.1.8, a C compiler, Node.js, Python 3.14, `Xvfb` and `xdotool`, and [Nitpick](https://github.com/alternative-intelligence-cp/nitpick) and the repositories of the npkgui stack next to this one, at the commits in [`.github/ci/pins.env`](.github/ci/pins.env). The proofs need
NIKOS; without it `NPKTERM_ALLOW_NO_NIKOS=1` leaves them out.

| | |
| :--- | :--- |
| `src/api` | The file to import |
| `src/parser` | Bytes into text, controls and sequences; what may be pasted |
| `src/term` | The terminal itself: cells, lines, what sequences mean, selection, search, links |
| `src/protocols` | Keys, the mouse and pictures |
| `src/pty` | A program at the other end |
| `src/widget` | What is seen: cells, letters, the pane |
| `src/app`, `src/bin` | The program `npkterm`, and `npkterm-ptyexec` |
| `assets` | Words in other languages, and the entry in a desktop's menu |
| [Blueprint](research/NPKTERM-MASTER-BLUEPRINT.md) | The design, the interfaces that others rely on, the work packages and their acceptance tests |
| [Milestones](roadmap/MILESTONES.md) | Where it stands, and what was measured |

## License

Apache-2.0. See [LICENSE](LICENSE).

# What was measured

The numbers behind the gates of the [blueprint](../research/NPKTERM-MASTER-BLUEPRINT.md), section 6, on 2027-01-02, with xterm.js 6.0.0, Unicode 18 and the terminfo of ncurses 6.6 on Linux 7.0. Each is asserted by the test that is named; `tests/check_npkterm_plan.py` compares the list of gates with the
blueprint. Every test runs what was compiled with `-O0` and with `-O2`.

| Gate | Result | Test |
| :--- | :--- | :--- |
| `AT-TRM-01` | Everything compiles with `--extra-picky=no-wildx`, and nothing works with floating point | all, `check_npkterm_plan.py` |
| `AT-TRM-02` | Arguments, variables, folders, sizes, codes and signals of real programs; forty at once | `trm02_pty.py`: `starts`, `ends` |
| `AT-TRM-03` | 499 MiB/s are read, and 88 MiB/s with everything that they do, where the limits are 500 and 100: with a load of 50 on 16 processors, which is why half of them is asked for there. 52 MiB/s through a pseudoterminal into the cells | `trm13_speed.py`, `trm02_pty.py`: `speed` |
| `AT-TRM-04` | 20,698,356 bytes of nonsense look the same however they're cut, and 6,621 texts with what isn't UTF-8 are as the standard has them | `trm05_parser.py` |
| `AT-TRM-05` | 208 pastes and drops stay between their marks, whatever is in them | `trm22_window.py` |
| `AT-TRM-06` | 36 questions, each with its answer, and none that has anything of what was written | `trm05_parser.py` |
| `AT-TRM-07` | A character that is repeated 99,999,999,999 times fills the screen once; a frame that never ends is shown after 100 ms | `trm05_parser.py`, `trm10_xterm.py`, `trm22_window.py` |
| `AT-TRM-08` | 39,971 of 40,000 random sessions look the same in xterm.js 6.0; the other 29 have ended xterm.js | `trm10_xterm.py` |
| `AT-TRM-09` | All 630 lines of `GraphemeBreakTest`, 148 texts, and 20,103 characters by themselves | `trm11_widths.py` |
| `AT-TRM-10` | 20,000 sessions with random sizes, next to a model | `trm12_reflow.py`, `trm28_chosen.py` |
| `AT-TRM-11` | 102,048 lines of a compiler are 6.9 MiB. Any place is there after 0.82 ms at most, and a word is found 44 times in 41 ms | `trm13_speed.py` |
| `AT-TRM-12` | 152 keys of terminfo, 224 with modifiers, 59 of Kitty's protocol, 101 steps with the mouse, and 400,000 keys made up at random that are read back | `trm16_keys.py` |
| `AT-TRM-13` | Each way to lie about a picture is refused before there is memory for it; pictures stay with their text in 10,000 random sessions, and as many of nonsense do no harm | `trm17_pictures.py` |
| `AT-TRM-14` | Of 40 files three call the system, and none knows a network. Commands, what they have said, and their codes | `check_syscalls.sh`, `trm28_chosen.py`, `trm12_reflow.py` |
| `AT-TRM-15` | 474 cells lead where they should, and so do 20,000 random lines, as a model with regular expressions has them | `trm19_links.py`, `trm22_window.py` |
| `AT-TRM-16` | 494 characters in cells of 156 sizes, where lines meet to the pixel | `trm20_boxes.py` |
| `AT-TRM-17` | A letter draws 1,900 of 1,117,152 pixels again, and a cursor that blinks its own; 0.13 ms to describe the window, 0.06 ms to write down what to draw | `trm21_frames.py` |
| `AT-TRM-18`, `AT-TRM-19` | Choosing, the clipboard, the middle button, input methods, files that are dropped, the search bar, the menu, and what a screen reader is told | `trm22_window.py` |
| `AT-TRM-20` | The program itself in a window of Xvfb: shells, tabs, windows, closing, settings, options, an installed one in German, letters that only the system's fonts have, and a graphics driver that is killed while numbers are printed | `trm23_app.py` |
| `AT-TRM-21` | NIKOS: six harnesses `SAFE`, and the seed | `trm24_proofs.py`, `scripts/verify_seed.sh` |
| `AT-TRM-22` | All of it on machines of GitHub but the proofs. The program of the README runs its command again and again | `trm26_readme.py`, `.github/workflows/ci.yml` |
| `AT-TRM-23` | A session of its own, signals as they usually are, no files of others; `sudo` works; Ctrl+C and another size reach who is in front | `trm02_pty.py`, `trm23_app.py` |
| `AT-TRM-24` | 10,000 random sessions in which cells, words, lines, blocks and what a command has said are chosen and searched, next to a model | `trm28_chosen.py` |

## Found on the way

In `npkgui`, which are repaired there:

- A program only ever had the fonts that come with the toolkit: those of the system were looked for by the tests alone.
- A window that had asked whether it may close closed all the same when the question was a dialog of the toolkit.
- Nobody asked the desktop which font it has for terminals, and when the fonts changed, texts kept the room that they had had.
- A program couldn't ask for another size of its window, and a key couldn't say what it is without modifiers, nor which locks are on.

And in the terminal itself, its own tests have found these:

- What was typed before the shell had put its terminal into the right mode was lost.
- `clone_exec` of Nitpick's runtime takes away for good the right to become somebody else, so that `sudo` failed. The terminal makes its own copy of itself now.
- Another terminal began in no folder at all when the program in front had just ended, or belonged to somebody else.
- `--size` was only right for the usual size.
- A program that couldn't be run was a window that closed at once. It is said on the console now, with the code 127, before there is a window.

## Milestones

All 28 work packages are there. `npkforge` runs its programs in this pane.

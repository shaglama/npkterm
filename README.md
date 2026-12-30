# npkterm

A terminal emulator for the [npkgui](https://github.com/shaglama/npkgui) stack, in [Nitpick](https://github.com/alternative-intelligence-cp/nitpick), without C libraries. It will be a terminal as a widget for other programs, and as an application of its own.

**Planned.** Nothing here can be used yet. The [execution order](https://github.com/shaglama/npkgui/blob/main/roadmap/EXECUTION-ORDER.md) shows what comes before it.

## What it will do

- A parser for escape sequences that treats the output of programs as untrusted: nothing that arrives can type, paste or open anything by itself.
- Unicode with grapheme clusters and wide characters, and pictures through the Kitty protocol.
- Scrollback, reflow, search, and marks for shell prompts.
- Drawing only of the rows that have changed.

It is a widget of [npkgui](https://github.com/shaglama/npkgui), and [npkforge](https://github.com/shaglama/npkforge) uses it for builds and shells.

## What's here

| | |
|---|---|
| [Blueprint](research/NPKTERM-MASTER-BLUEPRINT.md) | The design, the interfaces that others rely on, the work packages and their acceptance tests |
| [Phase 0](roadmap/PHASE0-CHECKLIST.md) | Where to begin |
| `src/seed` | Small programs that pin down the riskiest arithmetic of the plan |

`scripts/verify_seed.sh` builds the seed with `npkc`, runs it at `-O0` and `-O2`, and has NIKOS check it where that is installed. It
needs Linux on x86-64 and LLVM 20.1.8.

## License

Apache-2.0. See [LICENSE](LICENSE).

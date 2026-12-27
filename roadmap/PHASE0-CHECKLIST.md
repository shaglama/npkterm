Model: Neon
Date: 2026-12-27

# `shaglama/npkterm` Phase-0 Bootstrap Checklist

- **Upstream Repository**: `https://github.com/shaglama/npkterm` (skeleton commit `35ef4e31a1e71df5e192f5c39d3d21c60255e157`)
- **Ecosystem Build Tier**: `Tier 3` (Linux-only)
- **Scope**: `26` Work Packages | `11` Frozen Interface Ports | `22` Acceptance Gates

## Included Blueprints
- `research/NPKTERM-MASTER-BLUEPRINT.md`

## Phase-0 Seeds

Each seed compiles with `npkc --extra-picky=no-wildx`, links and exits `0` at `-O0` and `-O2`. A NIKOS pass covers the calls the seed's harness makes with its fixed arguments; it does not cover every input or Nitpick's own traps (`IntOverflow`, `ShiftRange`, ...). See the header of `scripts/verify_seed.sh`.

- `src/seed/npkterm_seed.npk`: NIKOS `0` errors, `0` warnings (`51` checks: `45` `Ok`, `6` `Unreachable`)

## Quick Verification Command
```bash
./scripts/verify_seed.sh                  # skips NIKOS, out loud, when it is not installed
./scripts/verify_seed.sh --require-nikos  # CI and before landing
```

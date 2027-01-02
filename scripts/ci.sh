#!/usr/bin/env bash
# scripts/ci.sh [--part K/N]
#
# Every gate of npkterm: the tests, the proofs, the Phase-0 seed and the proof gate. What a test checks is written at its top. --part 2/3 runs every third step, beginning with the second: several machines share the work.
#
# The other libraries have to be checked out next to this repository. NIKOS is needed too: where it is not installed, as on hosted runners, NPKTERM_ALLOW_NO_NIKOS=1 leaves the proofs out and says so; everything else runs.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

part=1 parts=1
if (( $# > 0 )); then
    [[ $# == 2 && "$1" == --part && "$2" =~ ^([1-9])/([1-9])$ ]] && (( BASH_REMATCH[1] <= BASH_REMATCH[2] )) || {
        echo "usage: scripts/ci.sh [--part K/N]" >&2
        exit 2
    }
    part="${BASH_REMATCH[1]}" parts="${BASH_REMATCH[2]}"
fi

for sibling in alternative-intelligence-cp/nitpick shaglama/npk{compress,img,text-bidi,text-shape,svg,vulkan,render-fb,render-gpu,shader,render-scene,bus,audio,gui,test-ui}; do
    [[ -d "../${sibling#*/}" ]] || {
        echo "[ci] FAIL: ../${sibling#*/} is missing: git clone https://github.com/$sibling next to this repository" >&2
        exit 1
    }
done

has_nikos=0
if command -v "${IKOS_PP:-ikos-pp}" >/dev/null 2>&1 && command -v "${IKOS_ANALYZER:-ikos-analyzer}" >/dev/null 2>&1; then
    has_nikos=1
elif [[ "${NPKTERM_ALLOW_NO_NIKOS:-0}" != "1" ]]; then
    echo "[ci] FAIL: ikos-pp / ikos-analyzer not found (set NPKTERM_ALLOW_NO_NIKOS=1 to do without the proofs)" >&2
    exit 1
fi

count=0 ran=0
step() { # label, command...
    count=$((count + 1))
    (( (count - 1) % parts == part - 1 )) || return 0
    echo "=== [$count] $1 ==="
    shift
    "$@"
    ran=$((ran + 1))
}

# What takes long stands first, so that each part has some of it, and the two that share a program are four apart
step "WP-TRM-08..10, 25 random sessions next to xterm.js (AT-TRM-07, 08)" python3 -B tests/trm10_xterm.py
step "WP-TRM-21 what is drawn again (AT-TRM-17)" python3 -B tests/trm21_frames.py
step "WP-TRM-23 the program in a window of its own (AT-TRM-20, 23)" python3 -B tests/trm23_app.py
step "WP-TRM-26 the README and its program (AT-TRM-22)" python3 -B tests/trm26_readme.py
step "WP-TRM-05..08, 25 bytes made up at random, and questions (AT-TRM-04, 06, 07)" python3 -B tests/trm05_parser.py
step "WP-TRM-07, 22 what somebody does with a pane (AT-TRM-05, 07, 15, 18, 19)" python3 -B tests/trm22_window.py
step "WP-TRM-02..04, 27 programs in a pseudoterminal (AT-TRM-02, 03, 23)" python3 -B tests/trm02_pty.py
step "WP-TRM-24 proofs, and no floating point (AT-TRM-01, 21)" python3 -B tests/trm24_proofs.py
step "WP-TRM-11 widths and clusters (AT-TRM-09)" python3 -B tests/trm11_widths.py
step "WP-TRM-13, 14 how fast, and how small (AT-TRM-03, 11)" python3 -B tests/trm13_speed.py
step "WP-TRM-12 windows that change their size (AT-TRM-10, 14)" python3 -B tests/trm12_reflow.py
step "WP-TRM-15, 16 keys and the mouse (AT-TRM-12)" python3 -B tests/trm16_keys.py
step "WP-TRM-17 pictures (AT-TRM-13)" python3 -B tests/trm17_pictures.py
step "WP-TRM-20 characters that are drawn (AT-TRM-16)" python3 -B tests/trm20_boxes.py
step "WP-TRM-18, 19 links and places in files (AT-TRM-14, 15)" python3 -B tests/trm19_links.py
step "WP-TRM-14, 18, 28 selection and search (AT-TRM-10, 14, 24)" python3 -B tests/trm28_chosen.py
step "who calls the system, and who knows a network (AT-TRM-14)" scripts/check_syscalls.sh
step "the words of other languages" python3 -B ../npkgui/tools/make_words.py --of . --check
step "the blueprint and the code agree (AT-TRM-01)" python3 -B tests/check_npkterm_plan.py
if (( has_nikos )); then
    step "Phase-0 seed (AT-TRM-01, 21)" bash scripts/verify_seed.sh --require-nikos
    step "the proof gate finds planted faults" python3 -B tests/nikos_gate.py
else
    step "Phase-0 seed, without NIKOS (AT-TRM-01)" bash scripts/verify_seed.sh
fi

echo "[ci] $ran of $count steps passed (part $part/$parts)$( (( has_nikos )) || echo ', without the proofs')"

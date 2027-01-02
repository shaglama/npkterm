#!/usr/bin/env bash
# scripts/check_syscalls.sh
#
# What a program in the terminal writes may make the terminal do nothing but show something: so no part of src calls the system but those that start programs, and none of these has anything to do with a network, either by itself or through a part of another repository that has.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
may='src/pty/pty_session\.npk|src/bin/npkterm(_ptyexec)?\.npk'
# socket to getsockopt, accept4, recvmmsg, sendmmsg, and io_uring, with which one could do the same
network='(4[1-9]|5[0-5]|288|299|307|42[5-7])i64\b'
found=0 files=0
while IFS= read -r -d '' file; do
    files=$((files + 1))
    code="$(sed 's#//.*##' "$file")"
    if ! [[ "$file" =~ ^($may)$ ]] && grep -nE '\bsys\(|\b(clone_exec|extern)\b' <<< "$code" >&2; then echo "[syscalls] $file calls the system" >&2; found=1; fi
    if grep -nE "SYS_\w+ = $network|\bsys\($network" <<< "$code" >&2; then echo "[syscalls] $file knows a network" >&2; found=1; fi
    # The bus and its sockets belong to the toolkit, which is asked by wishes
    if grep -nE '^(pub )?use "[^"]*(npkbus|npkaudio|socket_line|x11_|wayland_)' <<< "$code" >&2; then echo "[syscalls] $file uses what has sockets" >&2; found=1; fi
done < <(find src -name '*.npk' -not -path 'src/seed/*' -print0 | sort -z)
(( files > 0 && ! found )) || { echo "[syscalls] FAIL" >&2; exit 1; }
echo "[syscalls] of $files files only three call the system, and none knows a network"

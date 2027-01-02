#!/usr/bin/env bash
# scripts/install.sh [PREFIX]
#
# Builds the terminal and puts it into PREFIX, ~/.local where nobody says anything else: bin/npkterm, with everything that it needs in lib/npkterm, and its entry in the menus of a desktop.
# NPKTERM_BUILT=FOLDER takes npkterm.O2 and npkterm_ptyexec.O2 from there instead of building them. Without a C compiler the driver for Vulkan is left out, and the processor draws.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
prefix="${1:-$HOME/.local}"
[[ "$prefix" == /* ]] || { echo "error: $prefix isn't a path that begins with /" >&2; exit 2; }
built="${NPKTERM_BUILT:-}"
if [[ -z "$built" ]]; then
    built="$(mktemp -d)"
    trap 'rm -rf "$built"' EXIT
    scripts/build.sh -o "$built" src/bin/npkterm.npk >/dev/null
    scripts/build.sh -o "$built" src/bin/npkterm_ptyexec.npk >/dev/null
fi
lib="$prefix/lib/npkterm/bin" share="$prefix/lib/npkterm/share/npkgui"
mkdir -p "$lib/npkterm-words" "$share" "$prefix/bin"
# One that runs goes on with its own file: a new one takes the place of the name
put() { install -m "$1" "$2" "$3.new"; mv -f "$3.new" "$3"; }
put 755 "$built/npkterm.O2" "$lib/npkterm"
put 755 "$built/npkterm_ptyexec.O2" "$lib/npkterm-ptyexec"
install -m 644 assets/words/*.mo "$lib/npkterm-words/"
cp -R ../npkgui/assets/{fonts,words,keymaps} "$share/"
if command -v "${CC:-cc}" >/dev/null 2>&1; then
    ../npkvulkan/scripts/build_driver.sh "$lib/npkvk_drv" >/dev/null
else
    echo "no C compiler: the processor will draw"
fi
ln -sfn ../lib/npkterm/bin/npkterm "$prefix/bin/npkterm"
install -D -m 644 assets/desktop/org.npkgui.npkterm.desktop "$prefix/share/applications/org.npkgui.npkterm.desktop"
install -D -m 644 assets/desktop/org.npkgui.npkterm.svg "$prefix/share/icons/hicolor/scalable/apps/org.npkgui.npkterm.svg"
echo "$prefix/bin/npkterm"

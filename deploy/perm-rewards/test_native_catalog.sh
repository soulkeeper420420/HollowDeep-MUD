#!/bin/sh
set -eu
[ "$#" -eq 1 ] || { echo "Usage: $0 /path/to/native-source" >&2; exit 2; }
src=$(cd "$1" && pwd)
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
# The legacy global translation unit contains unrelated command tables.
# Keep its constant tables uninstrumented so section GC can discard those
# tables; the derived-stat executable functions and fixture are instrumented.
"${CC:-cc}" -std=gnu99 -O2 -w ${CFLAGS:-} -ffunction-sections -fdata-sections -I "$src" -c "$src/player.c" -o "$tmp/player.o"
"${CC:-cc}" -std=gnu99 -O2 -w -ffunction-sections -fdata-sections -I "$src" -c "$src/global.c" -o "$tmp/global.o"
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections -I "$src" native_catalog.c test_native_catalog.c "$tmp/player.o" "$tmp/global.o" -Wl,--gc-sections -o "$tmp/test"
"$tmp/test"

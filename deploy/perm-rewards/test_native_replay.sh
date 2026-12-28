#!/bin/sh
set -eu
[ "$#" -eq 1 ] || { echo "Usage: $0 /path/to/native-source" >&2; exit 2; }
src=$(cd "$1" && pwd)
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
for f in files1 files3 player; do
  "${CC:-cc}" -std=gnu99 -O2 -w ${CFLAGS:-} -ffunction-sections -fdata-sections -I "$src" -c "$src/$f.c" -o "$tmp/$f.o"
done
# Legacy global.c tables only; actual executable native functions instrumented.
"${CC:-cc}" -std=gnu99 -O2 -w -ffunction-sections -fdata-sections -I "$src" -c "$src/global.c" -o "$tmp/global.o"
"${CC:-cc}" -D_GNU_SOURCE -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections -I "$src" policy.c native_origin.c native_artifact.c native_catalog.c native_consumables.c native_save.c ../corpse-deity/policy.c test_native_replay.c "$tmp/files1.o" "$tmp/files3.o" "$tmp/player.o" "$tmp/global.o" -Wl,--gc-sections -o "$tmp/test"
"$tmp/test"

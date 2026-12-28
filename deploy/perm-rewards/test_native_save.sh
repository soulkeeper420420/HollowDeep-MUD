#!/bin/sh
set -eu
[ "$#" -eq 1 ] || { echo "Usage: $0 /path/to/native-source" >&2; exit 2; }
src=$(cd "$1" && pwd)
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
# Retain only the real native file/memory serializers used by the test.
for f in files1 files3; do
  "${CC:-cc}" -std=gnu99 -O2 -w ${CFLAGS:-} -ffunction-sections -fdata-sections -I "$src" -c "$src/$f.c" -o "$tmp/$f.o"
done
"${CC:-cc}" -D_GNU_SOURCE -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections -I "$src" native_save.c test_native_save.c "$tmp/files1.o" "$tmp/files3.o" -Wl,--gc-sections -o "$tmp/test"
"$tmp/test"

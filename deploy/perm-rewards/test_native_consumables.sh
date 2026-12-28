#!/bin/sh
set -eu
[ "$#" -eq 1 ] || { echo "Usage: $0 /path/to/native-source" >&2; exit 2; }
src=$(cd "$1" && pwd)
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -I "$src" native_consumables.c test_native_consumables.c -o "$tmp/test"
"$tmp/test"

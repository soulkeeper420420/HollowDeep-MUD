#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then echo "Usage: $0 /path/to/staged-native-source" >&2; exit 2; fi
src=$(cd "$1" && pwd)
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
# Legacy translation units contain old warnings; only the reviewed lookup,
# light predicate and referenced global state are linked to strict fixtures.
for unit in creature player; do
    "${CC:-cc}" -std=gnu99 -O2 -w -Wno-implicit-function-declaration -Wno-int-conversion -Wno-incompatible-pointer-types ${CFLAGS:-} -ffunction-sections -fdata-sections \
      -I "$src" -c "$src/$unit.c" -o "$tmp/$unit.o"
done
# The large original global command/spell tables contain function pointers
# to the entire engine. Do not instrument unrelated static global registries
# (ASan registration would retain them even with gc-sections); the guarded
# lookup, real has_light function, and fixture are still fully instrumented.
"${CC:-cc}" -std=gnu99 -O2 -w -ffunction-sections -fdata-sections \
  -I "$src" -c "$src/global.c" -o "$tmp/global.o"
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -I "$src" test_native.c "$tmp/creature.o" "$tmp/player.o" "$tmp/global.o" \
  -Wl,--gc-sections -o "$tmp/test-target-keywords"
"$tmp/test-target-keywords"

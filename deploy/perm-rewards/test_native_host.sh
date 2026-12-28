#!/bin/sh
set -eu
[ "$#" -eq 1 ] || { echo "Usage: $0 /path/to/native-source" >&2; exit 2; }
src=$(cd "$1" && pwd)
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -DHD_PERM_REWARDS_EXPERIMENTAL -DHD_PERM_REWARD_FIXTURE -I "$src" -I ../../engine/extensions policy.c native_catalog.c native_consumables.c native_save.c native_delivery.c native_host.c test_native_host.c -o "$tmp/test"
"$tmp/test"

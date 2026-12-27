#!/bin/sh
# Portable policy/codec checks, no production or player files.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
for source in test_hdtr4 test_treasure_tiers test_item_policy; do
    "${CC:-cc}" -std=c11 -Wall -Wextra -Werror -O2 "$here/$source.c" -o "$tmp/$source"
    "$tmp/$source"
done

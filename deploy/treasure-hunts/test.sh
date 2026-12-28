#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
for t in test_hunt_checkpoint test_hunt_catalog test_hunt_fence test_hunt_survey; do
  "${CC:-cc}" -std=c11 -O2 -Wall -Wextra -Werror -I "$here/../treasure-transactions" "$here/$t.c" -o "$tmp/$t"
  "$tmp/$t"
done

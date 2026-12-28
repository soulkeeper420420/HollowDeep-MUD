#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
${CC:-cc} -std=c99 -O2 -Wall -Wextra -Werror -pedantic ${CFLAGS:-} finder.c adapter.c test_finder.c -o "$tmp/test-finder"
"$tmp/test-finder"

# Also exercise the independent treasure transaction foundation.
sh ../treasure-transactions/test.sh

# Check repeatable hunts, catalog validation and durable recovery fences.
sh ../treasure-hunts/test.sh

# Portable adventurer provisions simulation (not native activation).
sh ../provisions/test.sh

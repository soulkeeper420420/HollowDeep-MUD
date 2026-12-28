#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
"${CC:-cc}" -std=c99 -O2 -Wall -Wextra -Werror -pedantic ${CFLAGS:-} policy.c test_policy.c -o "$tmp/test"
"$tmp/test"

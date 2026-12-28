#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
"${CC:-cc}" -std=c99 -O2 -Wall -Wextra -Werror -pedantic ${CFLAGS:-} skillmaster.c test_skillmaster.c -o "$tmp/test"
"$tmp/test"
"${CC:-cc}" -std=c99 -O2 -Wall -Wextra -Werror -pedantic ${CFLAGS:-} skillmaster.c session.c test_session.c -o "$tmp/session"
"$tmp/session"

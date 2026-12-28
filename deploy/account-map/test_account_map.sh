#!/bin/sh
set -eu
cd "$(dirname "$0")"
bin="$(mktemp)"
trap 'rm -f "$bin"' EXIT HUP INT TERM
${CC:-cc} -std=c99 -O2 -Wall -Wextra -Werror account_map.c account_session.c test_account_map.c -o "$bin"
"$bin"

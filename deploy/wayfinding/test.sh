#!/bin/sh
set -eu
cd "$(dirname "$0")"
t="$(mktemp -d)"
trap 'rm -rf "$t"' EXIT HUP INT TERM
${CC:-cc} -std=c99 -Wall -Wextra -Werror test_wayfinding.c -o "$t/policy"
"$t/policy"
python3 -m unittest test_integrate.py test_fountain_healer.py

#!/bin/sh
set -eu
cd "$(dirname "$0")"
SRC="$(realpath "${1:-fixture}")"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cat > "$TMP/hd_player_store.h" <<'HEADER'
#include "mstruct.h"
#define HD_STORE_OK 0
#define HD_STORE_UNCERTAIN (-2)
int hd_store_save_live_player(const char *,creature *);
HEADER
cc -std=gnu89 -Wall -Wextra -Wno-unused-function -DHD74_PRIVATE_NATIVE -I"$TMP" -I"$SRC" -I. test_native_maintenance.c native_maintenance.c -o "$TMP/test"
"$TMP/test"
python3 test_integrate.py "$SRC"

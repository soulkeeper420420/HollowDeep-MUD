#!/bin/sh
set -eu
cd "$(dirname "$0")"
bin="$(mktemp)"
trap 'rm -f "$bin"' EXIT HUP INT TERM
${CC:-cc} -std=c99 -O2 -Wall -Wextra -Werror account_map.c account_session.c test_account_map.c -o "$bin"
"$bin"

${CC:-cc} -std=c99 -O2 -Wall -Wextra -Werror account_map.c account_identity.c test_account_identity.c -o "$bin"
"$bin"
if [ "$#" -eq 1 ]; then
    src=$(cd "$1" && pwd)
    ${CC:-cc} -std=gnu99 -Wall -Wextra -Werror -I "$src" -c account_native.c -o "$bin"
    ${CC:-cc} -std=gnu99 -Wall -Wextra -Werror -DHD_WEB_ACCOUNT_PAIRING -I "$src" -I ../website-account -c account_native.c -o "$bin"
fi

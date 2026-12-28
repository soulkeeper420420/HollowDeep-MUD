#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
${CC:-cc} -std=c11 -Wall -Wextra -Werror -pedantic -O2 provisions.c test_provisions.c -o "$tmp/test-provisions"
"$tmp/test-provisions"
${CC:-cc} -std=c11 -Wall -Wextra -Werror -O2 -I ../treasure-transactions provisions.c test_provision_ledger.c -o "$tmp/test-provision-ledger"
"$tmp/test-provision-ledger"
${CC:-cc} -std=c11 -Wall -Wextra -Werror -O2 provisions.c test_profession_ledger.c -o "$tmp/test-profession-ledger"
"$tmp/test-profession-ledger"
${CC:-cc} -std=c11 -Wall -Wextra -Werror -O2 provisions.c test_profession_capacity.c -o "$tmp/test-profession-capacity"
"$tmp/test-profession-capacity"
${CC:-cc} -std=c11 -Wall -Wextra -Werror -O2 -I test-fixtures/profession-capacity -I ../treasure-transactions provisions.c test_native_profession_capacity.c -o "$tmp/test-native-profession-capacity"
"$tmp/test-native-profession-capacity"
${CC:-cc} -std=c11 -Wall -Wextra -Werror -pedantic -O2 provisions.c provision_clock.c test_provision_clock.c -o "$tmp/test-provision-clock"
"$tmp/test-provision-clock"
${CC:-cc} -std=c11 -Wall -Wextra -Werror -pedantic -O2 provisions.c test_provision_items.c -o "$tmp/test-provision-items"
"$tmp/test-provision-items"
python3 test_merchant_stock.py
${CC:-cc} -std=c11 -Wall -Wextra -Werror -pedantic -O2 provisions.c test_wilderness_crafts.c -o "$tmp/test-wilderness-crafts"
"$tmp/test-wilderness-crafts"
python3 test_craft_stock.py

python3 test_trail_food_stock.py

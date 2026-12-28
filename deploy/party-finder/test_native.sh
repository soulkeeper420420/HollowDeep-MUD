#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then echo "Usage: $0 /path/to/staged-native-source" >&2; exit 2; fi
src=$(cd "$1" && pwd)
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -DHOLLOWDEEP_READY_TEST_TIME -I "$src" \
  "$src/native_bridge.c" "$src/finder.c" "$src/adapter.c" test_native_bridge.c -o "$tmp/test-native"
"$tmp/test-native"
# Verify the real transformed staff-loader behavior with no production data.
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -DHOLLOWDEEP_STAFF_TEST_TIME -I "$src" "$src/hollowdeep_staff.c" test_native_staff.c \
  -Wl,--gc-sections -o "$tmp/test-staff"
mkdir "$tmp/world"
(cd "$tmp/world" && "$tmp/test-staff")
# Link the existing housing and clan-hall classifiers, with only unrelated
# engine sections discarded. The synthetic players never use real saves.
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -DHOLLOWDEEP_SPY_TEST_TIME -DHD_CLAN_HALLS -I "$src" \
  "$src/native_spy.c" "$src/hollowdeep_home.c" "$src/hollowdeep_social.c" test_native_spy.c \
  -Wl,--gc-sections -o "$tmp/test-spy"
"$tmp/test-spy"
# Link the real staged identify adapter. Mock only the established chat channels.
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -I "$src" "$src/hollowdeep_game.c" test_native_showid.c -Wl,--gc-sections -o "$tmp/test-showid"
"$tmp/test-showid"
# Real staged skills dispatcher and view; deterministic native timer clock.
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -Dtime=hd_fixture_time -I "$src" "$src/hollowdeep_help.c" test_native_cooldowns.c \
  -Wl,--gc-sections -o "$tmp/test-cooldowns"
"$tmp/test-cooldowns"
# Link the real staged compare handler; no equip or mutation helpers needed.
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -I "$src" "$src/hollowdeep_game.c" test_native_compare.c -Wl,--gc-sections -o "$tmp/test-compare"
"$tmp/test-compare"
# Real staged huntguide renderer with synthetic current room and exit flags.
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -I "$src" "$src/hollowdeep_help.c" test_native_huntguide.c -Wl,--gc-sections -o "$tmp/test-huntguide"
"$tmp/test-huntguide"
# Real staged onboarding renderer, using only personal synthetic state.
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -I "$src" "$src/hollowdeep_help.c" test_native_firststeps.c -Wl,--gc-sections -o "$tmp/test-firststeps"
"$tmp/test-firststeps"
# Compare the personal native quota view to actual dec_daily on a disposable copy.
# The legacy translation unit has original compiler warnings; only its
# dec_daily section is retained in the test executable.
"${CC:-cc}" -std=gnu99 -O2 -w ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -Dtime=hd_fixture_time -I "$src" -c "$src/misc.c" -o "$tmp/daily-misc.o"
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -Dtime=hd_fixture_time -I "$src" "$src/hollowdeep_help.c" test_native_daily.c "$tmp/daily-misc.o" \
  -Wl,--gc-sections -o "$tmp/test-daily"
"$tmp/test-daily"
# Actual native skills dispatcher, read-only proposed lessons.
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -I "$src" "$src/hollowdeep_help.c" test_native_skillmaster.c -Wl,--gc-sections -o "$tmp/test-skillmaster"
"$tmp/test-skillmaster"

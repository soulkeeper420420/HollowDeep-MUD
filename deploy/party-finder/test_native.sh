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
"${CC:-cc}" -std=gnu99 -O2 -w ${CFLAGS:-} -ffunction-sections -fdata-sections -I "$src" -c "$src/player.c" -o "$tmp/prof-player.o"
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -ffunction-sections -fdata-sections \
  -I "$src" "$src/hollowdeep_help.c" test_native_proficiencies.c "$tmp/prof-player.o" -Wl,--gc-sections -o "$tmp/test-proficiencies"
"$tmp/test-proficiencies"
# Exercise the documented Void reader/curve extension as a second isolated
# source variant. No private files or player saves are involved.
mkdir "$tmp/void"
python3 - "$src" "$tmp/void" "$(dirname "$PWD")/voidrealm-realm.inc" <<'PY'
import sys
from pathlib import Path
source, out, inc = map(Path, sys.argv[1:])
def once(text, old, new):
    assert text.count(old)==1, old
    return text.replace(old,new,1)
for n in ("mstruct.h","hollowdeep_help.c"):
    (out/n).write_bytes((source/n).read_bytes())
text=(source/"mtype.h").read_text(encoding="latin-1")
(out/"mtype.h").write_text(once(text,"#define EARTH ","#define VOID_REALM 5\n#define EARTH "),encoding="latin-1")
text=(source/"player.c").read_text(encoding="latin-1")
text=once(text,"int mprofic(ply_ptr, index)",inc.read_text()+"\nint mprofic(ply_ptr, index)")
text=once(text,"n = ply_ptr->realm[index-1];","if (index == VOID_REALM) n = hd_voidrealm_xp(ply_ptr);\n    else if (index >= EARTH && index <= WATER) n = ply_ptr->realm[index-1];\n    else return 0;")
(out/"player.c").write_text(text,encoding="latin-1")
PY
"${CC:-cc}" -std=gnu99 -O2 -w ${CFLAGS:-} -ffunction-sections -fdata-sections -I "$tmp/void" -I "$src" -c "$tmp/void/player.c" -o "$tmp/void-player.o"
# The fixture lives in this repository and obtains headers from the variant.
"${CC:-cc}" -std=gnu99 -O2 -Wall -Wextra -Werror ${CFLAGS:-} -DHD_PROFICIENCY_VOID -ffunction-sections -fdata-sections \
  -I "$tmp/void" -I "$src" "$tmp/void/hollowdeep_help.c" test_native_proficiencies.c "$tmp/void-player.o" -Wl,--gc-sections -o "$tmp/test-proficiencies-void"
"$tmp/test-proficiencies-void"

#!/bin/sh
# Isolated compile of the real native source; no private save directory is opened.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT INT TERM
tar xOf "$root/private/workshop-files/hollowdeep-server-kit.tar.gz" hollowdeep-server-kit/Mordor_3.00.tar.gz > "$work/Mordor_3.00.tar.gz"
python "$root/engine/manage.py" prepare --archive "$work/Mordor_3.00.tar.gz" --destination "$work/prepared" --admin Realmkeeper
src="$work/prepared/src_3.00"
python "$root/deploy/account-map/stage_bounty_projection.py" --source "$root/engine/extensions" --output "$work/projection-src"
cc -std=gnu99 -Wall -Wextra -Werror -DHD_CHARACTER_BOUNTIES -ffunction-sections -fdata-sections -I "$work/projection-src" -I "$root/engine/extensions" -I "$src" -c "$work/projection-src/hollowdeep_bounty.c" -o "$work/bounty.o"
cc -std=gnu99 -Wall -Wextra -Werror -DHD_CHARACTER_BOUNTIES -Wl,--gc-sections -I "$work/projection-src" -I "$root/engine/extensions" -I "$src" "$root/deploy/account-map/test_native_bounty_projection.c" "$work/bounty.o" -o "$work/projection"
"$work/projection"
cc -std=gnu99 -Wall -Wextra -Werror -DHD_CHARACTER_BOUNTIES -ffunction-sections -fdata-sections -Wl,--gc-sections -I "$work/projection-src" -I "$root/engine/extensions" -I "$src" "$root/deploy/account-map/test_native_factions.c" -o "$work/factions"
"$work/factions"
for flags in '-DHD_CHARACTER_PROFILE -DHD_CHARACTER_BOUNTIES' '-DHD_CHARACTER_PROFILE -DHD_CHARACTER_BOUNTIES -DHD_CHARACTER_PROFILE_VOID' '-DHD_CHARACTER_PROFILE' '-DHD_CHARACTER_PROFILE -DHD_CHARACTER_BOUNTIES -DHD_CHARACTER_PROFILE_VOID -DHD_CHARACTER_SURVIVAL -DHD_CHARACTER_PROFESSIONS'; do
    # Intentional word splitting: fixed flags only.
    cc -std=gnu99 -Wall -Wextra -Werror $flags -DHD_WEB_ACCOUNT_PAIRING -I "$work/projection-src" -I "$root/engine/extensions" -I "$src" -I "$root/deploy/website-account" -I "$root/deploy/provisions" -I "$root/deploy/provisions/native" -c "$root/deploy/account-map/account_native.c" -o "$work/adapter.o"
done
echo 'NATIVE_BOUNTY_PROFILE_PROJECTION_OK'

#!/bin/sh
set -eu
cd "$(dirname "$0")"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT HUP INT TERM
python3 -B -c 'import stage_native; print(stage_native.native_code())' > "$d/guide_generated.inc"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$d" test_help_guide.c -o "$d/help"
"$d/help"
python3 -B - <<'PY'
import stage_site
a=stage_site.ANCHOR
assert stage_site.LINK in stage_site.stage(a)
for b in (b'',a+a,a+stage_site.LINK):
    try:stage_site.stage(b)
    except ValueError:pass
    else:raise AssertionError("site drift not rejected")
print("FIELD_GUIDE_SITE_ANCHOR_GUARD_OK")
PY
if [ -f ../../engine/extensions/hollowdeep_help.c ]; then
  python3 -B stage_native.py --source ../../engine/extensions/hollowdeep_help.c --sha "$(sha256sum ../../engine/extensions/hollowdeep_help.c | cut -d' ' -f1)" --out "$d/help.c"
elif [ -f ../../baseline/hollowdeep_help.c ]; then
  python3 -B stage_native.py --source ../../baseline/hollowdeep_help.c --sha "$(sha256sum ../../baseline/hollowdeep_help.c | cut -d' ' -f1)" --out "$d/help.c"
fi
if command -v php >/dev/null; then php -l field-guide.php; php -l field-guide-search.php; php test_site.php; fi

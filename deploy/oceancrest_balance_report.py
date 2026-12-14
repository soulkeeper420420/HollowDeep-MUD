"""Validate a complete class-by-encounter run before presenting outcomes."""
import argparse
import json
import math
from pathlib import Path
import re
from oceancrest_balance import CLASSES, FOES, trail


def validate(records, binary, manifest):
    expected = {(c, f) for c in CLASSES for f in FOES}
    if not all(re.fullmatch("[0-9a-f]{64}", pin) for pin in (binary, manifest)):
        raise ValueError("Invalid input pin")
    rewards = {m["key"]: m["xp"] for m in trail.stage.load_plan()[1]}
    results = {}
    for row in records:
        key = row["profession"], row["foe"]
        if key not in expected or key in results:
            raise ValueError("Unexpected or duplicate matchup")
        if row["binary"] != binary or row["manifest"] != manifest:
            raise ValueError("Mixed native or world revisions")
        if not math.isfinite(row["seconds"]) or row["seconds"] < 0 or row["start_hp"] <= 0:
            raise ValueError("Invalid trial measurements")
        if row["outcome"] == "win":
            if not 0 < row["end_hp"] <= row["start_hp"] or row["xp"] != rewards[FOES[key[1]][0]]:
                raise ValueError("Inconsistent saved victory")
        elif row["outcome"] != "death" or "xp" in row or "end_hp" in row:
            raise ValueError("Unconfirmed outcome")
        results[key] = row
    if results.keys() != expected:
        raise ValueError("Incomplete set of trials")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("manifest")
    parser.add_argument("binary")
    args = parser.parse_args()
    results = validate((json.loads(p.read_text()) for p in args.directory.glob("*/result.json")),
                       args.binary, args.manifest)
    for c in CLASSES:
        print(c, *(f"{r['outcome']} {r.get('end_hp', 0)}/{r['start_hp']} {r['seconds']}s"
                   for r in (results[c, foe] for foe in FOES)))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Exercise identify and game log with native structures and isolated storage."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", type=Path, required=True)
parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
args = parser.parse_args()
engine = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="hollowdeep-game-test-") as temp:
    binary = Path(temp) / "game-test"
    subprocess.run([args.cc, "-std=gnu99", "-Wall", "-Wextra", "-Werror",
                    "-I", str(args.source.resolve()), "-I", str(engine / "extensions"),
                    str(engine / "tests/game_commands_test.c"),
                    *(str(engine / "extensions" / name) for name in ("hollowdeep_game.c", "hollowdeep_staff.c")),
                    "-o", str(binary)], check=True)
    subprocess.run([str(binary), temp], check=True, timeout=20)

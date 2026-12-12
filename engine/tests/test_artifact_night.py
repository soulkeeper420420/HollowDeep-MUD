#!/usr/bin/env python3
"""Exercise Artifact Night against native types and a temporary realm ledger."""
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
with tempfile.TemporaryDirectory(prefix="hollowdeep-artifact-") as temporary:
    executable = Path(temporary) / "artifact-test"
    subprocess.run([args.cc, "-std=gnu89", "-Wall", "-Wextra", "-Werror", "-DHD_ARTIFACT_TEST_TIME",
                    "-I", str(args.source), "-I", str(engine / "extensions"),
                    str(engine / "tests/artifact_night_test.c"),
                    str(engine / "extensions/hollowdeep_artifact.c"), "-o", str(executable)], check=True)
    subprocess.run([str(executable), temporary], check=True, timeout=15)

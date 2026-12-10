#!/usr/bin/env python3
"""Test portable home framing and optional exact native HDTR3 compatibility.

The optional native inputs stay in a private temporary directory. No player
files, production directories, or native source files are modified.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--native-source", type=Path,
                    help="Reviewed private native receipt source, for legacy-byte comparison")
parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
parser.add_argument("--runner")
parser.add_argument("--player-store", type=Path)
parser.add_argument("--snapshot-header", type=Path)
parser.add_argument("--compressor", type=Path)
parser.add_argument("--sanitize", action="store_true")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("home_codec", root / "home_codec.py")
codec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(codec)

# No weakened pin mode exists. Unknown, truncated and already-patched sources
# must all stop before any transformation output can be used.
for patcher in (codec.patch_header, codec.patch_codec, codec.patch_player_capacity,
                codec.patch_snapshot_capacity, codec.patch_compressor_capacity):
    for bad in (b"", b"unreviewed source\n", b"HDTR3\n"):
        try:
            patcher(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("Native codec transformation accepted unreviewed source")

if bool(args.player_store) != bool(args.snapshot_header):
    parser.error("Supply both --player-store and --snapshot-header for capacity verification")
if args.player_store:
    for path, patcher in ((args.player_store, codec.patch_player_capacity),
                          (args.snapshot_header, codec.patch_snapshot_capacity)):
        if path.is_symlink() or not path.is_file():
            parser.error("Expected a regular capacity source file")
        original = path.read_bytes()
        transformed = patcher(original)
        assert transformed != original
        for bad in (original + b"\n", original[:-1], transformed):
            try:
                patcher(bad)
            except ValueError:
                pass
            else:
                raise AssertionError("Capacity source pin accepted drift or reapplication")
    print("Exact native raw/compressed capacity transformations passed.")
if args.compressor and not args.native_source:
    parser.error("--compressor requires --native-source for the native headers")

flags = ["-std=gnu99", "-Wall", "-Wextra", "-Werror", "-O2",
         "-I", str(root / "extensions")]
if args.sanitize:
    flags += ["-g", "-O1", "-fsanitize=address,undefined", "-fno-omit-frame-pointer"]

with tempfile.TemporaryDirectory(prefix="hollowdeep-home-record-") as temporary:
    work = Path(temporary)
    executable = work / "home-record-test"
    sources = [str(root / "tests/home_record_test.c"), str(root / "extensions/hd_home_record.c")]
    subprocess.run([args.cc, *flags, *sources, "-o", str(executable)], check=True)
    invocation = ([args.runner] if args.runner else []) + [str(executable)]
    subprocess.run(invocation, check=True, timeout=30)

    if args.native_source:
        original = {}
        for name in ("treasure_receipt.h", "treasure_receipt.c", "hd_pet_roster.h"):
            path = args.native_source / name
            if path.is_symlink() or not path.is_file():
                parser.error(f"Expected a regular native input: {name}")
            original[name] = path.read_bytes()
        transformed = {"treasure_receipt.h": codec.patch_header(original["treasure_receipt.h"]),
                       "treasure_receipt.c": codec.patch_codec(original["treasure_receipt.c"])}
        for name, data in transformed.items():
            (work / name).write_bytes(data)
        (work / "hd_pet_roster.h").write_bytes(original["hd_pet_roster.h"])
        (work / "legacy_codec.c").write_bytes(original["treasure_receipt.c"])
        for name, patcher in (("treasure_receipt.h", codec.patch_header),
                              ("treasure_receipt.c", codec.patch_codec)):
            for bad in (original[name] + b"\n", original[name][:-1], transformed[name]):
                try:
                    patcher(bad)
                except ValueError:
                    pass
                else:
                    raise AssertionError("Native source pin failed to reject drift/reapplication")
        renamed = ["-D" + name + "=legacy_" + name for name in
                   ("hd_receipt_encode", "hd_receipt_decode", "hd_receipt_add", "hd_receipt_lookup")]
        native_flags = [*flags, "-I", str(work)]
        subprocess.run([args.cc, *native_flags, *renamed, "-c", str(work / "legacy_codec.c"),
                        "-o", str(work / "legacy_codec.o")], check=True)
        executable = work / "home-receipt-test"
        subprocess.run([args.cc, *native_flags, "-DHD_HOME_TEST_RECEIPTS", *sources,
                        str(work / "treasure_receipt.c"), str(work / "legacy_codec.o"),
                        "-o", str(executable)], check=True)
        invocation = ([args.runner] if args.runner else []) + [str(executable)]
        subprocess.run(invocation, check=True, timeout=30)
        print("Exact native codec pins, legacy byte identity, and HDTR3 framing passed.")
    if args.compressor:
        original = args.compressor.read_bytes()
        transformed = codec.patch_compressor_capacity(original)
        for bad in (original + b"\n", original[:-1], transformed):
            try:
                codec.patch_compressor_capacity(bad)
            except ValueError:
                pass
            else:
                raise AssertionError("Compressor pin accepted drift or reapplication")
        (work / "compress.c").write_bytes(transformed)
        for name in ("mstruct.h", "mtype.h"):
            (work / name).write_bytes((args.native_source / name).read_bytes())
        (work / "mextern.h").write_text("/* Compressor has no external engine dependencies. */\n")
        # The original native source is K&R C; keep diagnostics while allowing
        # its established declarations. New home code remains built with Werror.
        old_flags = [value for value in flags if value != "-Werror"]
        subprocess.run([args.cc, *old_flags, "-Wno-parentheses", "-Wno-unused-parameter",
                        "-Wno-unused-variable", "-DCOMPRESS", "-I", str(work),
                        "-c", str(work / "compress.c"), "-o", str(work / "compress.o")], check=True)
        executable = work / "home-compression-test"
        subprocess.run([args.cc, *flags, str(root / "tests/home_compression_test.c"),
                        str(work / "compress.o"), "-o", str(executable)], check=True)
        invocation = ([args.runner] if args.runner else []) + [str(executable)]
        subprocess.run(invocation, check=True, timeout=30)

#!/usr/bin/env python3
"""Add home-aware receipt framing to the reviewed private native codec.

This module transforms only the exact reviewed header and codec bytes. It does
not read or rewrite player saves. Existing home-free snapshots keep their exact
HDTR1/2 encoding. HDTR3 adds separately bounded pet-roster and home sections.
Deploy the compatible reader before enabling any home writer: older binaries
cannot read a save containing HDTR3.
"""
import argparse
import hashlib
import json
from pathlib import Path


HEADER_SHA256 = "d082573d0ff68f74ee5eea097ed0d234af881743c5e8b99a3168bcfd99cae7f9"
CODEC_SHA256 = "05ff115318358d648625e1a581e95aeb723b4c149d2736aec325505485c5ee83"
PLAYER_STORE_SHA256 = "5b74f2256a897e5d33d20b03668f18023cdbe86edcfeab186127aec8380716ff"
SNAPSHOT_HEADER_SHA256 = "6762d2f547d11e427defa2fb170fab147019448d65fae549db2b1432bb5201e2"
COMPRESSOR_SHA256 = "b906eb9ae5e4319fde4693142d0189c4b8e47985eb7357d3042774dfe12dd9b9"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require_pin(data, expected, name):
    if digest(data) != expected:
        raise ValueError(f"The complete native {name} differs from its reviewed pin.")


def replace_once(data, before, after, label):
    if data.count(before) != 1:
        raise ValueError(f"The reviewed native codec boundary changed: {label}.")
    return data.replace(before, after, 1)


def patch_header(data):
    require_pin(data, HEADER_SHA256, "receipt header")
    data = replace_once(data, b'#include "hd_pet_roster.h"\n',
                        b'#include "hd_pet_roster.h"\n#include "hd_home_record.h"\n',
                        "record header")
    data = replace_once(
        data,
        b"#define HD_RECEIPT_TRAILER_MAX (6U + HD_RECEIPT_MAX * HD_RECEIPT_ENTRY_BYTES + HD_ROSTER_WIRE_MAX + 4U)\n",
        b"#define HD_RECEIPT_TRAILER_MAX (12U + HD_RECEIPT_MAX * HD_RECEIPT_ENTRY_BYTES + HD_ROSTER_WIRE_MAX + HD_HOME_RECORD_WIRE_MAX + 4U)\n"
        b"#if HD_ROSTER_WIRE_MAX > 65535U\n#error \"HDTR3 roster size exceeds its wire field\"\n#endif\n",
        "bounded trailer capacity")
    data = replace_once(
        data, b"    hd_receipt_entry entries[HD_RECEIPT_MAX];\n",
        b"    hd_receipt_entry entries[HD_RECEIPT_MAX];\n"
        b"    /* Appended fields retain every existing member offset. */\n"
        b"    size_t home_size;\n"
        b"    unsigned char home[HD_HOME_RECORD_WIRE_MAX];\n", "home section")
    data = replace_once(
        data, b"/* Format: [original raw Mordor payload][HDTR1][count:1]\n",
        b"/* Home-aware HDTR3: [HDTR3][count:1][roster_size:2 BE][home_size:4 BE]\n"
        b" * [claim_id:32 digest:64]*count [roster][home][CRC32:4 BE].\n"
        b" * Home-free saves retain the exact prior HDTR1/2 format.\n"
        b" * Format: [original raw Mordor payload][HDTR1][count:1]\n",
        "format documentation")
    return data


def patch_codec(data):
    require_pin(data, CODEC_SHA256, "receipt codec")
    replacements = (
        (b"#define HD_HEADER_BYTES 6U\n",
         b"#define HD_HEADER_BYTES 6U\n#define HD_HOME_HEADER_BYTES 12U\n", "home framing size"),
        (b"    if (!set || set->count > HD_RECEIPT_MAX ||\n"
         b"        set->roster_size > sizeof set->roster) return 0;\n",
         b"    if (!set || set->count > HD_RECEIPT_MAX ||\n"
         b"        set->roster_size > sizeof set->roster ||\n"
         b"        set->home_size > sizeof set->home ||\n"
         b"        (set->home_size && !hd_home_record_wire_valid(set->home, set->home_size))) return 0;\n",
         "home validation"),
        (b"    size_t body, required, off, i;\n",
         b"    size_t body, required, off, i, header;\n", "encode framing variable"),
        (b"    if (set->count == 0 && !set->roster_size) { *total_used = native_used; return 0; }\n"
         b"    body = HD_HEADER_BYTES + HD_RECEIPT_ENTRY_BYTES * set->count + set->roster_size;\n",
         b"    if (set->count == 0 && !set->roster_size && !set->home_size) { *total_used = native_used; return 0; }\n"
         b"    header = set->home_size ? HD_HOME_HEADER_BYTES : HD_HEADER_BYTES;\n"
         b"    body = header + HD_RECEIPT_ENTRY_BYTES * set->count + set->roster_size + set->home_size;\n",
         "encode bounded sections"),
        (b"    if (set->roster_size) raw[off + 4U] = '2';\n"
         b"    raw[off + 5U] = (unsigned char)set->count;\n"
         b"    off += HD_HEADER_BYTES;\n",
         b"    if (set->home_size) {\n"
         b"        raw[off + 4U] = '3';\n"
         b"        raw[off + 6U] = (unsigned char)(set->roster_size >> 8);\n"
         b"        raw[off + 7U] = (unsigned char)set->roster_size;\n"
         b"        hd_store32(raw + off + 8U, (uint32_t)set->home_size);\n"
         b"    } else if (set->roster_size) raw[off + 4U] = '2';\n"
         b"    raw[off + 5U] = (unsigned char)set->count;\n"
         b"    off += header;\n", "encode version and lengths"),
        (b"    off += set->roster_size;\n    crc = hd_crc(raw + native_used, body);\n",
         b"    off += set->roster_size;\n"
         b"    memcpy(raw + off, set->home, set->home_size);\n"
         b"    off += set->home_size;\n"
         b"    crc = hd_crc(raw + native_used, body);\n", "encode home payload"),
        (b"    int has_roster;\n", b"    int has_roster, has_home;\n    size_t header;\n",
         "decode framing variable"),
        (b"    has_roster = raw[native_used + 4U] == '2';\n"
         b"    if (!has_roster && raw[native_used + 4U] != '1') return -1;\n"
         b"    n = raw[native_used + 5U];\n"
         b"    if ((!n && !has_roster) || n > HD_RECEIPT_MAX) return -1;\n"
         b"    expected = HD_HEADER_BYTES + HD_RECEIPT_ENTRY_BYTES * n + HD_CRC_BYTES;\n"
         b"    if (has_roster) {\n",
         b"    has_roster = raw[native_used + 4U] == '2';\n"
         b"    has_home = raw[native_used + 4U] == '3';\n"
         b"    if (!has_roster && !has_home && raw[native_used + 4U] != '1') return -1;\n"
         b"    n = raw[native_used + 5U];\n"
         b"    if ((!n && !has_roster && !has_home) || n > HD_RECEIPT_MAX) return -1;\n"
         b"    header = has_home ? HD_HOME_HEADER_BYTES : HD_HEADER_BYTES;\n"
         b"    if (length < header + HD_CRC_BYTES) return -1;\n"
         b"    expected = header + HD_RECEIPT_ENTRY_BYTES * n + HD_CRC_BYTES;\n"
         b"    if (has_home) {\n"
         b"        parsed.roster_size = ((size_t)raw[native_used + 6U] << 8) |\n"
         b"                             raw[native_used + 7U];\n"
         b"        parsed.home_size = hd_load32(raw + native_used + 8U);\n"
         b"        if (!parsed.home_size || parsed.home_size > sizeof parsed.home ||\n"
         b"                parsed.roster_size > sizeof parsed.roster || expected > length ||\n"
         b"                parsed.roster_size > length - expected ||\n"
         b"                parsed.home_size != length - expected - parsed.roster_size) return -1;\n"
         b"        expected += parsed.roster_size + parsed.home_size;\n"
         b"    } else if (has_roster) {\n", "decode version and lengths"),
        (b"    off = native_used + HD_HEADER_BYTES;\n", b"    off = native_used + header;\n",
         "decode section offset"),
        (b"    memcpy(parsed.roster, raw + off, parsed.roster_size);\n"
         b"    if (!hd_valid(&parsed)) return -1;\n",
         b"    memcpy(parsed.roster, raw + off, parsed.roster_size);\n"
         b"    off += parsed.roster_size;\n"
         b"    memcpy(parsed.home, raw + off, parsed.home_size);\n"
         b"    if (!hd_valid(&parsed)) return -1;\n", "decode home payload"),
    )
    for before, after, label in replacements:
        data = replace_once(data, before, after, label)
    return data


def patch_player_capacity(data):
    require_pin(data, PLAYER_STORE_SHA256, "player store")
    return replace_once(data, b"#define HD_RAW_CAPACITY 100000U\n",
                        b"#define HD_RAW_CAPACITY HD_HOME_PLAYER_RAW_CAPACITY\n",
                        "home-aware raw capacity")


def patch_snapshot_capacity(data):
    require_pin(data, SNAPSHOT_HEADER_SHA256, "atomic snapshot header")
    data = replace_once(data, b"#include <stddef.h>\n",
                        b'#include <stddef.h>\n#include "hd_home_record.h"\n',
                        "shared home-aware capacities")
    return replace_once(data, b"#define HD_PLAYER_COMPRESSED_LIMIT 49999U\n",
                        b"#define HD_PLAYER_COMPRESSED_LIMIT HD_HOME_PLAYER_COMPRESSED_LIMIT\n",
                        "home-aware compressed capacity")


def patch_compressor_capacity(data):
    require_pin(data, COMPRESSOR_SHA256, "bounded compressor")
    data = replace_once(data, b"#include <string.h>\n",
                        b'#include <string.h>\n#include "hd_home_record.h"\n',
                        "shared bounded compression capacities")
    # The legacy hash squares values above 65,535. Signed long overflows on
    # ELF32, and -O2 can miscompile the compressor. Only bits 6..17 of that
    # square reach the wire hash; defined uint32 arithmetic retains those
    # exact bits on both ABIs, including every legacy compressed stream.
    data = replace_once(data, b"\tlong i, j;\n",
                        b"\tuint32_t i, j; /* Defined legacy hash modulo 2^32. */\n",
                        "defined 32-bit compression hash")
    data = replace_once(data, b"in_size > 100000 || cap <= 0",
                        b"(unsigned)in_size > HD_HOME_PLAYER_RAW_CAPACITY || cap <= 0",
                        "compress input boundary")
    return replace_once(data, b"in_size > 49999 || cap <= 0",
                        b"(unsigned)in_size > HD_HOME_PLAYER_COMPRESSED_LIMIT || cap <= 0",
                        "uncompress input boundary")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Directory with the reviewed native receipt files")
    parser.add_argument("output", type=Path, help="New private output directory; never a live source directory")
    parser.add_argument("--with-capacities", action="store_true",
                        help="Also transform the pinned player store and atomic snapshot header")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    output = args.output.resolve()
    if output.exists() or output == source or source in output.parents:
        parser.error("Use a new output directory outside the native source directory")
    originals = {}
    names = ["treasure_receipt.h", "treasure_receipt.c"]
    if args.with_capacities:
        names += ["hd_player_store.c", "atomic_player_snapshot.h", "compress.c"]
    for name in names:
        path = source / name
        if path.is_symlink() or not path.is_file():
            parser.error(f"Expected a regular native source file: {name}")
        originals[name] = path.read_bytes()
    files = {"treasure_receipt.h": patch_header(originals["treasure_receipt.h"]),
             "treasure_receipt.c": patch_codec(originals["treasure_receipt.c"])}
    if args.with_capacities:
        files["hd_player_store.c"] = patch_player_capacity(originals["hd_player_store.c"])
        files["atomic_player_snapshot.h"] = patch_snapshot_capacity(originals["atomic_player_snapshot.h"])
        files["compress.c"] = patch_compressor_capacity(originals["compress.c"])
    output.mkdir(mode=0o700)
    for name, data in files.items():
        path = output / name
        path.write_bytes(data)
        path.chmod(0o600)
    print(json.dumps({name: digest(data) for name, data in files.items()}, sort_keys=True))


if __name__ == "__main__":
    main()

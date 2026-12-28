#!/usr/bin/env python3
"""Test exact source transform and execute actual native display entry points.
The native store is a fixture; no production records or game are accessed.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from stage_status_display import transform, stage, sha
from merchant_stock import SHOP_IDS
from test_trail_food_stock import verify

ROOT=Path(__file__).resolve().parent
SRC=None

class TransformTests(unittest.TestCase):
    def test_real_disposable_shop_records(self):
        rooms=SRC.parent/"rooms"
        for shop in SHOP_IDS:
            a=(rooms/f"r{shop:05d}").read_bytes()
            b=(rooms/f"r{shop+1:05d}").read_bytes()
            with self.subTest(shop=shop):
                count,result=verify(shop,a,b)
                self.assertGreaterEqual(count,9)
                self.assertEqual(len(result),len(b)+11*356)

    def test_original_handlers(self):
        raw=(SRC/"command4.c").read_bytes()
        result=transform(raw)
        self.assertEqual(result.count(b"hd_provision_show(ply_ptr);"),2)
        self.assertEqual(result.count(b'#include "provision_native.h"'),1)
        self.assertEqual(result[result.index(b"void info_2(fd"):],raw[raw.index(b"void info_2(fd"):])
        self.assertIn(b'print(fd, "Proficiencies:\\n");',result)
        self.assertIn(b'F_SET(ply_ptr, PREADI);',result)
    def test_sheet_anchor(self):
        raw=(SRC/"command4.c").read_bytes()
        marker=b'print(fd, "Proficiencies:\\n");'
        self.assertEqual(raw.count(marker),1)
        result=transform(raw.replace(marker,b'hd_sheet_section(fd, "Proficiencies");'))
        self.assertIn(b'hd_provision_show(ply_ptr);\n    F_SET(ply_ptr, PREADI);',result)
    def test_actual_sheet_body_preserved(self):
        raw=(SRC/"command4.c").read_bytes()
        start=raw.index(b'\tprint(fd,\n\t "  Hit Points:')
        end=raw.index(b"F_SET(ply_ptr, PREADI);",start)
        body=(ROOT.parent/"sheet-body.inc").read_bytes()
        result=transform(raw[:start]+body+raw[end:])
        self.assertEqual(result.count(body),1)
        self.assertEqual(result.count(b"hd_provision_show(ply_ptr);"),2)
        self.assertIn(b"hd_provision_show(ply_ptr);\n    F_SET(ply_ptr, PREADI);",result)
    def test_fail_closed(self):
        raw=(SRC/"command4.c").read_bytes()
        for value in (transform(raw),raw.replace(b'print(fd, "Proficiencies:\\n");',b'/* omitted */'),raw.replace(b'Gold Pieces',b'Coins'),raw.replace(b'F_SET(ply_ptr, PREADI);',b'/* omitted */')):
            with self.assertRaises(ValueError):transform(value)
    def test_checksum_and_no_input_modification(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            p=d/"input"/"command4.c";p.parent.mkdir();raw=(SRC/"command4.c").read_bytes();p.write_bytes(raw)
            out=d/"output"
            with self.assertRaises(ValueError):stage(p,out,"0"*64)
            stage(p,out,sha(raw));self.assertEqual(p.read_bytes(),raw)
            self.assertEqual((out/"command4.c").read_bytes(),transform(raw))
            with self.assertRaises(ValueError):stage(p,out,sha(raw))

def native(cc):
    with tempfile.TemporaryDirectory(prefix="hd-survival-display-") as d:
        w=Path(d)
        (w/"command4.c").write_bytes(transform((SRC/"command4.c").read_bytes()))
        # Native module already includes mstruct.h; the private store
        # declaration shim deliberately includes no native structure copy.
        (w/"hd_player_store.h").write_text(
            "#define HD_STORE_OK 0\n#define HD_STORE_FAILURE (-1)\n#define HD_STORE_UNCERTAIN (-2)\n"
            "int hd_store_read_provision(const char *,char *);\n"
            "int hd_store_save_provision(const char *,creature *,const char *,const char *);\n")
        flags=["-std=gnu99","-ffunction-sections","-fdata-sections","-I",str(w),"-I",str(SRC),"-I",str(ROOT),"-I",str(ROOT/"native")]
        native_source=w/"command4.c"
        subprocess.run([cc,*flags,"-w","-Wno-error=incompatible-pointer-types","-Wno-error=implicit-function-declaration","-c",str(native_source),"-o",str(w/"commands.o")],check=True)
        strict=[*flags,"-DHD_PROVISIONS_EFFECTS","-DHD_CHARACTER_SURVIVAL","-DHD_PROFESSIONS","-Wall","-Wextra","-Werror"]
        subprocess.run([cc,*strict,"-Dclock_gettime=fixture_time","-c",str(ROOT/"native/provision_native.c"),"-o",str(w/"provision.o")],check=True)
        subprocess.run([cc,*strict,str(ROOT/"test_native_status.c"),str(ROOT/"test_profession_link.c"),str(ROOT/"provisions.c"),str(ROOT/"provision_clock.c"),str(w/"commands.o"),str(w/"provision.o"),"-Wl,--gc-sections","-o",str(w/"test")],check=True)
        subprocess.run([str(w/"test")],cwd=w,check=True,timeout=30)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--cc",default=os.environ.get("CC","cc"))
    args=parser.parse_args();SRC=args.source.resolve(strict=True)
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TransformTests))
    if not result.wasSuccessful():raise SystemExit(1)
    native(args.cc)

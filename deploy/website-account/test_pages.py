from pathlib import Path
import tempfile
import unittest
import shutil
from stage_pages import HERE, OLD, INTRO, stage

class Pages(unittest.TestCase):
    def test_source_only_navigation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/"old";source.mkdir();output=p/"new"
            shutil.copyfile(HERE.parent/"community"/"account.php",source/"account.php")
            (source/"common.php").write_text("header\n"+OLD+"\nfooter")
            for name in ("portal.php","play.php"):(source/name).write_text(INTRO)
            before={p.name:p.read_bytes() for p in source.iterdir()}
            self.assertEqual(len(stage(source,output)),5)
            self.assertEqual(before,{p.name:p.read_bytes() for p in source.iterdir()})
            self.assertIn("Website Account",(output/"common.php").read_text())
            self.assertIn("Game Login / Signup",(output/"common.php").read_text())
            self.assertIn("/website-account/register",(output/"account.php").read_text())
            game=(output/"game-account.php").read_text()
            self.assertIn("/browser-play/?account=login",game);self.assertIn("/browser-play/?account=register",game)
            self.assertIn('href="game-account.php"',(output/"play.php").read_text())
            with self.assertRaises(ValueError):stage(source,output)
            (source/"common.php").write_text("changed")
            with self.assertRaises(ValueError):stage(source,p/"refused")
            self.assertFalse((p/"refused").exists())


class NativeStage(unittest.TestCase):
    def test_guarded_pairing_overlay(self):
        from stage_native_pair import stage as native_stage
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/"old";source.mkdir();output=p/"new"
            # The overlay is intentionally pinned to the reviewed original
            # predecessor. Current profile-capable source must not be used
            # to synthesize a historical predecessor or relax its hash pins.
            fixture=HERE/"test-fixtures"/"account-map-125"
            c=(fixture/"account_native.c").read_bytes()
            h=(fixture/"account_native.h").read_bytes()
            (source/"account_native.c").write_bytes(c);(source/"account_native.h").write_bytes(h)
            (source/"global.c").write_text('#include "mstruct.h"\nstruct table cmdlist[] = {\n{ "exploration", 266, hd_map_native_command },\n{ "", 0, 0 }\n};\n')
            (source/"Makefile").write_text("OBJECTS = foo.o account_native.o\n")
            before={p.name:p.read_bytes() for p in source.iterdir()}
            native_stage(source,output,267)
            self.assertEqual(before,{p.name:p.read_bytes() for p in source.iterdir()})
            self.assertIn('"weblink", 267, hd_map_native_web_link',(output/"global.c").read_text())
            self.assertIn("HD_WEB_ACCOUNT_PAIRING",(output/"account_native.c").read_text())
            self.assertIn("native_pair.o",(output/"Makefile").read_text())
            self.assertIn("weblink",(output/"help.267").read_text())
            (source/"global.c").write_text((source/"global.c").read_text().replace('266','267'))
            with self.assertRaises(ValueError):native_stage(source,p/"collision",267)
            self.assertFalse((p/"collision").exists())
            (source/"account_native.c").write_bytes(c+b"\n")
            with self.assertRaises(ValueError):native_stage(source,p/"changed",268)
            self.assertFalse((p/"changed").exists())

if __name__=="__main__":unittest.main()

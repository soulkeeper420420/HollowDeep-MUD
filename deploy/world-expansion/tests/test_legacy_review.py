"""Pinned public stock-world legacy diagnostics, never private world data."""
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"foundation"))
from legacy_room_review import compare,read_original,ORIGINAL_SHA256
from reserve_region import digest
from test_public import ABI

class LegacyReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name)
        cls.archive=cls.root/"original.tgz"
        kit=ROOT.parents[1]/"private/workshop-files/hollowdeep-server-kit.tar.gz"
        with tarfile.open(kit) as z:
            with z.extractfile("hollowdeep-server-kit/Mordor_3.00.tar.gz") as src:
                cls.archive.write_bytes(src.read())
        assert digest(cls.archive.read_bytes())==ORIGINAL_SHA256
        cls.world=cls.root/"world";cls.world.mkdir()
        for path in ("rooms","objmon","hollowdeep-data"):(cls.world/path).mkdir()
        with tarfile.open(cls.archive,"r|gz") as z:
            for member in z:
                if not re.fullmatch(r"(rooms/r[0-9]{5}|objmon/[mo][0-9]+)",member.name):continue
                assert member.isfile()
                with z.extractfile(member) as stream:
                    (cls.world/member.name).write_bytes(stream.read())
        cls.abi=dict(ABI,RMAX=9000)
        cls.builders=cls.world/"hollowdeep-data/builders.db"
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_original_exact_39(self):
        private,aggregate=compare(self.world,self.abi,self.builders,self.archive)
        self.assertEqual(aggregate["warnings"],39)
        self.assertEqual(aggregate["classifications"],{"exact_stock_bytes":39})
        self.assertEqual(aggregate["room_forms"],{"trailing_bytes":29,"header_alias_or_placeholder":8,"truncated_header":2})
        self.assertFalse(aggregate["reservation_authorized"])
        self.assertEqual(len(private["records"]),39)
        self.assertNotIn("records",aggregate)
    def test_changed_record_not_waived(self):
        p=self.world/"rooms/r00006";before=p.read_bytes()
        try:
            p.write_bytes(before+b"changed")
            _,summary=compare(self.world,self.abi,self.builders,self.archive)
            self.assertEqual(summary["classifications"],{"exact_stock_bytes":38,"changed_from_original":1})
            self.assertFalse(summary["reservation_authorized"])
        finally:p.write_bytes(before)
    def test_archive_pin(self):
        wrong=self.root/"wrong.tgz";wrong.write_bytes(b"not original")
        with self.assertRaisesRegex(ValueError,"pin mismatch"):read_original(wrong,{6})
if __name__=="__main__":unittest.main()

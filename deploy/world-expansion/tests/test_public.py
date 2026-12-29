from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"foundation"))
from audit_world import audit
from prepare_capacity import proposed_header
from validate_region import validate,TARGETS

ABI={"room":480,"monster":1184,"item":352,"exit":44,
"room_id":0,"random":192,"perm_mon":216,"perm_obj":336,"timer":12,"timer_id":8,
"exit_room":20,"carry":438,"level":318,"xp":344,"gold":348,"spells":396,
"item_key":160,"monster_key":255,"room_trap_exit":102,"monster_room":458,"RMAX":16000,"CMAX":1000,"OMAX":1000,"MFILESIZE":100,"OFILESIZE":100,"MAXALVL":25}
class PublicFoundationTests(unittest.TestCase):
    def test_totals(self):
        self.assertEqual(sum(x[0] for x in TARGETS.values()),425)
        self.assertEqual(sum(sum(x[1:5]) for x in TARGETS.values()),464)
    def test_capacity_proposal(self):
        baseline="#define CMAX 1000\n#define OMAX 1000\n#define RMAX 16000\n"
        self.assertEqual(proposed_header(baseline),"#define CMAX 2048\n#define OMAX 4096\n#define RMAX 16000\n")
        with self.assertRaises(ValueError): proposed_header(baseline.replace("1000","1001",1))

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.world=Path(self.tmp.name)
        for name in ("rooms","objmon","hollowdeep-data"):(self.world/name).mkdir()
        self.builders=self.world/"hollowdeep-data/builders.db"
    def tearDown(self): self.tmp.cleanup()
    def room(self,rid,monster=0,dest=0):
        r=bytearray(480)
        struct.pack_into("<h",r,0,rid);struct.pack_into("<h",r,192,monster)
        if dest:
            e=bytearray(44);struct.pack_into("<h",e,20,dest)
            data=r+struct.pack("<i",1)+e+bytes(20)
        else:data=r+bytes(24)
        (self.world/"rooms"/f"r{rid:05}").write_bytes(data)
    def run_audit(self):return audit(self.world,ABI,self.builders)
    def test_referenced_zero_not_available(self):
        self.room(1,monster=1,dest=10)
        (self.world/"objmon/m00").write_bytes(bytes(1184*3))
        a=self.run_audit()
        self.assertEqual(a["warnings"],0)
        self.assertEqual(a["records"]["monster"]["candidate_unreferenced_zero"],1)
        self.assertEqual(a["records"]["monster"]["referenced_unoccupied"],1)
        self.assertEqual(a["records"]["room"]["referenced_unoccupied"],1)
        self.assertFalse(a["allocation_authorized"])
    def test_builder_range_exclusion(self):
        self.room(1)
        self.builders.write_text("HOLLOWDEEP_BUILDERS 1 1\nTest 200 249\n")
        a=self.run_audit()
        self.assertEqual(a["builder_ranges"],[[200,249]])
        self.assertEqual(a["records"]["room"]["candidate_unreferenced_missing"],15948)
    def test_malformed_shard(self):
        (self.world/"objmon/m00").write_bytes(b"bad")
        self.assertEqual(self.run_audit()["warnings"],1)
    def test_room_bad_header_reserved(self):
        (self.world/"rooms/r00005").write_bytes(b"bad")
        a=self.run_audit()
        self.assertEqual(a["warnings"],1)
        self.assertEqual(a["records"]["room"]["occupied_within"],1)

if __name__=="__main__":unittest.main()

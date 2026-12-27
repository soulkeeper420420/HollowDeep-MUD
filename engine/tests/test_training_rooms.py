#!/usr/bin/env python3
"""Verify public training academy geometry and fail-closed staging."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import struct
import tarfile
import tempfile
import unittest

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--archive",type=Path,required=True)
args,remaining=parser.parse_known_args()
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("academy",root/"training_rooms.py")
academy=importlib.util.module_from_spec(spec)
spec.loader.exec_module(academy)

class AcademyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(args.archive.read_bytes()).hexdigest()!="05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0":
            raise ValueError("Tests require the pinned original distribution")
        with tarfile.open(args.archive) as archive:
            cls.fountain=archive.extractfile("rooms/r01000").read()

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="academy-")
        self.addCleanup(self.tmp.cleanup)
        self.world=Path(self.tmp.name)
        (self.world/"rooms").mkdir()
        self.entry=self.world/"rooms/r01000"
        self.entry.write_bytes(self.fountain)

    def put(self,number,data):
        path=self.world/"rooms"/f"r{number:05d}"
        path.write_bytes(data)
        return path

    def edges(self,raw,*,require_plain=True):
        records,end=academy.native._exits(None,raw)
        if require_plain:
            self.assertTrue(all(not any(r[22:]) for r in records))
        return {academy.native._name(r[:20]):struct.unpack_from("<h",r,20)[0] for r in records},end

    def test_every_core_class_and_mage_backed_archetype(self):
        files,before=academy.plan_world_update(self.world)
        self.assertEqual(set(files),{f"rooms/r{n:05d}" for n in academy.ROOM_IDS})
        self.assertEqual(before,{"rooms/r01000":academy.ORIGINAL_SHA})
        self.assertEqual(self.entry.read_bytes(),self.fountain)
        self.assertEqual(list((self.world/"rooms").iterdir()),[self.entry])
        self.assertEqual(academy.plan_world_update(self.world),(files,before))
        entrance=files["rooms/r01000"]
        old,old_end=academy.native._exits(1000,self.fountain)
        new,new_end=academy.native._exits(1000,entrance)
        self.assertEqual(new[:-1],old)
        self.assertEqual(new[-1],academy.native._exit('academy',8971))
        self.assertEqual(new[-1][22:],bytes(22))
        self.assertEqual(entrance[:480],self.fountain[:480])
        self.assertEqual(entrance[new_end:],self.fountain[old_end:])
        self.assertEqual(self.edges(entrance,require_plain=False)[0]["academy"],8971)
        lobby=files["rooms/r08971"]
        self.assertEqual(self.edges(lobby)[0]["out"],1000)
        self.assertEqual(len(self.edges(lobby)[0]),11)
        self.assertEqual(lobby[184]&0x78,0)
        for class_id,name in enumerate(academy.CLASSES,1):
            hall=files[f"rooms/r{8971+class_id:05d}"]
            actual=sum(1<<i for i in range(4) if hall[184]&(1<<(6-i)))
            self.assertEqual(actual,class_id)
            self.assertEqual(hall[96:104],bytes(8))
            self.assertEqual(hall[192:456],bytes(264))
            self.assertEqual(int.from_bytes(hall[184:192],"little"),
                             academy.training_flags(class_id)|(1<<11)|(1<<35))
            edges,end=self.edges(hall)
            self.assertEqual(edges,{"out":8971})
            self.assertEqual(self.edges(lobby)[0][name.lower()],8971+class_id)
            self.assertEqual(struct.unpack_from("<ii",hall,end),(0,0))
            self.assertIn(b"every supported level",hall)
        for name in ("Mage","Necromancer","Warlock"):
            self.assertIn(name.encode(),files["rooms/r08976"])

    def test_existing_trail_exit_and_description_are_preserved(self):
        old,end=academy.native._exits(1000,self.fountain)
        raw=self.fountain[:480]+struct.pack("<i",len(old)+1)+b"".join(old)+academy.native._exit("hunttrail",8920)+self.fountain[end:]
        self.entry.write_bytes(raw)
        files,_=academy.plan_world_update(self.world,expected_sha256=academy.native.digest(raw))
        updated=files["rooms/r01000"]
        self.assertEqual(self.edges(updated,require_plain=False)[0]["hunttrail"],8920)
        existing,end0=academy.native._exits(1000,raw)
        proposed,end1=academy.native._exits(1000,updated)
        self.assertEqual(proposed[:-1],existing)
        self.assertEqual(proposed[-1],academy.native._exit("academy",8971))
        self.assertEqual(proposed[-1][22:],bytes(22))
        self.assertEqual(raw[:480],updated[:480])
        self.assertEqual(raw[end0:],updated[end1:])
        self.assertEqual(self.entry.read_bytes(),raw)

    def test_baseline_and_restrictions_fail_closed(self):
        for offset in (96,98,100,185):
            raw=bytearray(self.fountain);raw[offset]=1;raw=bytes(raw)
            self.entry.write_bytes(raw)
            with self.assertRaises(ValueError):
                academy.plan_world_update(self.world)
            with self.assertRaises(ValueError):
                academy.plan_world_update(self.world,expected_sha256=academy.native.digest(raw))
        self.entry.write_bytes(self.fountain)
        for pin in ("",None,"0"*64):
            with self.assertRaises(ValueError):
                academy.plan_world_update(self.world,expected_sha256=pin)

    def test_room_collision_and_inbound_reference_fail_closed(self):
        collision=self.put(8975,academy.fresh_room(8975))
        with self.assertRaises(ValueError):
            academy.plan_world_update(self.world)
        collision.unlink()
        raw=bytearray(480)
        struct.pack_into("<h",raw,0,1234);raw[2:10]=b"Fixture\0"
        collision=self.put(1234,bytes(raw)+struct.pack("<i",1)+academy.native._exit("down",8975)+bytes(20))
        with self.assertRaises(ValueError):
            academy.plan_world_update(self.world)
        collision.unlink()
        (self.world/"hollowdeep-data").mkdir()
        (self.world/"hollowdeep-data/builders.db").write_text("HOLLOWDEEP_BUILDERS 1 1\nFixture 8970 8985\n")
        with self.assertRaises(ValueError):
            academy.plan_world_update(self.world)

if __name__=="__main__":
    unittest.main(argv=["test_training_rooms.py",*remaining])

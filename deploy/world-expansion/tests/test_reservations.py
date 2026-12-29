"""Synthetic fixtures only. No revealed region geography, native private saves or live IDs."""
from copy import deepcopy
from pathlib import Path
import json
import os
import struct
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"foundation"))
from audit_world import audit
from reserve_region import canonical,digest,reserve,write_new_private,strict_json
from test_public import ABI

def fixture():
    rooms=[]
    for i in range(50):
        links={}
        if i:links["west"]={"to":f"room-{i-1}"}
        if i<49:links["east"]={"to":f"room-{i+1}"}
        rooms.append(dict(key=f"room-{i}",title=f"Fixture {i}",description="Synthetic.",
                          level_min=10,level_max=20,public_discovery="discovered-only",
                          safe=i==0,room_cap=0 if i==0 else 4,exits=links))
    items=[dict(key=f"item-{i}",rarity="ordinary",expires=False) for i in range(26)]
    items[-1]["rarity"]="unique"
    monsters=[]
    for kind,count,seconds in (("local",30,[30,40]),("wandering",12,[45,80]),
                               ("permanent",12,[500,600]),("apex",2,[2700,5400])):
        for i in range(count):
            monsters.append(dict(key=f"{kind}-{i}",kind=kind,level=10,habitat=[f"room-{i+1}"],
                                 pack=[1,1],seconds=seconds,persist_clock=kind in ("permanent","apex"),
                                 rare_variant_permyriad=10,stat_budget={"xp_multiplier":6,"gold_multiplier":4},
                                 loot=[{"item":"item-25","chance_permyriad":25}] if kind=="apex" else []))
    npcs=[dict(key=f"npc-{i}",room="room-0",services=[service]) for i,service in enumerate(
        ["trainer","merchant","bounties","recovery","food","drink"])]
    return dict(region="blackthorn",title="Synthetic fixture",level_range=[10,20],
                status="commissioning-only",external_connection=None,entry="room-0",zone_cap=80,
                rooms=rooms,monsters=monsters,items=items,npcs=npcs,quests=[],learning=[],
                hunting_loops={"solo":[["room-1","room-2","room-3","room-4"]],"party":[]},
                website={"public":["region title","recommended levels","services summary"]})

class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.world=self.root/"world"
        for name in ("rooms","objmon","hollowdeep-data"):(self.world/name).mkdir(parents=True)
        self.builders=self.world/"hollowdeep-data/builders.db"
        self.target=dict(ABI,CMAX=2048,OMAX=4096)
        self.manifest=fixture()
        self.ref=dict(schema=1,native_source_manifest_sha256="a"*64,
                      scope=["native-source","extensions","dormant-world","persistent-references","operator-reservations"],
                      excluded={"room":[],"monster":[],"item":[]})
        self.room(1)
        self.review=dict(schema=1,region="blackthorn",room_range=[5000,5049],monster_shards=[10],item_shards=[10])
    def tearDown(self):self.tmp.cleanup()
    def room(self,rid,mob=0,dest=0,filename=None):
        raw=bytearray(480);struct.pack_into("<h",raw,0,rid);struct.pack_into("<h",raw,192,mob)
        if dest:
            e=bytearray(44);struct.pack_into("<h",e,20,dest)
            raw+=struct.pack("<i",1)+e+bytes(20)
        else:raw+=bytes(24)
        (self.world/"rooms"/(filename or f"r{rid:05}")).write_bytes(raw)
    def pin(self):
        self.review.update(world_sha256=audit(self.world,ABI,self.builders)["snapshot_sha256"],
                           manifest_sha256=digest(canonical(self.manifest)),
                           candidate_abi_sha256=digest(canonical(self.target)),
                           references_sha256=digest(canonical(self.ref)))
    def plan(self):
        return reserve(self.world,ABI,self.target,self.builders,canonical(self.manifest),
                       canonical(self.review),canonical(self.ref))
    def test_exact_mapping_and_immutable_input(self):
        self.pin();before=audit(self.world,ABI,self.builders)
        plan=self.plan();self.assertEqual(plan,self.plan())
        self.assertEqual(plan["counts"]["combat_templates"],56);self.assertEqual(plan["counts"]["npc_services"],6)
        self.assertEqual(list(plan["mapping"]["rooms"].values()),list(range(5000,5050)))
        self.assertEqual(list(plan["mapping"]["monsters"].values()),list(range(1000,1056)))
        self.assertEqual(list(plan["mapping"]["npcs"].values()),list(range(1056,1062)))
        self.assertEqual(list(plan["mapping"]["items"].values()),list(range(1000,1026)))
        self.assertEqual(plan["unused_reserved"]["monster"],list(range(1062,1100)))
        self.assertEqual(plan["unused_reserved"]["item"],list(range(1026,1100)))
        self.assertFalse(plan["activation_authorized"]);self.assertFalse(plan["native_records_written"])
        self.assertEqual(audit(self.world,ABI,self.builders),before)
        self.assertFalse((self.world/"objmon/m10").exists())
    def test_world_drift(self):
        self.pin();self.room(2)
        with self.assertRaisesRegex(ValueError,"snapshot changed"):self.plan()
    def test_room_collision(self):
        self.room(5007);self.pin()
        with self.assertRaisesRegex(ValueError,"room record"):self.plan()
    def test_dangling_exit_collision(self):
        self.room(1,dest=5012);self.pin()
        with self.assertRaisesRegex(ValueError,"room record"):self.plan()
    def test_trap_and_template_room_reference(self):
        p=self.world/"rooms/r00001";data=bytearray(p.read_bytes());struct.pack_into("<h",data,ABI["room_trap_exit"],5020)
        p.write_bytes(data);self.pin()
        with self.assertRaisesRegex(ValueError,"room record"):self.plan()
        self.room(1);data=bytearray(ABI["monster"]);struct.pack_into("<h",data,ABI["monster_room"],5020)
        (self.world/"objmon/m00").write_bytes(data);self.pin()
        with self.assertRaisesRegex(ValueError,"room record"):self.plan()
    def test_template_item_number_reference(self):
        data=bytearray(ABI["item"]);data[ABI["item_key"]+40:ABI["item_key"]+44]=b"1088"
        (self.world/"objmon/o00").write_bytes(data);self.pin()
        with self.assertRaisesRegex(ValueError,"referenced or reserved"):self.plan()
    def test_builder_collision(self):
        self.builders.write_text("HOLLOWDEEP_BUILDERS 1 1\nFixture 5040 5080\n");self.pin()
        with self.assertRaisesRegex(ValueError,"room record"):self.plan()
    def test_dormant_source_reference_collision_full_shard(self):
        self.ref["excluded"]["monster"]=[1099];self.pin()
        with self.assertRaisesRegex(ValueError,"referenced or reserved"):self.plan()
    def test_native_reference_beyond_installed_limit(self):
        self.room(1,mob=1080);self.pin()
        with self.assertRaisesRegex(ValueError,"referenced or reserved"):self.plan()
    def test_existing_empty_or_partial_shard(self):
        for filename in ("m10","o10"):
            with self.subTest(filename=filename):
                p=self.world/"objmon"/filename
                p.write_bytes(bytes(1184 if filename=="m10" else 352));self.pin()
                with self.assertRaisesRegex(ValueError,"already present"):self.plan()
                p.unlink()
    def test_unknown_rooms_even_outside_span(self):
        (self.world/"rooms/r00005").write_bytes(b"unknown");self.pin()
        with self.assertRaisesRegex(ValueError,"unclassified"):self.plan()
    def test_numeric_aliases(self):
        self.room(1,filename="r1");self.pin()
        with self.assertRaisesRegex(ValueError,"unclassified"):self.plan()
        (self.world/"rooms/r1").unlink()
        (self.world/"objmon/m00").write_bytes(b"");(self.world/"objmon/m0").write_bytes(b"");self.pin()
        with self.assertRaisesRegex(ValueError,"unclassified"):self.plan()
    def test_changed_abi(self):
        self.target["monster"]=1185;self.pin()
        with self.assertRaisesRegex(ValueError,"layout changed"):self.plan()
    def test_manifest_and_reference_pins(self):
        self.pin();self.manifest["title"]="changed"
        with self.assertRaisesRegex(ValueError,"manifest changed"):self.plan()
        self.manifest=fixture();self.pin();self.ref["excluded"]["room"]=[1234]
        with self.assertRaisesRegex(ValueError,"reference review changed"):self.plan()
    def test_out_of_bounds_or_old_shard(self):
        for selected in ([9],[20],[21],[10,11],[10,10]):
            with self.subTest(selected=selected):
                self.review["monster_shards"]=selected;self.pin()
                with self.assertRaises(ValueError):self.plan()
    def test_bad_reference_scope(self):
        self.ref["scope"].remove("persistent-references");self.pin()
        with self.assertRaisesRegex(ValueError,"scope incomplete"):self.plan()
    def test_private_output_no_overwrite(self):
        self.pin();data=canonical(self.plan());path=self.root/"plan.json"
        write_new_private(path,data,self.world);self.assertEqual(path.read_bytes(),data)
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        with self.assertRaises(FileExistsError):write_new_private(path,b"other",self.world)
        with self.assertRaisesRegex(ValueError,"outside protected"):write_new_private(self.world/"plan.json",data,self.world)
        self.assertEqual(path.read_bytes(),data)
    def test_duplicate_json(self):
        with self.assertRaisesRegex(ValueError,"duplicate JSON"):strict_json(b'{"test":1,"test":2}')
if __name__=="__main__":unittest.main()

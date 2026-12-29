"""Native ABI compilation, isolated navigation and optional stock read_rom tests."""
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"foundation"))
from audit_world import audit,get_abi
from prepare_capacity import proposed_header
from reserve_region import canonical,digest,reserve
from materialize_navigation import materialize,read_room,write_stage,room_fields,compile_records,build_files
from test_reservations import fixture
from legacy_room_review import ORIGINAL_SHA256

NATIVE_LOADER="--native-loader" in sys.argv
if NATIVE_LOADER:sys.argv.remove("--native-loader")

class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name)
        cls.archive=cls.root/"original.tgz";cls.original=cls.root/"source";cls.original.mkdir()
        kit=ROOT.parents[1]/"private/workshop-files/hollowdeep-server-kit.tar.gz"
        with tarfile.open(kit) as t:
            with t.extractfile("hollowdeep-server-kit/Mordor_3.00.tar.gz") as src:cls.archive.write_bytes(src.read())
        assert digest(cls.archive.read_bytes())==ORIGINAL_SHA256
        with tarfile.open(cls.archive) as t:
            for n in ("mstruct.h","mtype.h","mextern.h","files1.c"):
                with t.extractfile("src_3.00/"+n) as src:(cls.original/n).write_bytes(src.read())
        cls.target=cls.root/"expanded";shutil.copytree(cls.original,cls.target)
        header=cls.target/"mtype.h";header.write_text(proposed_header(header.read_text()))
        cls.installed_abi=get_abi(cls.original);cls.abi=get_abi(cls.target)
        cls.world=cls.root/"world"
        for name in ("rooms","objmon","hollowdeep-data"):(cls.world/name).mkdir(parents=True)
        # Minimal valid, disconnected synthetic protected source world.
        (cls.world/"rooms/r00001").write_bytes(b"\x01\x00"+bytes(502))
        m=fixture()
        for item in m["items"]:item.update(kind="material",role="craft")
        # Optional shortcut does not replace ordinary connectivity.
        m["rooms"][3]["exits"]["north"]={"to":"room-5","optional":{"skill":"fixture","alternative":"normal path"}}
        m["rooms"][5]["exits"]["south"]={"to":"room-3","optional":{"skill":"fixture","alternative":"normal path"}}
        cls.manifest=m;cls.raw=canonical(m)
        ref=canonical(dict(schema=1,native_source_manifest_sha256="a"*64,
            scope=["native-source","extensions","dormant-world","persistent-references","operator-reservations"],
            excluded={"room":[],"monster":[],"item":[]}))
        cls.builders=cls.world/"hollowdeep-data/builders.db"
        review=canonical(dict(schema=1,region="blackthorn",room_range=[5000,5049],monster_shards=[10],item_shards=[10],
             manifest_sha256=digest(cls.raw),world_sha256=audit(cls.world,cls.installed_abi,cls.builders)["snapshot_sha256"],
             candidate_abi_sha256=digest(canonical(cls.abi)),references_sha256=digest(ref)))
        cls.plan=reserve(cls.world,cls.installed_abi,cls.abi,cls.builders,cls.raw,review,ref)
        cls.files,cls.meta=materialize(cls.raw,cls.plan,cls.target,cls.abi)
        cls.stage=cls.root/"stage";write_stage(cls.stage,cls.files,cls.world)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_all_rooms_roundtrip_and_connected(self):
        self.assertEqual(self.meta["room_count"],50)
        self.assertEqual(self.meta["ordinary_directed_links"],98)
        self.assertEqual(self.meta["deferred_optional_directed_links"],2)
        self.assertFalse(self.meta["activation_authorized"])
        graph={}
        for r in range(5000,5050):
            rid,title,links,desc=read_room(self.files[f"rooms/r{r:05}"])
            self.assertEqual(rid,r)
            self.assertNotIn(b"north",links);self.assertNotIn(b"south",links)
            graph[r]=list(links.values())
        seen={5000};pending=[5000]
        while pending:
            for n in graph[pending.pop()]:
                if n not in seen:seen.add(n);pending.append(n)
        self.assertEqual(len(seen),50)
        self.assertEqual(list(self.world.joinpath("rooms").iterdir()),[self.world/"rooms/r00001"])
    def test_no_spawn_or_template_shards_and_bindings(self):
        import json
        self.assertEqual(len(list(self.stage.joinpath("rooms").iterdir())),50)
        self.assertFalse((self.stage/"objmon").exists())
        p=json.loads(self.files["population-plan.json"])
        self.assertFalse(p["enabled"]);self.assertEqual(len(p["population"]),56)
        self.assertEqual(len(p["npcs"]),6);self.assertEqual(len(p["items"]),26)
        self.assertTrue(all(not x["enabled"] for k in ("population","npcs","items","optional_exits") for x in p[k]))
        self.assertEqual(len({x["template_id"] for k in ("population","npcs") for x in p[k]}),62)
        self.assertTrue(all(not f for f in (self.meta["active_combat_templates"],self.meta["active_npcs"],self.meta["active_items"])))
    def test_deterministic_exact_bytes(self):
        f,m=materialize(self.raw,self.plan,self.target,self.abi)
        self.assertEqual(f,self.files);self.assertEqual(m,self.meta)
    def test_unexpected_bytes_refused(self):
        fields,_=room_fields(self.manifest,self.plan)
        with tempfile.TemporaryDirectory() as d:
            r,e=compile_records(fields,self.target,self.abi,Path(d))
        damaged=bytearray(r);damaged[192]=1 # legacy spawn field
        with self.assertRaisesRegex(ValueError,"unexpected native room"):build_files(fields,damaged,e)
        damaged=bytearray(e);damaged[22]=1
        with self.assertRaisesRegex(ValueError,"unexpected exit"):build_files(fields,r,damaged)
        room=self.files["rooms/r05000"]
        with self.assertRaises(ValueError):read_room(room+b"x")
    def test_no_overwrite_or_source_world_stage(self):
        with self.assertRaises(FileExistsError):write_stage(self.stage,self.files,self.world)
        with self.assertRaisesRegex(ValueError,"outside protected world"):write_stage(self.world/"stage",self.files,self.world)
    @unittest.skipUnless(NATIVE_LOADER,"actual native loader requires 32-bit libc in CI")
    def test_native_read_rom(self):
        exe=self.root/"loader"
        # Use original actual read_rom/free_rom with only referenced linker
        # sections; all other engine functions remain unused.
        subprocess.run(["cc","-m32","-std=gnu99","-w","-include","stdlib.h","-include","string.h","-include","unistd.h","-ffunction-sections","-fdata-sections","-I",str(self.target),"-c",
                        str(self.target/"files1.c"),"-o",str(self.root/"files1.o")],check=True,timeout=40)
        subprocess.run(["cc","-m32","-std=gnu99","-Wall","-Wextra","-Werror","-Wl,--gc-sections","-I",str(self.target),
                        str(ROOT/"tests/test_native_room_loader.c"),str(self.root/"files1.o"),"-o",str(exe)],
                        check=True,timeout=40)
        fields,_=room_fields(self.manifest,self.plan)
        for r in fields:
            args=[str(exe),str(self.stage/f"rooms/r{r['number']:05d}"),str(r["number"]),r["title"].decode(),r["desc"].decode(),str(len(r["links"]))]
            for name,to in r["links"]:args.extend([name.decode(),str(to)])
            subprocess.run(args,check=True,timeout=5)
if __name__=="__main__":unittest.main()

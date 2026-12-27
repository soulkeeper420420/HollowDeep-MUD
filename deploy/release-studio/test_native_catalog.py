"""Synthetic ID-only snapshots; no live paths accessed by tests."""
import json, tempfile, unittest, time, os
from pathlib import Path
from native_catalog import scan,load,write,checked_ids,layout_fingerprint
from native_validator import validate
import test_native_validator as fixtures
class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.rooms=self.root/'rooms';self.rooms.mkdir()
        self.tables=self.root/'objmon';self.tables.mkdir()
        self.layout=fixtures.fixture_layout()
        self.now=1700000000
        (self.rooms/'r00003').write_bytes(fixtures.room(3))
        monster=fixtures.entity('monster',type=self.layout['monster_type'],level=3,hpcur=20,hpmax=20)
        (self.tables/'m00').write_bytes(bytes(1184)+monster+bytes(1184*98))
        item=fixtures.entity('item',type=1)
        (self.tables/'o00').write_bytes(bytes(352*5)+item+bytes(352*94))
    def tearDown(self):self.temp.cleanup()
    def snapshot(self):return scan(self.rooms,self.tables,self.layout,self.now)
    def test_id_only_scan_and_roundtrip(self):
        cat=self.snapshot();self.assertEqual(cat['ids'],{'rooms':[3],'monsters':[1],'items':[5]})
        self.assertNotIn('Test',json.dumps(cat))
        path=self.root/'catalog.json';write(path,cat)
        self.assertEqual(path.stat().st_mode&0o777,0o640)
        self.assertEqual(load(path,self.layout,self.now),cat)
        self.assertIsNone(load(path,self.layout,self.now+301))
        self.assertIsNone(load(path,{**self.layout,'item_max':999},self.now))
        path.chmod(0o666);self.assertIsNone(load(path,self.layout,self.now))
    def test_catalog_symlink_and_malformed_fail_closed(self):
        cat=self.snapshot();path=self.root/'catalog.json';write(path,cat)
        link=self.root/'link.json';link.symlink_to(path)
        self.assertIsNone(load(link,self.layout,self.now))
        cat['ids']['rooms']=[3,3]
        with self.assertRaises(ValueError):checked_ids(cat,self.layout,self.now)
        path.write_text('{"schema":1,"schema":2}');self.assertIsNone(load(path,self.layout,self.now))
    def test_scan_no_symlink_or_special_files(self):
        (self.rooms/'r00004').symlink_to(self.rooms/'r00003')
        with self.assertRaises(OSError):self.snapshot()
        (self.rooms/'r00004').unlink();os.mkfifo(self.rooms/'r00004')
        with self.assertRaises(ValueError):self.snapshot()
    def test_corrupt_room_id_and_table_size(self):
        (self.rooms/'r00003').write_bytes(fixtures.room(2))
        (self.rooms/'r00004').write_bytes(b'unsupported short file')
        (self.tables/'m00').write_bytes(b'broken')
        cat=self.snapshot()
        self.assertEqual(cat['ids'],{'rooms':[],'monsters':[],'items':[5]})
        self.assertEqual(cat['skipped_files'],{'rooms':2,'monsters':1,'items':0})
        result=validate(fixtures.room(destination=3),'native-room','r00002',self.layout,cat,self.now)
        self.assertEqual(result['catalog_skipped_files'],cat['skipped_files'])
        self.assertEqual(result['reference_counts']['missing_catalog'],1)
    def test_reference_classification_and_stale_fallback(self):
        cat=self.snapshot()
        x=validate(fixtures.room(destination=3),'native-room','r00002',self.layout,cat,self.now)
        self.assertTrue(x['valid']);self.assertEqual(x['reference_counts']['catalog'],1);self.assertEqual(x['warning_count'],0)
        self.assertEqual(x['publication_class'],'review-only')
        y=validate(fixtures.room(destination=4),'native-room','r00002',self.layout,cat,self.now)
        self.assertTrue(y['valid']);self.assertEqual(y['reference_counts']['missing_catalog'],1);self.assertEqual(y['warning_count'],1)
        z=validate(fixtures.room(destination=3),'native-room','r00002',self.layout,cat,self.now+301)
        self.assertEqual(z['reference_counts']['unresolved'],1);self.assertIsNone(z['catalog_generated_at'])
    def test_package_precedence_and_out_of_scope(self):
        cat=self.snapshot()
        payload=fixtures.pack([('objmon/o00',bytes(352*100)),('world-review.json',fixtures.manifest(loot=[{'id':1,'monster_id':1,'item_id':5}]))])
        result=validate(payload,'native-bundle','',self.layout,cat,self.now)
        self.assertFalse(result['valid']);self.assertEqual(result['reference_counts']['missing_package'],1)
        self.assertEqual(result['reference_counts']['catalog'],1)
        result=validate(fixtures.manifest(spells=[{'id':1,'name':'Draft','status':'planned'}],loot=[{'id':1,'monster_id':1,'item_id':5}],quests=[{'id':1,'name':'Draft','room_id':3}],merchants=[{'id':1,'name':'M','room_id':3,'spell_id':1}]),'world-review','',self.layout,cat,self.now)
        self.assertTrue(result['valid']);self.assertEqual(result['reference_counts']['catalog'],4);self.assertEqual(result['reference_counts']['unresolved'],1)
        self.assertEqual(result['publication_class'],'review-only')
if __name__=='__main__':unittest.main()

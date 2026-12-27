import copy,hashlib,json,os,struct,tempfile,unittest,time
from pathlib import Path
import test_native_validator as f
import world_baseline as w
from world_preview import compare,read_staged

def table(kind,rows):
    size=1184 if kind=='monster' else 352
    return b''.join(rows.get(i,bytes(size)) for i in range(100))

def fixture(root,layout):
    rooms=root/'rooms';rooms.mkdir();objmon=root/'objmon';objmon.mkdir()
    r=bytearray(f.room(2,3));off,_=layout['room']['random'];struct.pack_into('<h',r,off,1)
    (rooms/'r00002').write_bytes(r);(rooms/'r00003').write_bytes(f.room(3))
    m=bytearray(f.entity('monster',type=layout['monster_type'],level=3,hpcur=10,hpmax=10));off,_=layout['monster']['carry'];struct.pack_into('<h',m,off,5)
    (objmon/'m00').write_bytes(table('monster',{1:bytes(m)}))
    (objmon/'o00').write_bytes(table('item',{5:f.entity('item',type=1,value=10)}))
    return rooms,objmon

class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.l=f.fixture_layout();self.now=1700000000
        self.rooms,self.objmon=fixture(self.root,self.l)
        self.base=w.scan(self.rooms,self.objmon,self.l,self.now)
    def tearDown(self):self.tmp.cleanup()
    def preview(self,b,k,t='',base=None):return compare(b,k,t,self.l,self.base if base is None else base,self.now)
    def test_private_selected_fields_and_roundtrip(self):
        self.assertNotIn('Test',json.dumps(self.base));self.assertNotIn('north',json.dumps(self.base))
        self.assertEqual(self.base['records']['rooms']['2']['exits'],[3])
        path=self.root/'baseline.json';w.write(path,self.base);self.assertEqual(w.load(path,self.l,self.now),self.base)
        self.assertIsNone(w.load(path,self.l,self.now+301));path.chmod(0o666);self.assertIsNone(w.load(path,self.l,self.now))
    def test_room_changes_and_no_implicit_deletion(self):
        r=self.preview(f.room(2,4),'native-room','r00002')
        self.assertTrue(r['valid']);self.assertEqual(r['summary']['rooms']['changed'],1);self.assertEqual(r['summary']['rooms']['removed'],0)
        self.assertEqual(r['publication_class'],'review-only');self.assertTrue(any(x['field']=='exits' and x['before']=='3' and x['after']=='4' for x in r['rows'][0]['fields']))
        r=self.preview(f.room(4),'native-room','r00004');self.assertEqual(r['summary']['rooms']['added'],1)
    def test_table_added_removed_and_reverse_impact(self):
        r=self.preview(table('item',{6:f.entity('item',type=1,value=20)}),'native-items','o00')
        self.assertTrue(r['valid']);self.assertEqual(r['summary']['items']['removed'],1);self.assertEqual(r['summary']['items']['added'],1)
        self.assertEqual(r['impact_total'],1);self.assertEqual(r['impacts'][0]['field'],'carry');self.assertEqual(r['impacts'][0]['to_id'],5)
        self.assertEqual(self.preview(table('monster',{}),'native-monsters','m00')['impact_total'],1)
    def test_bundle_replaces_dependency_source(self):
        replacement=f.entity('monster',type=self.l['monster_type'],level=3,hpcur=10,hpmax=10)
        b=f.pack([('objmon/o00',table('item',{})),('objmon/m00',table('monster',{1:replacement}))])
        r=self.preview(b,'native-bundle');self.assertTrue(r['valid']);self.assertEqual(r['impact_total'],0)
    def test_partial_coverage_and_invalid_data(self):
        (self.rooms/'r00004').write_bytes(b'bad');(self.objmon/'o01').write_bytes(b'bad')
        base=w.scan(self.rooms,self.objmon,self.l,self.now)
        r=self.preview(f.room(4),'native-room','r00004',base);self.assertEqual(r['summary']['rooms']['unverified'],1)
        r=self.preview(table('item',{1:f.entity('item',type=1)}),'native-items','o01',base);self.assertEqual(r['summary']['items']['unverified'],1);self.assertEqual(r['unverified_groups'],1)
        self.assertFalse(self.preview(f.room(2)[:-1],'native-room','r00002')['valid'])
        with self.assertRaises(ValueError):compare(f.room(2),'native-room','r00002',self.l,base,self.now+301)
    def test_untrusted_input_and_symlink(self):
        path=self.root/'payload';data=f.room(2);path.write_bytes(data)
        self.assertEqual(read_staged(path,hashlib.sha256(data).hexdigest()),data)
        with self.assertRaises(ValueError):read_staged(path,'0'*64)
        link=self.root/'link';link.symlink_to(path)
        with self.assertRaises(OSError):read_staged(link,hashlib.sha256(data).hexdigest())
        with self.assertRaises(ValueError):self.preview(f.manifest(),'world-review')
        (self.rooms/'r00004').symlink_to(path)
        with self.assertRaises(OSError):w.scan(self.rooms,self.objmon,self.l,self.now)
    def test_unsupported_slot_not_counted_as_removal(self):
        if self.l['monster_type']==1:other=2
        else:other=1
        (self.objmon/'m00').write_bytes(table('monster',{1:f.entity('monster',type=other)}))
        base=w.scan(self.rooms,self.objmon,self.l,self.now)
        r=self.preview(table('monster',{}),'native-monsters','m00',base)
        self.assertEqual(r['summary']['monsters']['removed'],0);self.assertEqual(r['summary']['monsters']['unverified'],1)
if __name__=='__main__':unittest.main()

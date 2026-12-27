"""Disposable tests, optionally using the actual engine source ABI."""
import argparse, io, json, struct, unittest, zipfile
from pathlib import Path
from native_validator import validate,validate_layout
from native_layout import probe
# Synthetic offsets test parser logic only. Production layout is compiler-generated.
def fixture_layout():
    return {'version':1,'slots':100,'room_max':16000,'monster_max':1000,'item_max':1000,'spell_slots':128,'monster_type':1,'scroll_type':7,
        'room':{'random':[84,10],'perm_mon':[200,120],'perm_obj':[320,120]},'timer':{'misc':[8,4]},
        'monster':{'name':[0,80],'type':[80,1],'level':[81,1],'hpcur':[82,2],'hpmax':[84,2],'mpcur':[86,2],'mpmax':[88,2],
            'experience':[92,4],'gold':[96,4],'ndice':[100,2],'sdice':[102,2],'strength':[104,1],'dexterity':[105,1],
            'constitution':[106,1],'intelligence':[107,1],'piety':[108,1],'carry':[110,20]},
        'item':{'name':[0,80],'type':[80,1],'weight':[82,2],'value':[84,4],'ndice':[88,2],'sdice':[90,2],'magicpower':[92,2]}}
LAYOUT=fixture_layout()
def room(n=2,destination=None):
    h=bytearray(480);struct.pack_into('<h',h,0,n);h[2:6]=b'Test'
    exit_data=b''
    if destination is not None:
        x=bytearray(44);x[:5]=b'north';struct.pack_into('<h',x,20,destination);exit_data=x
    return bytes(h)+struct.pack('<i',bool(exit_data))+exit_data+bytes(20)
def scalar(data,record,key,n):
    offset,width=LAYOUT[record][key];data[offset:offset+width]=n.to_bytes(width,'little',signed=True)
def entity(record,**values):
    out=bytearray(1184 if record=='monster' else 352);offset,width=LAYOUT[record]['name'];out[offset:offset+4]=b'Test'
    for k,v in values.items():scalar(out,record,k,v)
    return bytes(out)
def pack(entries):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as z:
        for path,data in entries:z.writestr(path,data)
    return stream.getvalue()
def manifest(**data):return json.dumps({'schema':'hollowdeep-world-review-v1',**data}).encode()
class NativeTests(unittest.TestCase):
    def review(self,data,kind,target=''):return validate(data,kind,target,LAYOUT)
    def test_room(self):
        self.assertTrue(self.review(room(),'native-room','r00002')['valid'])
        for raw in (room(3),room()+b'x',room()[:-1],room(destination=-2),room(destination=LAYOUT['room_max'])):
            self.assertFalse(self.review(raw,'native-room','r00002')['valid'])
        result=self.review(room(destination=3),'native-room','r00002')
        self.assertTrue(result['valid']);self.assertEqual(result['warning_count'],1)
        self.assertFalse(self.review(room(LAYOUT['room_max']),'native-room',f'r{LAYOUT["room_max"]:05d}')['valid'])
    def test_tables(self):
        monster=entity('monster',type=LAYOUT['monster_type'],level=3,hpcur=20,hpmax=20)
        table=bytes(1184)+monster+bytes(1184*98)
        self.assertTrue(self.review(table,'native-monsters','m00')['valid'])
        self.assertFalse(self.review(table[:-1],'native-monsters','m00')['valid'])
        self.assertFalse(self.review(table,'native-monsters',f'm{LAYOUT["monster_max"]//100:02d}')['valid'])
        invalid=entity('monster',type=LAYOUT['monster_type'],level=1,hpcur=20,hpmax=2)
        self.assertFalse(self.review(bytes(1184)+invalid+bytes(1184*98),'native-monsters','m00')['valid'])
        item=entity('item',type=LAYOUT['scroll_type'],magicpower=0)
        self.assertFalse(self.review(bytes(352)+item+bytes(352*98),'native-items','o00')['valid'])
    def test_bundle(self):
        good=pack([('rooms/r00002',room(destination=3)),('rooms/r00003',room(3))])
        self.assertEqual(self.review(good,'native-bundle')['warning_count'],0)
        for path in ('../rooms/r00002','rooms/r00002.exe','/rooms/r00002','objmon/m00/'):
            self.assertFalse(self.review(pack([(path,room())]),'native-bundle')['valid'])
        bad=pack([('objmon/o00',bytes(352*100)),('world-review.json',manifest(loot=[{'id':1,'monster_id':1,'item_id':1}]))])
        self.assertFalse(self.review(bad,'native-bundle')['valid'])
    def test_manifest(self):
        good=self.review(manifest(spells=[{'id':7,'name':'Frost test','status':'planned'}]),'world-review')
        self.assertTrue(good['valid']);self.assertEqual(good['publication_class'],'review-only')
        for rows in ([{'id':1,'name':'x','status':'no'}],[{'id':128,'name':'x','status':'planned'}],[{'id':3,'name':'x','status':'planned'},{'id':3,'name':'y','status':'planned'}]):
            self.assertFalse(self.review(manifest(spells=rows),'world-review')['valid'])
        self.assertFalse(self.review(manifest(loot=[{'id':2,'chance_percent':101}]),'world-review')['valid'])
        self.assertFalse(self.review(b'{"schema":"hollowdeep-world-review-v1","schema":"x"}','world-review')['valid'])
    def test_no_publish_class(self):
        self.assertFalse(self.review(room(),'native-room','help.242')['valid'])
        self.assertTrue(self.review(room(),'native-room','r00002')['publication_class']=='review-only')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source');a=p.parse_args()
    if a.source:LAYOUT=validate_layout(probe(a.source));print('Actual native ABI verified')
    unittest.main(argv=['test_native_validator.py'])

import struct,unittest
from fountain_healer import patch_fountain,sha,EXITS,CREATURE
class Fountain(unittest.TestCase):
    def fixture(self):
        b=bytearray(480);struct.pack_into('<h',b,0,1000);b[2:2+len(b'Oceancrest Memorial Fountain')]=b'Oceancrest Memorial Fountain'
        r=bytes(b)+struct.pack('<i',len(EXITS))
        for name,dest in EXITS.items():
            e=bytearray(44);e[:len(name)]=name.encode();struct.pack_into('<h',e,20,dest);r+=e
        r+=bytes(8)+bytes(12)
        npc=bytearray(CREATURE);npc[:len(b'Sister Veyra')]=b'Sister Veyra'
        return r,bytes(npc)
    def test_preserved(self):
        r,npc=self.fixture();p=patch_fountain(r,npc,sha(r));end=484+44*len(EXITS)
        self.assertEqual(p[:end],r[:end]);self.assertEqual(struct.unpack_from('<i',p,end)[0],1)
        self.assertEqual(p[end+4:end+4+CREATURE],npc);self.assertEqual(p[end+4+CREATURE+4:],r[end+4:])
        for bad in (r+b'x',p):
            with self.assertRaises(ValueError):patch_fountain(bad,npc,sha(bad))
        with self.assertRaises(ValueError):patch_fountain(r,npc,'0'*64)
    def test_wrong_exit(self):
        r,npc=self.fixture();b=bytearray(r);struct.pack_into('<h',b,504,999)
        with self.assertRaises(ValueError):patch_fountain(bytes(b),npc,sha(b))
if __name__=='__main__':unittest.main()

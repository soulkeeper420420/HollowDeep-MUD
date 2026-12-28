import unittest,struct
from dataclasses import replace
from merchant_stock import *
def room(n,flags,stock=()):
    h=bytearray(480);struct.pack_into("<h",h,0,n);h[184:192]=flags.to_bytes(8,"little")
    return bytes(h)+struct.pack("<iii",0,0,len(stock))+b"".join(x+bytes(4) for x in stock)+bytes(12)
class StockTests(unittest.TestCase):
    def test_stock(self):
        original=bytearray(352);original[:7]=b"lantern"
        a=room(2252,1);b=room(2253,4096,[bytes(original)])
        updated=add_stock(2252,a,b)
        self.assertEqual(updated[:488],b[:488])
        self.assertEqual(struct.unpack_from("<i",updated,488)[0],9)
        self.assertEqual(updated[492:848],b[492:848])
        self.assertEqual(updated[-12:],b[-12:])
        for i,row in enumerate(items()):
            r=updated[848+i*356:848+(i+1)*356]
            self.assertEqual(r[:352],item_record(row))
            self.assertEqual(r[324],1)
            self.assertEqual(r[352:],bytes(4))
            self.assertEqual(struct.unpack_from("<ihbbhh",r,300),(row.gold,row.weight,13,0,1,1))
            self.assertEqual(item_record(row,False)[324],0)
        with self.assertRaises(ValueError):add_stock(2252,a,updated)
    def test_restore_tuning_does_not_change_existing_item_bytes(self):
        reviewed_old=(900,1800,2700,3600,900,1800,2700,3600)
        points=(1,3,4,5,2,3,5,7)
        for row,old,score in zip(items(),reviewed_old,points,strict=True):
            self.assertEqual(row.seconds,score*(360 if row.kind=="FOOD" else 270))
            for stock in (False,True):
                self.assertEqual(item_record(row,stock),item_record(replace(row,seconds=old),stock))
    def test_invalid(self):
        a=room(2252,1);b=room(2253,4096)
        for args in [(99,a,b),(2252,room(2252,0),b),(2252,a,room(2253,0)),(2252,a,b[:-1])]:
            with self.assertRaises(ValueError):add_stock(*args)
        # Already claimed command key, nested records and original stock preserved.
        collision=bytearray(352);collision[160:165]=b"bread"
        with self.assertRaises(ValueError):add_stock(2252,a,room(2253,4096,[bytes(collision)]))
if __name__=="__main__":unittest.main()

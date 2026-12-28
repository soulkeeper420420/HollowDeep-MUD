import unittest,struct
from test_merchant_stock import room
from merchant_stock import items,item_record,add_stock
from craft_stock import add_rod,rod
class CraftStock(unittest.TestCase):
    def test_add(self):
        for shop in (2252,1888,1885,2316):
            a=room(shop,1);b=add_stock(shop,a,room(shop+1,4096))
            changed=add_rod(shop,a,b)
            self.assertEqual(struct.unpack_from("<i",changed,488)[0],9)
            self.assertEqual(changed[:488],b[:488])
            self.assertEqual(changed[492:-368],b[492:-12])
            self.assertEqual(changed[-368:-16],item_record(rod()))
            self.assertEqual(changed[-12:],b[-12:])
            with self.assertRaises(ValueError):add_rod(shop,a,changed)
    def test_reject(self):
        a=room(2252,1)
        with self.assertRaises(ValueError):add_rod(2252,a,room(2253,4096))
        stock=[item_record(i) for i in items()]
        stock[0]=bytes(352)
        with self.assertRaises(ValueError):add_rod(2252,a,room(2253,4096,stock))
if __name__=="__main__":unittest.main()

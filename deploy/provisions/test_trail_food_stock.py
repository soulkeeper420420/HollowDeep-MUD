import struct
import unittest
from test_merchant_stock import room
from merchant_stock import SHOP_IDS, add_stock, check_header, item_record, items
from craft_stock import add_rod, rod
from trail_food_stock import add_trail_food, pin, trail_food


def add(shop,a,b):
    return add_trail_food(shop,a,b,shop_sha256=pin(a),depot_sha256=pin(b))


def verify(shop,a,b):
    """Rebuild the reviewed predecessor in memory, then compare exact bytes."""
    predecessor=add_rod(shop,a,add_stock(shop,a,b))
    result=add(shop,a,predecessor)
    count_at=check_header(predecessor,shop+1,False)+4
    count=struct.unpack_from("<i",predecessor,count_at)[0]
    stop=count_at+4+count*356
    assert struct.unpack_from("<i",result,count_at)[0]==count+2
    assert result[:count_at]==predecessor[:count_at]
    assert result[count_at+4:stop]==predecessor[count_at+4:stop]
    assert result[stop:stop+712]==b"".join(item_record(r)+bytes(4) for r in trail_food())
    assert result[stop+712:]==predecessor[stop:]
    return count,result


class TrailStock(unittest.TestCase):
    def test_all_shops(self):
        for shop in SHOP_IDS:
            a=room(shop,1);b=room(shop+1,4096)
            count,result=verify(shop,a,b)
            self.assertEqual(count,9)
            self.assertEqual(struct.unpack_from("<i",result,488)[0],11)
            with self.assertRaises(ValueError):add(shop,a,result)
    def test_predecessor_and_checksum(self):
        a=room(2252,1);b=room(2253,4096)
        old=add_rod(2252,a,add_stock(2252,a,b))
        for candidate in [b,old[:-1],old+b"x",room(2253,4096,[item_record(i) for i in items()])]:
            with self.assertRaises(ValueError):add(2252,a,candidate)
        with self.assertRaises(ValueError):add_trail_food(2252,a,old,shop_sha256="0"*64,depot_sha256=pin(old))
        with self.assertRaises(ValueError):add_trail_food(2252,a,old,shop_sha256=pin(a),depot_sha256="0"*64)
        with self.assertRaises(ValueError):add(2252,room(2252,0),old)
        with self.assertRaises(ValueError):add(99,a,old)
        with self.assertRaises(ValueError):add(2252,a,room(2253,4096,[item_record(i) for i in [*items(),rod(),rod()]]))
    def test_collisions_and_capacity(self):
        a=room(2252,1);prior=[item_record(i) for i in [*items(),rod()]]
        for index,token in [(0,b"Turkey leg"),(0,b"Beef stew"),(160,b"jer"),(180,b"SANDWICH"),(200,b"jerkyroll")]:
            collision=bytearray(352);collision[index:index+len(token)]=token
            with self.subTest(token=token),self.assertRaisesRegex(ValueError,"collision"):
                add(2252,a,room(2253,4096,[*prior,bytes(collision)]))
        # The predecessor exists but a full depot or malformed object/tail is not safe.
        with self.assertRaises(ValueError):add(2252,a,room(2253,4096,prior+[bytes(352)]*70))
        old=bytearray(room(2253,4096,prior));old[492+352]=1
        with self.assertRaises(ValueError):add(2252,a,bytes(old))
    def test_catalog_identity(self):
        rows=trail_food()
        self.assertEqual([(r.key,r.seconds,r.gold,r.weight) for r in rows],[("jerky",360,6,1),("sandwich",1080,14,1)])
        for row in rows:
            stock=item_record(row);owned=item_record(row,False)
            self.assertEqual(stock[:324],owned[:324])
            self.assertEqual(stock[325:],owned[325:])
            self.assertEqual((stock[324],owned[324]),(1,0))
            self.assertEqual(stock[220:300].split(b"\0")[0],b"HDP2:"+row.key.encode())


if __name__=="__main__":unittest.main()

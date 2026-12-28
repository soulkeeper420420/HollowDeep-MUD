"""Exact additional rod stock planner; preserves all eight existing provisions."""
from pathlib import Path
import struct,re
from merchant_stock import SHOP_IDS,Item,check_header,item_record,items,OBJECT_BYTES
CAT=Path(__file__).with_name("craft_items.def")
def rod(path=CAT):
    rows=re.findall(r'^HD_PROVISION_ITEM\("rod","([^"\\]+)","([^"\\]+)",HD_PROVISION_MATERIAL,0,(\d+),(\d+)\)$',path.read_text(encoding="ascii"),re.M)
    if len(rows)!=1:raise ValueError("Missing unique rod entry")
    name,desc,gold,weight=rows[0]
    if int(gold)!=25 or int(weight)!=2:raise ValueError("Unexpected rod tuning")
    return Item("rod",name,desc,"MATERIAL",0,int(gold),int(weight))
def add_rod(shop_id,shop_data,depot_data):
    if shop_id not in SHOP_IDS:raise ValueError("Unapproved shop")
    check_header(shop_data,shop_id,True);p=check_header(depot_data,shop_id+1,False)
    if p+8>len(depot_data):raise ValueError("Truncated depot")
    creatures,count=struct.unpack_from("<ii",depot_data,p)
    if creatures or not 8<=count<80:raise ValueError("Depot inventory changed")
    count_at=p+4;p+=8;old={item_record(i) for i in items()};seen=set()
    for _ in range(count):
        if p+356>len(depot_data) or struct.unpack_from("<i",depot_data,p+352)[0]:raise ValueError("Invalid stock record")
        entry=depot_data[p:p+352]
        if entry in old:
            if entry in seen:raise ValueError("Duplicate provisions")
            seen.add(entry)
        keys=[entry[:80].split(b"\0")[0]]+[entry[160+j*20:180+j*20].split(b"\0")[0] for j in range(3)]
        if entry[220:300].split(b"\0")[0]==b"HDP2:rod" or any(k and (k.startswith(b"rod") or b"rod".startswith(k)) for k in keys):raise ValueError("Rod key collision")
        p+=356
    if seen!=old:raise ValueError("Existing merchant provisions changed")
    t=p
    for _ in range(3):
        if t+4>len(depot_data):raise ValueError("Truncated text")
        n=struct.unpack_from("<i",depot_data,t)[0];t+=4
        if not 0<=n<=65536 or t+n>len(depot_data) or (n and depot_data[t+n-1]!=0):raise ValueError("Invalid text field")
        t+=n
    if t!=len(depot_data):raise ValueError("Unexpected trailing bytes")
    return depot_data[:count_at]+struct.pack("<i",count+1)+depot_data[count_at+4:p]+item_record(rod())+bytes(4)+depot_data[p:]

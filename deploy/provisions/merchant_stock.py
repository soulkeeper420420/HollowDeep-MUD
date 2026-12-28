"""Read-only planner for existing HollowDeep 32-bit native shop depot records.

Returns proposed replacements. An independent operator verifies exact room
pins, backs up every changed file, and installs only under an empty-realm
maintenance gate. This module never modifies a world.
"""
from dataclasses import dataclass
import re
import struct
from pathlib import Path
ROOM_BYTES=480
OBJECT_BYTES=352
EXIT_BYTES=44
CATALOG=Path(__file__).with_name("provision_items.def")
SHOP_IDS=(2252,1888,1885,2316)
ROW=re.compile(r'HD_PROVISION_ITEM\("([a-z]+)","([^"\\]+)","([^"\\]+)",HD_PROVISION_(FOOD|WATER),(\d+),(\d+),(\d+)\)')
@dataclass(frozen=True)
class Item:
    key:str
    name:str
    description:str
    kind:str
    seconds:int
    gold:int
    weight:int

def items(path=CATALOG):
    out=[]
    for line in path.read_text(encoding="ascii").splitlines():
        if line.startswith("/*") or not line.strip():continue
        m=ROW.fullmatch(line)
        if not m:raise ValueError("Invalid catalog entry")
        key,name,description,kind,seconds,gold,weight=m.groups()
        row=Item(key,name,description,kind,int(seconds),int(gold),int(weight))
        if not 0<len(key)<20 or not 0<len(name)<80 or not 0<len(description)<80 or row.seconds not in ((360,720,1080,1440,1800) if row.kind=="FOOD" else (540,810,1350,1890)) or not 0<row.gold<60 or not 0<row.weight<=2:
            raise ValueError("Invalid item bounds")
        out.append(row)
    if len(out)!=8 or len({r.key for r in out})!=len(out) or len({r.name for r in out})!=len(out):raise ValueError("Unexpected catalog")
    return out

def field(value,size):
    raw=value.encode("ascii")
    if not raw or len(raw)>=size or b"\0" in raw:raise ValueError("Invalid native text")
    return raw+bytes(size-len(raw))

def item_record(item,stock=True):
    b=bytearray(OBJECT_BYTES)
    b[:80]=field(item.name,80)
    b[80:160]=field(item.description,80)
    b[160:180]=field(item.key,20)
    b[220:300]=field("HDP2:"+item.key,80)
    struct.pack_into("<ihbbhh",b,300,item.gold,item.weight,13,0,1,1)
    # OPERMT, solely on depot stock. Buy copies with this bit cleared.
    b[324]=1 if stock else 0
    return bytes(b)

def check_header(data,room_id,shop):
    if len(data)<ROOM_BYTES+4 or len(data)>2*1024*1024 or struct.unpack_from("<h",data)[0]!=room_id:raise ValueError("Unexpected room record identity")
    if shop and not data[184]&1:raise ValueError("Room no longer a shop")
    if not shop and not data[185]&16:raise ValueError("Depot lacks no-teleport flag")
    if data[96] or data[97]:raise ValueError("Room level restrictions changed")
    count=struct.unpack_from("<i",data,ROOM_BYTES)[0]
    if not 0<=count<=256 or ROOM_BYTES+4+count*EXIT_BYTES>len(data):raise ValueError("Invalid exit list")
    return ROOM_BYTES+4+count*EXIT_BYTES

def add_stock(shop_id,shop_data,depot_data,catalog=None):
    if shop_id not in SHOP_IDS:raise ValueError("Unapproved shop id")
    check_header(shop_data,shop_id,True)
    pos=check_header(depot_data,shop_id+1,False)
    if pos+8>len(depot_data):raise ValueError("Truncated depot")
    creatures,count=struct.unpack_from("<ii",depot_data,pos)
    if creatures or not 0<=count<=80:raise ValueError("Depot creature or inventory shape changed")
    count_pos=pos+4;pos+=8
    catalog=items() if catalog is None else catalog
    if count+len(catalog)>80:raise ValueError("Too much depot stock")
    # Reject nested stock (not used in reviewed depots). Preserve every byte
    # of existing stock, room header, exit and descriptive data.
    for _ in range(count):
        if pos+OBJECT_BYTES+4>len(depot_data):raise ValueError("Truncated object")
        entry=depot_data[pos:pos+OBJECT_BYTES]
        nested=struct.unpack_from("<i",depot_data,pos+OBJECT_BYTES)[0]
        if nested:raise ValueError("Nested stock not supported")
        if entry[220:225]==b"HDP2:":raise ValueError("Provisions already in depot")
        # Collision in native key selection would make an item unavailable.
        keys=[entry[:80].split(b"\0")[0]]+[entry[160+i*20:180+i*20].split(b"\0")[0] for i in range(3)]
        for item in catalog:
            if any(k.startswith(item.key.encode("ascii")) for k in keys):raise ValueError("Already-used provision key")
        pos+=OBJECT_BYTES+4
    # Validate that the tail is exactly three native text fields.
    t=pos
    for _ in range(3):
        if t+4>len(depot_data):raise ValueError("Truncated text field")
        n=struct.unpack_from("<i",depot_data,t)[0];t+=4
        if not 0<=n<=65536 or t+n>len(depot_data):raise ValueError("Invalid text length")
        if n and depot_data[t+n-1]!=0:raise ValueError("Unterminated native text")
        t+=n
    if t!=len(depot_data):raise ValueError("Unexpected trailing depot data")
    addition=b"".join(item_record(i)+bytes(4) for i in catalog)
    return depot_data[:count_pos]+struct.pack("<i",count+len(catalog))+depot_data[count_pos+4:pos]+addition+depot_data[pos:]

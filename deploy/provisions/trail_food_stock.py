"""Read-only additional food planner for reviewed nine-item depots.

Produces candidate bytes only, requiring exact operator-reviewed SHA-256 pins.
No numeric world template IDs, writes, player saves, or deployment here.
"""
from hashlib import sha256
from pathlib import Path
import struct
from merchant_stock import SHOP_IDS, ROW, Item, check_header, item_record, items
from craft_stock import rod

CAT=Path(__file__).with_name("trail_food_items.def")


def trail_food(path=CAT):
    rows=[]
    for line in path.read_text(encoding="ascii").splitlines():
        if line.startswith("/*") or not line.strip():continue
        match=ROW.fullmatch(line)
        if not match:raise ValueError("Invalid trail food catalog")
        k,n,d,t,seconds,gold,weight=match.groups()
        rows.append(Item(k,n,d,t,int(seconds),int(gold),int(weight)))
    if [(r.key,r.name,r.kind,r.seconds,r.gold,r.weight) for r in rows]!=[
        ("jerky","beef jerky","FOOD",360,6,1),
        ("sandwich","turkey sandwich","FOOD",1080,14,1)]:
        raise ValueError("Unexpected trail food identities or tuning")
    # Validate fixed native field lengths and ASCII before accepting catalog.
    for r in rows:item_record(r)
    return rows


def pin(data):return sha256(data).hexdigest()


def add_trail_food(shop_id,shop_data,depot_data,*,shop_sha256,depot_sha256):
    if shop_id not in SHOP_IDS:raise ValueError("Unapproved shop")
    if pin(shop_data)!=shop_sha256 or pin(depot_data)!=depot_sha256:
        raise ValueError("Reviewed source checksums do not match")
    check_header(shop_data,shop_id,True)
    p=check_header(depot_data,shop_id+1,False)
    if p+8>len(depot_data):raise ValueError("Truncated depot")
    creatures,count=struct.unpack_from("<ii",depot_data,p)
    additions=trail_food()
    if creatures or not 9<=count<=80-len(additions):raise ValueError("Unexpected depot inventory")
    count_at=p+4;p+=8
    prior={item_record(i) for i in [*items(),rod()]};seen=set()
    candidate_tokens={word for r in additions for word in (r.key,*r.name.split())}
    candidate_tokens={w.encode("ascii") for w in candidate_tokens}
    for _ in range(count):
        if p+356>len(depot_data) or struct.unpack_from("<i",depot_data,p+352)[0]:
            raise ValueError("Truncated or nested stock")
        entry=depot_data[p:p+352]
        if entry in prior:
            if entry in seen:raise ValueError("Duplicated predecessor stock")
            seen.add(entry)
        elif entry[220:225]==b"HDP2:":raise ValueError("Unreviewed provision stock or repeat addition")
        # Exact and prefix collisions (both directions, case-insensitive)
        # against all native keys and all display-name words.
        tokens=entry[:80].split(b"\0")[0].lower().split()
        tokens.extend(entry[160+i*20:180+i*20].split(b"\0")[0].lower() for i in range(3))
        if any(k and (k.startswith(t) or t.startswith(k)) for k in tokens for t in candidate_tokens):
            raise ValueError("Trail food name or key collision")
        p+=356
    if seen!=prior:raise ValueError("Existing merchant or rod stock changed")
    t=p
    for _ in range(3):
        if t+4>len(depot_data):raise ValueError("Truncated text")
        n=struct.unpack_from("<i",depot_data,t)[0];t+=4
        if not 0<=n<=65536 or t+n>len(depot_data) or (n and depot_data[t+n-1]!=0):
            raise ValueError("Invalid text field")
        t+=n
    if t!=len(depot_data):raise ValueError("Unexpected trailing depot data")
    records=b"".join(item_record(i)+bytes(4) for i in additions)
    return depot_data[:count_at]+struct.pack("<i",count+len(additions))+depot_data[count_at+4:p]+records+depot_data[p:]

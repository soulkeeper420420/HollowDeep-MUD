"""Local Oceancrest wildlife. Keep services, exits and existing entities intact."""
import struct

# Room, expected street, level, species, keyword, maximum pack, guardian.
STREETS = [
    (1007,"Main Street",1,"Grain sparrow","sparrow",2,""),
    (1012,"Main Street",4,"Market sneak","sneak",1,"Copperthumb"),
    (1117,"Marina Way/Overland Drive Intersection",2,"Wharf skink","skink",2,""),
    (1123,"Marina Way",6,"Bilge scavenger","scavenger",1,"Barnacle Bill"),
    (1094,"Nagaritha Drive/Hafnia Way Intersection",5,"Canal skater","skater",2,""),
    (1095,"Nagaritha Drive",3,"Brick lizard","lizard",1,""),
    (1084,"Golden Dolphin Way",7,"Gilt pickpocket","pickpocket",1,"Coinwhistle"),
    (1029,"Main Street",4,"Cart prowler","prowler",1,""),
    (1055,"Eidenhoft Boulevard",2,"Hedge stoat","stoat",2,""),
    (1076,"Rosecrest Street",8,"Thorn creeper","creeper",2,""),
    (1040,"Oceanview Drive/Hillcrest Drive Intersection",3,"Salt gull","gull",2,""),
    (1068,"Rosecrest Street/Regalia Drive Intersection",6,"Stone drake","drake",1,""),
    (1148,"Regalia Drive",2,"Gutter ferret","ferret",2,""),
    (1135,"Overland Drive",4,"Roadside cur","cur",2,""),
    (1161,"Rosecrest Street",9,"Briar lurker","lurker",1,"Rosefang"),
]


def add_streets(world,writer,files,manifest):
    import outskirts as o
    sizes=manifest["native_layout"]
    table=bytearray(files[o.TABLE])
    o.native.check_builder_ranges(world,[row[0] for row in STREETS])
    streets={}
    number=930
    for n,street,level,wander,key,pack,boss in STREETS:
        name=o.path(n)
        old=o.read_room(world,n)
        _,end=o.native._exits(n,old)
        if (name in files or o.native._name(old[2:82])!=street or any(old[96:104]+old[184:456])
                or struct.unpack_from("<ii",old,end)!=(0,0)):
            raise ValueError(f"Occupied, changed or special street: {n}")
        row=dict(name=street,traffic=42 if pack>1 else 48,interval=300+level*20 if boss else 0)
        for perm in range(1+bool(boss)):
            hp,xp,gold,dice,sides=o.STATS[level-1]
            if perm:
                hp,xp,gold=hp*3//2,xp*7//4,gold*2
            mob=boss if perm else wander
            keyword=boss.lower().split()[-1] if perm else key
            raw=o.stage.emit(writer,"monster",mob,keyword,mob+" watches the passing crowds.",
                level,hp,xp,gold,dice,sides,102-2*level-3*perm,20-level//2-perm,perm,1 if perm else pack)
            offset=number%100*1184
            if len(raw)!=1184 or number>=sizes["monster_max"] or any(table[offset:offset+1184]):
                raise ValueError("Street monster slot unavailable")
            table[offset:offset+1184]=raw
            row["boss" if perm else "wander"]=dict(id=number,name=mob,keyword=keyword,level=level,
                hp=hp,xp=xp,gold=gold,pack=1 if perm else pack)
            number+=1
        fresh=bytearray(old)
        start=sizes["random"]
        struct.pack_into("<10h",fresh,start,*([row["wander"]["id"]]*10))
        fresh[sizes["traffic"]]=row["traffic"]
        if boss:
            base=sizes["perm"]
            struct.pack_into("<h",fresh,base+sizes["misc"],row["boss"]["id"])
            struct.pack_into("<i",fresh,base+sizes["interval"],row["interval"])
        files[name]=bytes(fresh)
        manifest["baseline"][name]=o.native.digest(old)
        manifest["candidate"][name]=o.native.digest(files[name])
        streets[str(n)]=row
    if number!=949 or len(streets)!=15:
        raise ValueError("Unexpected street roster")
    files[o.TABLE]=bytes(table)
    manifest["candidate"][o.TABLE]=o.native.digest(table)
    manifest["streets"]=streets

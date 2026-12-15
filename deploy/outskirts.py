"""World-only Oceancrest outskirts. The four entrances preserve existing room data."""
import argparse
import json
import re
from pathlib import Path
import struct
import tempfile

from test_oceancrest_beginner_hunts import stage, HERE, load

party = load("coast_party", HERE / "stage-party-clans.py")
support = party.support
native = stage.native
WORLD = Path("/srv/hollowdeep/world")
BINARY = "src_3.00/frp.new"
ENGINE = "e874bc50cb14f6543edc0e9132139d32eb3477965545642411504724eaed50f5"
TABLE = "objmon/m09"
FIRST = 8950
END = 8971
# Distinct public city intersections, rather than four adjoining fountain
# paths. Existing streets receive only a named exit: no combat population.
ENTRANCES = {
    "dunes": (1009, "Main Street/Overland Drive Intersection"),
    "piers": (1021, "Eidenhoft/Hillcrest/Marina Intersection"),
    "marsh": (1028, "Main Street/Waterfront Way Intersection"),
    "ruins": (1042, "Oceanview Drive/Regalia Drive Intersection"),
}
# Every step is verified against the actual reviewed native room graph.
ACCESS = {
    "dunes": ("north", "north", "north", "north", "north", "north"),
    "piers": ("north", "northeast", "northeast"),
    "marsh": ("south", "south", "south", "south", "south", "south", "south"),
    "ruins": ("west", "west", "west"),
}

# Room, level, wandering monster, keyword, maximum per arrival, permanent, scene
ROUTES = [
    ("north", "dunes", [
        ("Gullseed Strand",1,"Sand hopper","hopper",3,"","Tiny tracks wind through the oat grass below the dunes."),
        ("Beacon Hollow",2,"Dune beetle","beetle",1,"Brassback","Sunlight flashes off broken signal mirrors half buried in sand."),
        ("Drift Fence",3,"Shore jackal","jackal",2,"","A weathered fence rattles under the weight of old fishing nets."),
        ("Whitecap Bluff",4,"Cliff gull","gull",3,"","Waves burst far below a ledge strewn with empty nests."),
        ("Saltglass Beacon",5,"Beacon prowler","prowler",1,"Wickbane","A blue flame bends in the cracked lantern of a ruined beacon.")]),
    ("east", "piers", [
        ("Netmakers Landing",2,"Dock weasel","weasel",2,"","Fish scales glitter between the knots of a drying seine."),
        ("Swaying Jetty",3,"Jetty skulk","skulk",1,"","Loose boards tip as the tide lifts a sunken skiff."),
        ("Barnacle Slip",4,"Pier crab","crab",3,"Keelpinch","Barnacles crust the runners of a disused boat ramp."),
        ("Pitch Yard",5,"Tar runner","runner",2,"","A trail of black footprints circles the pitch kettles."),
        ("Broken Customs Pier",6,"Harbor rogue","rogue",1,"Lockjaw","Salt has fused the hinges of a customs chest to the pier.")]),
    ("south", "marsh", [
        ("Sedge Landing",5,"Reed viper","viper",2,"","A line of bubbles traces a path through the reeds."),
        ("Mudlark Ford",6,"Mire tick","tick",3,"","The creek parts around a row of mossy stepping stones."),
        ("Sunken Tollhouse",7,"Bog cutpurse","cutpurse",1,"Fenwick","A toll bell clinks inside a cabin sunk to its windows."),
        ("Ghostlight Pools",8,"Marsh wisp","wisp",2,"","Pale lights tremble in pools of still black water."),
        ("Willow Weir",9,"Flood stalker","stalker",1,"Rootmaw","Willow roots grip the rotten stakes of a flooded weir.")]),
    ("west", "ruins", [
        ("Old Breakwater",10,"Ruin scavenger","scavenger",2,"","Chisel marks lead up a stair cut through the sea wall."),
        ("Chain Court",11,"Chain guard","guard",1,"","A rusted chain hangs between two empty guard posts."),
        ("Cinder Stairs",12,"Ash hound","hound",2,"Coalheart","Warm ash spills from a flue beneath the stone steps."),
        ("Vault of Bells",13,"Bell specter","specter",1,"","A muffled peal travels through the floor of the vault."),
        ("Shattered Rampart",14,"Rampart shade","shade",2,"","Moon-white lichen outlines the missing stones in the wall."),
        ("Tempest Crown",15,"Storm sentinel","sentinel",1,"Stormreave","A shattered crown of iron spires draws sparks from the clouds.")])
]
# HP, XP, gold per kill, dice, sides. No aggressive flags.
STATS = [(12,12,3,1,2),(18,19,4,1,3),(25,28,6,1,4),(34,40,8,1,4),
         (44,55,10,1,5),(55,73,13,1,6),(67,94,16,1,6),(80,118,20,1,7),
         (94,145,23,1,8),(110,177,27,2,5),(123,205,31,2,5),(137,237,35,2,6),
         (151,270,39,2,6),(166,306,44,2,7),(180,345,49,2,7)]


def encounters():
    rows, mobs = [], []
    for direction, exit_name, rooms in ROUTES:
        for pos,(name,level,wander,key,pack,boss,scene) in enumerate(rooms):
            number = FIRST+len(rows)
            entry, entry_name = ENTRANCES[exit_name]
            row = dict(number=number, entry=entry, entry_name=entry_name, direction=direction, exit=exit_name,
                       name=name, level=level, scene=scene, back=pos>0, onward=pos+1<len(rooms),
                       traffic=65 if pack==1 else 55, interval=300+level*20 if boss else 0)
            for permanent in range(1+bool(boss)):
                hp,xp,gold,dice,sides=STATS[level-1]
                if permanent:
                    hp=min(200,hp*3//2)
                    xp=min(500,xp*7//4)
                    gold=gold*2
                mob=dict(name=boss if permanent else wander,keyword=boss.lower() if permanent else key,
                         level=level,hp=hp,xp=xp,gold=gold,dice=dice,sides=sides,
                         armor=102-2*level-3*permanent,thaco=20-level//2-permanent,
                         permanent=bool(permanent),pack=1 if permanent else pack,id=901+len(mobs))
                mobs.append(mob)
                row["boss" if permanent else "wander"]=mob
            rows.append(row)
    if (len(rows)!=21 or len(mobs)!=29 or len({m["name"] for m in mobs})!=29 or
            sum(row["wander"]["pack"] > 1 for row in rows) != 12 or
            sum("boss" in row for row in rows) != 8):
        raise ValueError("Encounter inventory changed")
    return rows,mobs


def path(n):
    return f"rooms/r{n:05d}"


def entrance(raw,row,pins):
    n=row["entry"]
    exits,end=native._exits(n,raw)
    if native.digest(raw)!=pins[str(n)] or native._name(raw[2:82])!=row["entry_name"]:
        raise ValueError(f"Approach {n} changed")
    if any(native._name(x[:20])==row["exit"] for x in exits):
        raise ValueError("Duplicate trail exit")
    return raw[:480]+struct.pack("<i",len(exits)+1)+raw[484:end]+native._exit(row["exit"],row["number"])+raw[end:]


def make_room(writer,row,sizes):
    n=row["number"]
    header=bytearray(stage.emit(writer,"room",n,row["name"],row["wander"]["id"],
                                row.get("boss",{}).get("id",0),row["interval"]))
    header[sizes["traffic"]]=row["traffic"]
    edges=[("out",row["entry"])]
    if row["back"]:
        edges.append(("back",n-1))
    if row["onward"]:
        edges.append(("deeper",n+1))
    desc=(row["scene"]+f'\nLevel {row["level"]}. The creatures here wait for you to attack. '
          f'Use out to return to {row["entry_name"]}.')
    texts=[row["name"].encode()+b"\0",desc.encode()+b"\0",b""]
    return (bytes(header)+struct.pack("<i",len(edges))+b"".join(native._exit(*x) for x in edges)
            +bytes(8)+b"".join(struct.pack("<i",len(x))+x for x in texts))


def read_room(world, number):
    return stage.read_candidate_file(world, path(number), native.MAX_ROOM_BYTES)


def access_routes(world):
    """Resolve and pin the bounded street walks without changing town rooms."""
    routes, street_hashes = {}, {}
    for route, (entry, name) in ENTRANCES.items():
        number = 1000
        steps = []
        for direction in ACCESS[route]:
            raw = read_room(world, number)
            street_hashes[path(number)] = native.digest(raw)
            exits, _ = native._exits(number, raw)
            matches = [struct.unpack_from("<h", e, 20)[0] for e in exits
                       if native._name(e[:20]).casefold() == direction]
            if len(matches) != 1 or not 1000 <= matches[0] < 1200:
                raise ValueError(f"Reviewed city walk changed: {number} {direction}")
            origin, origin_name = number, native._name(raw[2:82])
            number = matches[0]
            raw = read_room(world, number)
            street_hashes[path(number)] = native.digest(raw)
            reverse, _ = native._exits(number, raw)
            reverse = [native._name(e[:20]) for e in reverse
                       if struct.unpack_from("<h", e, 20)[0] == origin]
            if len(reverse) != 1:
                raise ValueError(f"Reviewed return walk changed: {number} to {origin}")
            steps.append(dict(direction=direction, room=number,
                              name=native._name(raw[2:82]),
                              return_direction=reverse[0], return_room=origin,
                              return_name=origin_name))
        if number != entry or steps[-1]["name"] != name:
            raise ValueError("Route no longer reaches the reviewed city intersection: " + route)
        routes[route] = steps
    return routes, street_hashes


def plan_world(world, writer, pins):
    """Pure world planning shared by private stage and disposable CI."""
    rows,mobs=encounters()
    if (not isinstance(pins, dict) or set(pins) != {str(n) for n,_ in ENTRANCES.values()}
            or any(not isinstance(v,str) or not re.fullmatch(r"[0-9a-f]{64}",v) for v in pins.values())):
        raise ValueError("Independently review and pin all four current city entrance records")
    if (world/TABLE).exists() or (world/TABLE).is_symlink() or (world/"objmon").is_symlink():
        raise ValueError("Template table occupied")
    routes, street_hashes = access_routes(world)
    if any(street_hashes[path(int(n))] != sha for n,sha in pins.items()):
        raise ValueError("Reviewed entrance pin differs")
    sizes=stage.layout(writer)
    if sizes["monster_max"]<=mobs[-1]["id"] or sizes["room_max"]<END:
        raise ValueError("Native range exceeded")
    stage.scan_monster_references(world,sizes,900)
    native.check_builder_ranges(world,[n for n,_ in ENTRANCES.values()])
    first=rows[0]["entry"]
    files,before=native.plan_reserved_rooms(world,first,FIRST,END,
        lambda data: entrance(data,rows[0],pins),lambda n: make_room(writer,rows[n-FIRST],sizes))
    for row in rows:
        if not row["back"] and row["entry"]!=first:
            name=path(row["entry"])
            raw=read_room(world,row["entry"])
            files[name]=entrance(raw,row,pins)
            before[name]=native.digest(raw)
    records=bytearray(118400)
    for m in mobs:
        desc=(m["name"]+" guards this stretch of the trail." if m["permanent"] else
              ("An " if m["name"][0] in "AEIOU" else "A ")+m["name"].lower()+" watches you warily.")
        raw=stage.emit(writer,"monster",m["name"],m["keyword"],desc,m["level"],m["hp"],
                       m["xp"],m["gold"],m["dice"],m["sides"],m["armor"],m["thaco"],
                       int(m["permanent"]),m["pack"])
        if len(raw)!=1184:
            raise ValueError("Monster layout mismatch")
        start=m["id"]%100*1184
        records[start:start+1184]=raw
    files[TABLE]=bytes(records)
    return files,dict(baseline={k:before.get(k) for k in files},candidate={k:native.digest(v) for k,v in files.items()},
                      native_layout=sizes,rows=rows,entrance_pins=pins,access=routes,street_hashes=street_hashes)


def plan(world,pins,city=False):
    if support.digest(support.regular(world/BINARY))!=ENGINE:
        raise ValueError("Realm build changed")
    with tempfile.TemporaryDirectory() as tmp:
        writer=Path(tmp)/"writer"
        stage.compile_writer(world/"src_3.00",writer)
        files,manifest=plan_world(world,writer,pins)
        if city:
            from oceancrest_streets import add_streets
            add_streets(world,writer,files,manifest)
    return files,dict(manifest,binary=ENGINE)


def verify(world,folder,digest):
    raw=stage.read_candidate_file(folder,"manifest.json",65536)
    if native.digest(raw)!=digest:
        raise ValueError("Manifest checksum mismatch")
    reviewed=json.loads(raw)
    files,manifest=plan(world,reviewed["entrance_pins"],"streets" in reviewed)
    if reviewed!=manifest:
        raise ValueError("Manifest mismatch")
    for k,v in files.items():
        if stage.read_candidate_file(folder,k,native.MAX_ROOM_BYTES)!=v:
            raise ValueError("Candidate mismatch: "+k)
    return manifest


def build(folder,pins,city=False):
    if folder.is_symlink() or folder.exists() or WORLD in folder.resolve().parents:
        raise ValueError("Use a fresh private stage outside the realm")
    files,manifest=plan(WORLD,pins,city)
    if plan(WORLD,pins,city)!=(files,manifest):
        raise ValueError("World changed during staging")
    folder.mkdir(mode=0o700)
    for name,data in files.items():
        dest=folder/name
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes(data)
    raw=json.dumps(manifest,sort_keys=True).encode()
    (folder/"manifest.json").write_bytes(raw)
    print(native.digest(raw),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--entrances",type=Path,required=True,
                        help="Reviewed JSON map of the four entrance room IDs to SHA-256")
    parser.add_argument("--city", action="store_true")
    args=parser.parse_args()
    build(args.output,json.loads(support.regular(args.entrances)),args.city)

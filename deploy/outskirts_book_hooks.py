"""Generate one stable shared native registry from the reviewed outskirts roster.

The original 18-entry book remains byte-for-byte v1. Outskirts tracking
uses an independent file and command namespace. New reward keys do not
match existing set piece keys, while rarity/affix handling is reused.
"""
import json

import outskirts as coast
from rarity_hooks import HERE, once

MODULES = ("global.c", "creature.c")
# (name, key, wear slot, item type, weapon sides, damage bonus, AC)
TRAIL = [
    ("seabreeze cap", "seacap", "HEAD", "ARMOR", 0, 0, 1),
    ("dunewoven gloves", "duneglove", "HANDS", "ARMOR", 0, 0, 2),
    ("driftwood club", "driftclub", "WIELD", "BLUNT", 7, 1, 0),
    ("jetty sandals", "jettysand", "FEET", "ARMOR", 0, 0, 3),
    ("beacon knife", "beaconknife", "WIELD", "SHARP", 8, 1, 0),
    ("tarred bracers", "tarbracer", "ARMS", "ARMOR", 0, 0, 4),
    ("bogsteel dirk", "bogdirk", "WIELD", "THRUST", 8, 2, 0),
    ("willowhide vest", "willowvest", "BODY", "ARMOR", 0, 0, 5),
    ("weirwarden helm", "weirhelm", "HEAD", "ARMOR", 0, 0, 5),
    ("breakwater spear", "breakspear", "WIELD", "POLE", 10, 2, 0),
    ("chaincourt leggings", "chainlegs", "LEGS", "ARMOR", 0, 0, 6),
    ("cinder iron hammer", "cindermaul", "WIELD", "BLUNT", 10, 2, 0),
    ("bellkeeper mantle", "bellmantle", "BODY", "ARMOR", 0, 0, 7),
    ("rampart steel blade", "rampblade", "WIELD", "SHARP", 11, 2, 0),
    ("tempest guard boots", "tempboots", "FEET", "ARMOR", 0, 0, 7),
]
RARE = [
    ("sunlit dune dagger", "sundagger", "WIELD", "THRUST", 7, 2, 0),
    ("mariner seal ring", "sealring", "FINGER", "ARMOR", 0, 0, 3),
    ("ghostlight shawl", "ghostshawl", "BODY", "ARMOR", 0, 0, 5),
    ("stormglass mace", "stormmace", "WIELD", "BLUNT", 11, 3, 0),
]
SIGNATURE = [
    ("Brassback carapace", "brassarmor", "BODY", "ARMOR", 0, 0, 4),
    ("Wickbane lantern charm", "wickcharm", "NECK", "ARMOR", 0, 0, 4),
    ("Keelpinch gauntlets", "keelglove", "HANDS", "ARMOR", 0, 0, 4),
    ("Lockjaw pier sabre", "locksabre", "WIELD", "SHARP", 9, 2, 0),
    ("Fenwick toll ring", "fenring", "FINGER", "ARMOR", 0, 0, 5),
    ("Rootmaw bark shield", "rootshield", "HELD", "ARMOR", 0, 0, 6),
    ("Coalheart warhammer", "coalhammer", "WIELD", "BLUNT", 11, 3, 0),
    ("Stormreave crown", "stormcrown", "HEAD", "ARMOR", 0, 0, 8),
]
DISTRICTS = ("dunes", "piers", "marsh", "ruins")
# Frozen ID order. A future roster change must append through a deliberate
# schema migration, not silently reinterpret old save slots.
NAMES = (
    "Sand hopper", "Dune beetle", "Brassback", "Shore jackal", "Cliff gull",
    "Beacon prowler", "Wickbane", "Dock weasel", "Jetty skulk", "Pier crab",
    "Keelpinch", "Tar runner", "Harbor rogue", "Lockjaw", "Reed viper",
    "Mire tick", "Bog cutpurse", "Fenwick", "Marsh wisp", "Flood stalker",
    "Rootmaw", "Ruin scavenger", "Chain guard", "Ash hound", "Coalheart",
    "Bell specter", "Rampart shade", "Storm sentinel", "Stormreave",
)


def registry():
    rows, mobs = coast.encounters()
    if tuple(m["name"] for m in mobs) != NAMES or tuple(m["id"] for m in mobs) != tuple(range(901,930)):
        raise ValueError("Outskirts Bestiary save identities changed")
    entries=[]
    signature=0
    for row in rows:
        for kind in ("wander","boss"):
            if kind not in row:
                continue
            mob=row[kind]
            entry=(row["number"],mob["level"],int(mob["permanent"]),
                   DISTRICTS.index(row["exit"]),mob["name"],mob["keyword"],
                   signature if mob["permanent"] else -1)
            entries.append(entry)
            signature+=int(mob["permanent"])
    gear=TRAIL+RARE+SIGNATURE
    if len(entries)!=29 or signature!=8 or len({g[1] for g in gear})!=27:
        raise ValueError("Outskirts reward inventory changed")
    if any(len(g[0])+10>=80 or len(g[1])>=20 for g in gear):
        raise ValueError("Outskirts gear exceeds native name/key capacity")
    return entries


def quote(s):
    return json.dumps(s) if isinstance(s,str) else str(s)


def items(name, values):
    return ("static const struct coast_item "+name+"[] = {\n"+
            "".join("    {"+", ".join(quote(v) if i in (0,1) else str(v)
                     for i,v in enumerate(row))+"},\n" for row in values)+"};\n")


def common():
    entries=registry()
    prefix=items("out_trail",TRAIL)+items("out_rare",RARE)+items("out_signature",SIGNATURE)
    return ((HERE/"outskirts_book.inc").read_text()
            .replace("/* GENERATED_ITEMS */",prefix)
            .replace("/* GENERATED_ENTRIES */","".join("    {"+", ".join(map(quote,e))+"},\n" for e in entries)))


def patch(name,text):
    if "out_bestiary(" in text or "out_record_kill(" in text:
        raise ValueError("Outskirts Bestiary already installed")
    if name=="global.c":
        # global.c has the existing book, not the death-reward coast_item type.
        # Define precisely that local layout for displaying reward names.
        marker="static int oc_bestiary(creature *p,cmd *c) {"
        text=once(text,marker,common()+"\n"+marker+
                  '\n    if(c->num>1 && !strcasecmp(c->str[1],"outskirts")) return out_bestiary(p,c);')
        return once(text,
            '    print(fd,"Use bestiary rare, bestiary drops, bestiary rewards or bestiary <keyword>.\\n");',
            '    print(fd,"Use bestiary rare, bestiary drops, bestiary rewards or bestiary <keyword>.\\n");\n'
            '    print(fd,"Use bestiary outskirts for the separate 29-monster collection.\\n");')
    if name!="creature.c":
        raise ValueError("Unexpected native Bestiary module")
    anchor="static void coast_drop(creature *mob, creature *killer)"
    text=once(text,anchor,"#define OC_OUTSKIRTS_KILL\n"+common()+"\n"+anchor)
    return once(text,"    if (!coast_eligible(mob, killer)) return;",
                "    if (out_record_kill(mob,killer)) return;\n"
                "    if (!coast_eligible(mob, killer)) return;")

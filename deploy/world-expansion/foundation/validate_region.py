"""Structural gate for ID-free regional manifests; does not certify gameplay."""
from collections import Counter
import json
from pathlib import Path

TARGETS={
"blackthorn":(50,30,12,12,2,10,20),
"ironreach":(75,42,18,16,2,18,30),
"duskmire":(50,32,14,14,2,25,35),
"emberfall":(75,45,18,18,2,30,45),
"frostveil":(75,42,18,18,2,40,55),
"shattered-citadel":(100,55,24,24,2,50,60)}
REVERSE={"north":"south","south":"north","east":"west","west":"east","northeast":"southwest","southwest":"northeast","southeast":"northwest","northwest":"southeast","up":"down","down":"up"}
def validate(m):
    def require(test,message):
        if not test: raise ValueError(message)
    rooms,local,wandering,perm,apex,low,high=TARGETS[m["region"]]
    require(m["status"]=="commissioning-only" and m["external_connection"] is None,"must be ID-free and disconnected")
    require(m["level_range"]==[low,high],"level range mismatch")
    for records in ("rooms","monsters","items","npcs","quests","learning"):
        keys=[r["key"] for r in m[records]]
        require(len(set(keys))==len(keys),"duplicate "+records)
        require(all("id" not in r and "native_id" not in r for r in m[records]),"native IDs forbidden before capacity approval")
    rr={r["key"]:r for r in m["rooms"]}; ii={r["key"]:r for r in m["items"]}
    require(len(rr)==rooms,"room target mismatch")
    require(20<=len(ii)<=30,"item target mismatch")
    require(Counter(x["kind"] for x in m["monsters"])==Counter(local=local,wandering=wandering,permanent=perm,apex=apex),"population template target mismatch")
    require(m["entry"] in rr and rr[m["entry"]]["safe"],"safe arrival required")
    require(1<=m["zone_cap"]<=250,"zone cap out of bounds")
    for key,r in rr.items():
        require(low<=r["level_min"]<=r["level_max"]<=high and r["title"] and r["description"],"bad room metadata")
        require(r["public_discovery"]=="discovered-only","room discovery leak")
        require((r["safe"] and r["room_cap"]==0) or (not r["safe"] and 1<=r["room_cap"]<=20),"invalid room cap")
        for direction,e in r["exits"].items():
            require(direction in REVERSE and e["to"] in rr,"invalid destination")
            back=rr[e["to"]]["exits"].get(REVERSE[direction])
            require(back is not None and back["to"]==key and back.get("optional")==e.get("optional"),"nonreciprocal exit")
            if "optional" in e: require(bool(e["optional"].get("alternative")) and bool(e["optional"].get("skill")),"class-only shortcut")
    seen={m["entry"]}; pending=[m["entry"]]
    while pending:
        for link in rr[pending.pop()]["exits"].values():
            if "optional" not in link and link["to"] not in seen:
                seen.add(link["to"]);pending.append(link["to"])
    require(seen==set(rr),"normal navigation requires class gate or is disconnected")
    for mob in m["monsters"]:
        kind=mob["kind"]; interval=mob["seconds"]; pack=mob["pack"]
        require(low<=mob["level"]<=high,"monster level out of range")
        require(1<=pack[0]<=pack[1]<=4 and all(x in rr and not rr[x]["safe"] and rr[x]["room_cap"]>=pack[1] for x in mob["habitat"]) and bool(mob["habitat"]),"invalid habitat/pack")
        require(0<=mob["rare_variant_permyriad"]<=100,"rare rate over 1%")
        if kind in ("apex","permanent"):
            require(pack==[1,1] and len(mob["habitat"])==1 and mob["persist_clock"],"fixed populations need persistent independent clocks")
        if kind=="apex":
            require(5<=mob["stat_budget"]["xp_multiplier"]<=8 and 3<=mob["stat_budget"]["gold_multiplier"]<=5,"apex reward range")
            require(interval[0]>=1800 and len(mob["loot"])==1,"apex interval/loot")
        elif kind=="permanent": require(interval[0]>=90,"permanent interval")
        elif pack[1]>1: require(interval[0]>=95,"elite too fast")
        else: require(20<=interval[0]<=interval[1]<=90,"local/wandering interval")
        for loot in mob["loot"]:
            require(loot["item"] in ii and 0<loot["chance_permyriad"]<=10000,"invalid loot")
            if ii[loot["item"]]["rarity"]=="unique":
                require(kind=="apex" and loot["chance_permyriad"]<=50,"signature gear must be scarce and apex-only")
    require(all(not x["expires"] for x in ii.values()),"item expiration forbidden")
    require(all(x["room"] in rr for x in m["npcs"]),"invalid NPC location")
    services={s for n in m["npcs"] for s in n["services"]}
    require({"trainer","merchant","bounties","recovery","food","drink"}.issubset(services),"missing services")
    require(all(q["giver"] in {n["key"] for n in m["npcs"]} for q in m["quests"]),"invalid quest giver")
    require(all(not x["assign_native_id"] for x in m["learning"]),"unverified spell ID assignment")
    for loop in [*m["hunting_loops"]["solo"],*m["hunting_loops"]["party"]]:
        require(len(loop)>=4 and len(set(loop))==len(loop),"invalid hunting route")
        for a,b in zip(loop,loop[1:]):
            require(any(e["to"]==b and "optional" not in e for e in rr[a]["exits"].values()),"hunting route disconnected")
    require(m["website"]["public"]==["region title","recommended levels","services summary"],"potential spoiler leak")
    return {"rooms":len(rr),"combat_templates":len(m["monsters"]),"npc_services":len(m["npcs"]),"items":len(ii),"quests":len(m["quests"]),"learning_proposals":len(m["learning"])}
if __name__=="__main__":
    import sys
    print(json.dumps(validate(json.loads(Path(sys.argv[1]).read_text())),sort_keys=True))

"""One receipt-gated release for the new outskirts world and Bestiary engine.

Default is read-only. Both candidates must be independently reviewed
against the same currently installed native predecessor. No portable
artifact or old single-candidate replay can authorize this update.
"""
import argparse
import json
from pathlib import Path
import re
import tempfile

import outskirts as coast
import stage_outskirts_bestiary as book

party,support=coast.party,coast.support
CHECKS=(
    "all-four-city-routes",
    "all-eight-guardians",
    "natural-pack",
    "native-melee-rewards",
    "legacy-book-preserved",
    "separate-new-kill-records",
    "personal-book-isolation",
    "new-book-restart",
    "permanent-death-timer",
    "single-respawn",
    "all-2900-equipment-rolls",
)


def pin(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-f0-9]{64}",value):
        raise ValueError("Supply independently reviewed SHA-256 pins")
    return value


def review(world,parent,parent_pin,rooms,rooms_pin,engine,engine_pin):
    for value in (parent_pin,rooms_pin,engine_pin):
        pin(value)
    world=world.resolve(strict=True)
    for folder in (rooms,engine):
        resolved=folder.resolve(strict=True)
        if folder.is_symlink() or folder.absolute()!=resolved or any(
                resolved==root or root in resolved.parents for root in
                (world,Path("/srv/hollowdeep"),Path("/var/www"),Path("/etc"),Path("/var/lib/hollowdeep"))):
            raise ValueError("Use canonical private staged candidates outside production")
        support.protected_dir(folder)
    if rooms==engine or rooms in engine.parents or engine in rooms.parents:
        raise ValueError("Keep native and world candidates separate")
    raw=support.regular(engine/"manifest.json")
    if support.digest(raw)!=engine_pin:
        raise ValueError("Native Bestiary manifest checksum mismatch")
    native=book.verify(world,parent,parent_pin,engine)
    if json.loads(raw)!=native:
        raise ValueError("Exact native build manifest differs")
    geometry=coast.verify(world,rooms,rooms_pin)
    if (geometry["binary"]!=coast.ENGINE or
            native["baseline"][coast.BINARY]!=coast.ENGINE or
            set(native["candidate"])&set(geometry["candidate"]) or
            set(native["candidate"])!=book.TARGETS or
            len(geometry["candidate"])!=(41 if "streets" in geometry else 26)):
        raise ValueError("Incompatible world and native predecessors or target inventories")
    if support.regular(engine/"manifest.json")!=raw:
        raise ValueError("Native manifest changed during verification")
    return {"world":geometry,"engine":native,"world_pin":rooms_pin,
            "engine_pin":engine_pin,"parent_pin":parent_pin}


def receipt_for(reviewed):
    return {"status":"passed","test":"outskirts-combined-v1",
            "world_manifest":reviewed["world_pin"],
            "engine_manifest":reviewed["engine_pin"],
            "parent_manifest":reviewed["parent_pin"],
            "binary":reviewed["engine"]["candidate"][coast.BINARY],
            "registry":reviewed["engine"]["registry_sha256"],
            "routes":sorted(reviewed["world"]["access"]),
            "rooms":len(reviewed["world"]["rows"]),
            "checks":list(CHECKS)+(["city-15-streets-4-guardians"] if "streets" in reviewed["world"] else [])}


def verify_receipt(reviewed,receipt,receipt_pin):
    pin(receipt_pin)
    support.protected_dir(receipt.parent)
    raw=support.regular(receipt)
    if support.digest(raw)!=receipt_pin or json.loads(raw)!=receipt_for(reviewed):
        raise ValueError("Combined private replay receipt differs from the exact release")
    if support.regular(receipt)!=raw:
        raise ValueError("Combined replay receipt changed")


def target_manifest(reviewed):
    world,native=reviewed["world"],reviewed["engine"]
    result={key:{**world[key],**native[key]} for key in ("baseline","candidate")}
    if len(result["baseline"])!=(44 if "streets" in world else 29) or set(result["baseline"])!=set(result["candidate"]):
        raise ValueError("Unexpected combined release target inventory")
    return result


def arguments(parser):
    for name in ("parent","rooms","engine"):
        parser.add_argument(name,type=Path)
    for name in ("parent","rooms","engine"):
        parser.add_argument("--"+name+"-sha256",required=True)


def reviewed_args(args,world=coast.WORLD):
    return review(world,args.parent.absolute(),args.parent_sha256,
                  args.rooms.absolute(),args.rooms_sha256,
                  args.engine.absolute(),args.engine_sha256)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    parser.add_argument("receipt",type=Path)
    parser.add_argument("helpers",type=Path)
    parser.add_argument("--receipt-sha256",required=True)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()

    def confirm(world):
        checked=reviewed_args(args,world)
        verify_receipt(checked,args.receipt.absolute(),args.receipt_sha256)
        return checked

    reviewed=confirm(coast.WORLD)
    combined=target_manifest(reviewed)
    if not args.apply:
        print("COMBINED OUTSKIRTS WORLD AND BESTIARY VERIFIED; no installation performed")
        return
    support.protected_dir(args.helpers.absolute())
    # Read and copy only the reviewed target files. The locked native
    # installer re-verifies their hashes, checks an empty realm and creates
    # its own rollback backup before changing the world or executable.
    with tempfile.TemporaryDirectory(prefix="outskirts-combined-",dir=args.engine.absolute().parent) as tmp:
        bundle=Path(tmp)
        for name,digest in combined["candidate"].items():
            source=(args.engine if name in book.TARGETS else args.rooms)/name
            data=support.regular(source)
            if support.digest(data)!=digest:
                raise ValueError("Reviewed candidate bytes changed: "+name)
            dest=bundle/name
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(data)
        raw=json.dumps(combined,sort_keys=True).encode()
        (bundle/"manifest.json").write_bytes(raw)

        def verify_world(world):
            if confirm(world)!=reviewed:
                raise ValueError("Reviewed world or engine changed during activation")

        party.activate(bundle,support.digest(raw),args.helpers.absolute(),
                       targets=set(combined["candidate"]),baseline_binary=coast.ENGINE,
                       journal="oceancrest-outskirts-combined",allow_existing_clans=True,
                       verify_world=verify_world)


if __name__=="__main__":
    main()

"""Stage only the native outskirts collection and loot successor.

The existing private Bestiary executable is the exact predecessor. Actual
outskirts world activation, private combined replay and a separate guarded
installer are still required; this script does not install anything.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

from stage_fatal_hit import items,party,support
import outskirts as coast
import outskirts_book_hooks as hooks

TARGETS={coast.BINARY,*("src_3.00/"+name for name in hooks.MODULES)}


def inputs(world,parent,parent_pin):
    if not re.fullmatch(r"[a-f0-9]{64}",parent_pin):
        raise ValueError("Supply independently reviewed Bestiary predecessor manifest SHA-256")
    support.protected_dir(parent.parent)
    raw=support.regular(parent)
    if support.digest(raw)!=parent_pin:
        raise ValueError("Bestiary predecessor manifest changed")
    baseline=json.loads(raw)
    if (set(baseline["candidate"])!=TARGETS or
            baseline["candidate"][coast.BINARY]!=coast.ENGINE or
            any(party.hash_at(world,name)!=digest for name,digest in baseline["candidate"].items())):
        raise ValueError("Native Bestiary predecessor differs")
    original=items.verify_world(world,baseline)
    updated=dict(original)
    for name in hooks.MODULES:
        updated[name]=hooks.patch(name,original[name].decode("latin1")).encode("latin1")
    if {name for name in updated if original[name]!=updated[name]}!=set(hooks.MODULES):
        raise ValueError("Unexpected native collection edits")
    return original,updated


def verify(world,parent,parent_pin,candidate):
    original,updated=inputs(world,parent,parent_pin)
    if items.sources.snapshot_source(candidate)!=updated:
        raise ValueError("Staged native source inventory differs from reviewed transformation")
    items.validate_binary(candidate/coast.BINARY,world/coast.BINARY)
    before={name:party.hash_at(world,name) for name in TARGETS}
    after={name:party.hash_at(candidate,name) for name in TARGETS}
    if any(value is None for value in after.values()) or any(before[name]==after[name] for name in TARGETS):
        raise ValueError("Incomplete native collection build")
    if inputs(world,parent,parent_pin)!=(original,updated):
        raise ValueError("Native predecessor changed")
    return dict(baseline=before,candidate=after,parent=parent_pin,
                candidate_source_inputs=items.sources.source_hashes(updated),
                registry_sha256=support.digest(hooks.common().encode("ascii")),
                status="staged; installed outskirts world and separate private replay required")


def stage(world,parent,parent_pin,output):
    if output.is_symlink() or output.exists():
        raise ValueError("Use a fresh private staging directory")
    output=output.resolve()
    if any(output==root or root in output.parents for root in
           (world,Path("/srv/hollowdeep"),Path("/var/www"),Path("/etc"),Path("/var/lib/hollowdeep"))):
        raise ValueError("Stage outside production directories")
    original,updated=inputs(world,parent,parent_pin)
    output.mkdir(mode=0o700)
    source=output/"src_3.00"
    source.mkdir(mode=0o700)
    for name,data in updated.items():
        (source/name).write_bytes(data)
    with (output/"build.log").open("xb") as log:
        subprocess.run(["make","-s","-j2","-C",str(source),
                        *(flag+"=1" for flag in party.FLAGS),"frp.new"],
                       check=True,timeout=180,stdout=log,stderr=subprocess.STDOUT)
    result=verify(world,parent,parent_pin,output)
    if inputs(world,parent,parent_pin)!=(original,updated):
        raise ValueError("Native inputs changed during staging")
    raw=(json.dumps(result,sort_keys=True,indent=2)+"\n").encode()
    (output/"manifest.json").write_bytes(raw)
    print("OUTSKIRTS BESTIARY STAGED",support.digest(raw),result["candidate"][coast.BINARY])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--parent-sha256",required=True)
    args=parser.parse_args()
    stage(coast.WORLD,args.parent.absolute(),args.parent_sha256,args.output.absolute())

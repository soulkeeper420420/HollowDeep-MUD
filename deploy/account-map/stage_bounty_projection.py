"""Stage the optional projection against the reviewed public native catalog.
A different private source needs its own independent review, not a relaxed pin.
"""
from pathlib import Path
import argparse
import hashlib

HERE=Path(__file__).resolve().parent
PINS={
    "hollowdeep_bounty.c":"5744b39aaefaf259ed51ed2e1d658e596e55921b4bb8205fe16c10fa663cad29",
    "hollowdeep_bounty.h":"dfd4bd7e9685aa93069319c380345e721b08660202e0fb0a29a1863952502e7d",
}
FILES=("account_bounty.inc","account_bounty_projection.h","account_bounty_projection.inc")
HOOK=b'\n#ifdef HD_CHARACTER_BOUNTIES\n#include "account_bounty_projection.inc"\n#endif\n'

def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Require a regular reviewed source: "+path.name)
    return path.read_bytes()

def stage(source,output):
    source=source.resolve(strict=True)
    output=output.absolute()
    if output.exists() or output.is_symlink() or source==output.resolve() or source in output.resolve().parents:
        raise ValueError("Require fresh output outside source")
    snapshots={}
    for name,sha in PINS.items():
        data=read(source/name)
        if hashlib.sha256(data).hexdigest()!=sha:
            raise ValueError("Native bounty predecessor differs: "+name)
        snapshots[name]=data
    files={"hollowdeep_bounty.c":snapshots["hollowdeep_bounty.c"]+HOOK}
    files.update({name:read(HERE/name) for name in FILES})
    output.mkdir(mode=0o700)
    for name,data in files.items():
        (output/name).write_bytes(data)
    return {name:hashlib.sha256(data).hexdigest() for name,data in files.items()}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    print(stage(args.source,args.output))

"""Prepare a standalone proposed native capacity header. Never edit input in place."""
import argparse
from pathlib import Path
import re
PROPOSED={"CMAX":2048,"OMAX":4096}
def proposed_header(original: str) -> str:
    for macro,new in PROPOSED.items():
        pattern=rf"(?m)^(#define[ \t]+{macro}[ \t]+)1000(?=[ \t]|$)"
        original,count=re.subn(pattern,lambda m:m[1]+str(new),original)
        if count!=1: raise ValueError(f"unexpected {macro} baseline; refuse")
    return original
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    data=proposed_header(a.input.read_text())
    # O_EXCL: refuse to overwrite ANY existing file including the input.
    with a.output.open("x") as f:f.write(data)

"""Generate a public planner catalog from the exact native provisions definitions."""
import argparse,json,re
from pathlib import Path
FILES=('provision_items.def','craft_items.def','trail_food_items.def')
PATTERN=re.compile(r'HD_PROVISION_ITEM\("([a-z][a-z0-9]*)","([^"\\]+)","[^"\\]*",HD_PROVISION_(FOOD|WATER|MATERIAL),(\d+),(\d+),(\d+)\)')
def catalog(source):
    out=[];seen=set()
    for name in FILES:
        for row in (source/name).read_text(encoding='utf-8').splitlines():
            row=row.strip()
            if not row or row.startswith('/*') and row.endswith('*/'):continue
            m=PATTERN.fullmatch(row)
            if not m:raise ValueError('Unrecognized definition in '+name)
            key,label,kind,seconds,gold,weight=m.groups()
            seconds,gold,weight=map(int,(seconds,gold,weight))
            if key in seen or not 0<=seconds<=86400 or not 0<=gold<=1000000 or not 0<=weight<=32767:raise ValueError('Invalid item')
            if (kind=='MATERIAL')!=(seconds==0):raise ValueError('Invalid reserve')
            seen.add(key)
            out.append(dict(key=key,name=label,kind={'FOOD':'food','WATER':'drink','MATERIAL':'material'}[kind],seconds=seconds,gold=gold,weight=weight))
    return (json.dumps(out,indent=2,ensure_ascii=True)+'\n').encode()
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    a=parser.parse_args();a.output.write_bytes(catalog(a.source))

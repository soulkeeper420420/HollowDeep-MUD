"""Read-only staging of the exact preexisting native compare/guide and public page."""
import argparse,hashlib,json,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
DEPLOY=HERE.parent
COMPARE='67286bb67383d1dcc08689bc15d5a0831a019f51d8d4536fccd6bb8c38140293'
def sha(b):return hashlib.sha256(b).hexdigest()
def checked(path,digest):
    if path.is_symlink() or not path.is_file():raise ValueError('Unsafe source')
    b=path.read_bytes()
    if sha(b)!=digest:raise ValueError('Preimage mismatch: '+path.name)
    return b
def once(s,old,new):
    if s.count(old)!=1:raise ValueError('Help source anchor mismatch')
    return s.replace(old,new,1)
def patch_help(s,topics):
    r=next(r for r in topics if r['id']=='equipment')
    row='static const char *const hd_guide_equipment[]={'+','.join(json.dumps(x,ensure_ascii=True) for pair in r['steps'] for x in pair)+',NULL};'
    pattern=r'(?m)^static const char \*const hd_guide_equipment\[\]=\{[^\r\n]*\};$'
    matches=re.findall(pattern,s)
    if len(matches)!=1 or 'compare <item>' in matches[0]:raise ValueError('Equipment guide row drift')
    s=once(s,matches[0],row)
    return once(s,'    if (!strcmp(token[1], "guide")) {',r'''    if (count==2 && !strcmp(token[1], "compare")) {
        print(player->fd,"EQUIPMENT COMPARISON\n");
        print(player->fd,"compare <item> [number] - compare an owned item with its equipped slot(s).\n");
        print(player->fd,"compare <item> [number] with <reference> [number] - compare two visible owned items in the same slot.\n");
        print(player->fd,"Raw stats, base dice, condition and value only; no changes. Use id for restrictions.\n");
        return 0;
    }
    if (!strcmp(token[1], "guide")) {''')
def stage(source,help_sha,site,guide_sha,topics_sha,out):
    if out.exists() or out.is_symlink():raise ValueError('Output must be absent')
    checked(source/'native_compare.inc',COMPARE)
    help_bytes=checked(source/'hollowdeep_help.c',help_sha)
    checked(site/'field-guide.php',guide_sha);checked(site/'field-guide-topics.json',topics_sha)
    topics=(DEPLOY/'help-guide/topics.json').read_bytes()
    newhelp=patch_help(help_bytes.decode(),json.loads(topics)).encode()
    files={'native_compare.inc':(DEPLOY/'party-finder/native_compare.inc').read_bytes(),'hollowdeep_help.c':newhelp,'field-guide.php':(DEPLOY/'help-guide/field-guide.php').read_bytes(),'field-guide-topics.json':topics}
    for n in ('gear-planner.php','gear-planner.js','gear-planner.css'):files[n]=(HERE/n).read_bytes()
    out.mkdir()
    for n,b in files.items():
        with (out/n).open('xb') as f:f.write(b)
    print('GEAR_PLANNER_EXACT_STAGE_OK',json.dumps({n:sha(b) for n,b in files.items()},sort_keys=True))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('source','site','out'):a.add_argument('--'+n,type=Path,required=True)
    for n in ('help-sha','guide-sha','topics-sha'):a.add_argument('--'+n,required=True)
    x=a.parse_args();stage(x.source,x.help_sha,x.site,x.guide_sha,x.topics_sha,x.out)

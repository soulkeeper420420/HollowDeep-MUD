"""Fail-closed exact staging, never install directly or mutate live data."""
import argparse,hashlib,json,re
from pathlib import Path
from catalog import catalog
HERE=Path(__file__).resolve().parent
DEPLOY=HERE.parent
PINS={
 'global.c':'851bbbd34ac6a855862e45e9b7f947f91fa9fe544745a12363a00cc5ddf38943',
 'hollowdeep.c':'00495c093de2c1fd0c9f43cdc9576a90ee674844ed3f4dbecfa19405a06d5c65',
 'hollowdeep_help.c':'0368951e0baeac6a9d5829ca3f1cd04341ec196caa1733fb92db4afeefc986c7',
 'magic1.c':'9f8aa826de77196cf6995021cccf415789d05268e07e666f7a824be450a32cb7'
}
WEB={'field-guide.php':'75b86e46b77e1e37b160546c0efaf20f0722d594644e05e07d113e02639ce2eb','field-guide-topics.json':'d8195c5aa8870e03ee569392c4a5b831a99fd28d45bf13ad96ac1547eaeaaa40'}
NAMES={'spell-planner.php':'spell-planner.php','spell-catalog.json':'spell-catalog.json','spell-planner.js':'assets/spell-planner.js','spell-planner.css':'assets/spell-planner.css'}
def sha(b):return hashlib.sha256(b).hexdigest()
def checked(path,digest):
    if path.is_symlink() or not path.is_file():raise ValueError('Unsafe input '+path.name)
    b=path.read_bytes()
    if sha(b)!=digest:raise ValueError('Preimage mismatch: '+path.name)
    return b
def once(s,old,new):
    if s.count(old)!=1:raise ValueError('Integration anchor mismatch: '+old[:60])
    return s.replace(old,new,1)
def patch(native,topics):
    g=native['global.c']
    if re.search(r'\{\s*"[^"]+"\s*,\s*277\s*,',g) or re.search(r'\{\s*"grimoire"\s*,',g):raise ValueError('Command collision')
    g=once(g,'extern int hd_pack(creature *, cmd *);','extern int hd_pack(creature *, cmd *);\nextern int hd_grimoire(creature *, cmd *);')
    g=once(g,'{ "pack", 276, hd_pack },','{ "pack", 276, hd_pack },\n    { "grimoire", 277, hd_grimoire },')
    n=once((HERE/'native_grimoire.inc').read_text(),'#include "void_catalog.inc"',(HERE/'void_catalog.inc').read_text())
    anchor='int hcommands(creature *player, cmd *command)'
    core=once(native['hollowdeep.c'],anchor,n+'\n'+anchor)
    h=native['hollowdeep_help.c'];row=next(r for r in topics if r['id']=='progress')
    match=re.findall(r'(?m)^static const char \*const hd_guide_progress\[\]=\{[^\r\n]*\};$',h)
    if len(match)!=1:raise ValueError('Progress Guide row mismatch')
    h=once(h,match[0],'static const char *const hd_guide_progress[]={'+','.join(json.dumps(x,ensure_ascii=True) for pair in row['steps'] for x in pair)+',NULL};')
    anchor='    if (count==2 && !strcmp(token[1], "pack")) {'
    h=once(h,anchor,r'''    if (count==2 && !strcmp(token[1], "grimoire")) {
        print(player->fd,"HOLLOWDEEP GRIMOIRE\n");
        print(player->fd,"grimoire [all|earth|wind|fire|water|void|special|mana] [page]\n");
        print(player->fd,"grimoire find <keyword> [page] - search your known spell list.\n");
        print(player->fd,"Base mana check only. Use help magic <spell> for full casting rules.\n");
        return 0;
    }
'''+anchor)
    return {'global.c':g,'hollowdeep.c':core,'hollowdeep_help.c':h}
def stage(source,site,out):
    if out.exists() or out.is_symlink():raise ValueError('Output must be absent')
    native={n:checked(source/n,d).decode() for n,d in PINS.items()}
    for n,d in WEB.items():checked(site/n,d)
    for dst in NAMES.values():
        if (site/dst).exists() or (site/dst).is_symlink():raise ValueError('New website target collision '+dst)
    b,v=catalog(native['global.c'],native['magic1.c'])
    if b!=(HERE/'spell-catalog.json').read_bytes() or v!=(HERE/'void_catalog.inc').read_bytes():raise ValueError('Catalog bytes differ from actual native registry')
    topics=(DEPLOY/'help-guide/topics.json').read_bytes()
    files={n:s.encode() for n,s in patch(native,json.loads(topics)).items()}
    files['field-guide.php']=(DEPLOY/'help-guide/field-guide.php').read_bytes();files['field-guide-topics.json']=topics
    files.update({n:(HERE/n).read_bytes() for n in NAMES})
    out.mkdir()
    for n,b in files.items():
        with (out/n).open('xb') as f:f.write(b)
    print('GRIMOIRE_EXACT_STAGE_OK',json.dumps({n:sha(b) for n,b in files.items()},sort_keys=True))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('source','site','out'):a.add_argument('--'+n,type=Path,required=True)
    x=a.parse_args();stage(x.source,x.site,x.out)

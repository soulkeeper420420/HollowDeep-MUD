"""Prepare a fail-closed exact native/web candidate; never write to source or site."""
import argparse,hashlib,json,re
from pathlib import Path
from catalog import catalog
HERE=Path(__file__).resolve().parent
DEPLOY=HERE.parent
PINS={
 'global.c':'373667bc9a6a526bea33c28d73816ce33edc7f7b5b3dfad2bb2ba45d6fcd52df',
 'hollowdeep_game.c':'fb641275fa64af90a2aa4c867ccef0ab3cbb7bcc992c0f790d489a4a515c24b2',
 'hollowdeep_help.c':'3fb1f28470aa0ea545ffdfb1428750e425b7722f5c3091a43beb1f0b03c24dfc',
 'provision_native.c':'10933eeec62f0fd2fe3ff2ea043a161caec1f75e044e05a844ddca60af0f703b',
}
WEB={'field-guide.php':'517fe33d2dc9da4d119c571541a43fdb7f8599c20d321ec8424c2b1249ee446e','field-guide-topics.json':'d40a3543127a4b90623c1bcf0d8e323cd72d2ab14644ecb2b4a2357636073173'}
def sha(b):return hashlib.sha256(b).hexdigest()
def checked(path,digest):
    if path.is_symlink() or not path.is_file():raise ValueError('Unsafe source '+path.name)
    b=path.read_bytes()
    if sha(b)!=digest:raise ValueError('Preimage mismatch: '+path.name)
    return b
def once(s,old,new):
    if s.count(old)!=1:raise ValueError('Integration anchor mismatch: '+old[:70])
    return s.replace(old,new,1)
def patch(native,topics):
    g=native['global.c']
    if re.search(r'\{\s*"[^"]+"\s*,\s*276\s*,',g) or re.search(r'\{\s*"pack"\s*,',g):raise ValueError('Command collision')
    g=once(g,'extern int hd_compare(creature *, cmd *);','extern int hd_compare(creature *, cmd *);\nextern int hd_pack(creature *, cmd *);')
    g=once(g,'{ "compare", 245, hd_compare },','{ "compare", 245, hd_compare },\n    { "pack", 276, hd_pack },')
    game=once(native['hollowdeep_game.c'],'#include "native_compare.inc"','#include "native_compare.inc"\n\n'+(HERE/'native_pack.inc').read_text())
    h=native['hollowdeep_help.c']
    for topic in ('survival','equipment'):
        row=next(r for r in topics if r['id']==topic)
        pattern=r'(?m)^static const char \*const hd_guide_'+topic+r'\[\]=\{[^\r\n]*\};$'
        matches=re.findall(pattern,h)
        if len(matches)!=1:raise ValueError('Guide row mismatch: '+topic)
        h=once(h,matches[0],'static const char *const hd_guide_'+topic+'[]={'+','.join(json.dumps(x,ensure_ascii=True) for pair in row['steps'] for x in pair)+',NULL};')
    anchor='    if (count==2 && !strcmp(token[1], "compare")) {'
    h=once(h,anchor,r'''    if (count==2 && !strcmp(token[1], "pack")) {
        print(player->fd,"EXPEDITION PACK\n");
        print(player->fd,"pack - visible carried categories, food/drink reserve and load.\n");
        print(player->fd,"pack supplies | pack load | pack worn | pack all [page]\n");
        print(player->fd,"pack weapons|armor|food|drink|craft|magic|containers|lights|keys|other [page]\n");
        print(player->fd,"pack find <keyword> [page] - search your visible carried items.\n");
        print(player->fd,"Raw reserve estimates are not guaranteed travel time. Read-only.\n");
        return 0;
    }
'''+anchor)
    anchor='static void hpv_consume(creature *p,enum hd_provision_kind kind,object *selected,int emergency) {'
    provision=once(native['provision_native.c'],anchor,(HERE/'provision_pack.inc').read_text()+'\n'+anchor)
    return {'global.c':g,'hollowdeep_game.c':game,'hollowdeep_help.c':h,'provision_native.c':provision}
def stage(source,site,out):
    if out.exists() or out.is_symlink():raise ValueError('Output must be absent')
    native={n:checked(source/n,d).decode() for n,d in PINS.items()}
    for n,d in WEB.items():checked(site/n,d)
    names={'pack-planner.php':'pack-planner.php','pack-catalog.json':'pack-catalog.json','pack-planner.js':'assets/pack-planner.js','pack-planner.css':'assets/pack-planner.css'}
    for dst in names.values():
        if (site/dst).exists() or (site/dst).is_symlink():raise ValueError('Already present: '+dst)
    topics=(DEPLOY/'help-guide/topics.json').read_bytes()
    generated=catalog(source)
    if generated!=(HERE/'pack-catalog.json').read_bytes():raise ValueError('Native provision catalog drift')
    files={n:s.encode() for n,s in patch(native,json.loads(topics)).items()}
    files['field-guide.php']=(DEPLOY/'help-guide/field-guide.php').read_bytes()
    files['field-guide-topics.json']=topics
    files.update({n:(HERE/n).read_bytes() for n in names})
    out.mkdir()
    for n,b in files.items():
        with (out/n).open('xb') as f:f.write(b)
    print('EXPEDITION_PACK_EXACT_STAGE_OK',json.dumps({n:sha(b) for n,b in files.items()},sort_keys=True))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('source','site','out'):a.add_argument('--'+n,type=Path,required=True)
    x=a.parse_args();stage(x.source,x.site,x.out)

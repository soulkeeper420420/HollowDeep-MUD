"""Derive only public spell names, realms and base mana from native tables.
No player data, targeting rules or damage formulas are exported."""
import json,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
def table(text,start):
    if text.count(start)!=1:raise ValueError('Native table anchor drift')
    block=text.split(start,1)[1].split('};',1)[0]
    return re.sub(r'/\*.*?\*/|//[^\n]*','',block,flags=re.S)
def catalog(global_text,magic_text):
    spells=table(global_text,'} spllist[] = {')
    rows=re.findall(r'\{\s*"([a-z0-9-]+|@)"\s*,\s*([A-Z0-9_]+|-1)\s*,\s*([a-zA-Z0-9_]+)\s*\}',spells)
    if not rows or rows[-1][:2]!=('@','-1'):raise ValueError('Spell sentinel missing')
    reg={}
    for name,id,fn in rows[:-1]:
        if id in reg or name in [v[0] for v in reg.values()]:raise ValueError('Duplicate native spell')
        reg[id]=(name,fn)
    attacks=table(global_text,'struct osp_t ospell[] = {')
    mana_rows=re.findall(r'\{\s*([A-Z0-9_]+|-1)\s*,\s*([A-Z_]+|0)\s*,\s*(\d+)\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\}',attacks)
    if not mana_rows or mana_rows[-1]!=('-1','0','0'):raise ValueError('Attack sentinel missing')
    out=[]
    for id,realm,cost in mana_rows[:-1]:
        if id not in reg or reg[id][1]!='offensive_spell' or realm not in ('EARTH','WIND','FIRE','WATER') or not 1<=int(cost)<=32767:raise ValueError('Invalid elemental entry')
        out.append(dict(name=reg[id][0],realm=realm.lower(),mana=int(cost)))
    if magic_text.count('static int voidrealm_attack(creature *p, cmd *command, int how, int kind)')!=1:raise ValueError('Void attack anchor changed')
    block=magic_text.split('static int voidrealm_attack(creature *p, cmd *command, int how, int kind)',1)[1].split('int hd_harm(',1)[0]
    m=re.search(r'static const int costs\[\]\s*=\s*\{([0-9, ]+)\};',block)
    n=re.search(r'static const char \*const names\[\]\s*=\s*\{([^}]+)\};',block)
    if not m or not n or 'p->mpcur -= costs[kind]' not in block or 'p->mpcur < costs[kind]' not in block:raise ValueError('Void cost anchor drift')
    costs=[int(x.strip()) for x in m.group(1).split(',')]
    names=re.findall(r'"([a-z0-9-]+)"',n.group(1))
    if len(costs)!=7 or len(names)!=7 or len(set(names))!=7:raise ValueError('Void count mismatch')
    for idx,(name,cost) in enumerate(zip(names,costs)):
        expected='hd_'+name.replace('-','_')
        if (name,expected) not in reg.values() or not 1<=cost<=32767:raise ValueError('Void registration mismatch')
        # Verify actual dispatch selects the corresponding cost, not just the name.
        if not re.search(r'int '+re.escape(expected)+r'\(creature \*p, cmd \*c, int how\)\s*\{\s*return voidrealm_attack\(p, c, how, '+str(idx)+r'\);\s*\}',magic_text):raise ValueError('Void dispatch mismatch '+name)
        out.append(dict(name=name,realm='void',mana=cost))
    if len(out)!=31 or len({r['name'] for r in out})!=31:raise ValueError('Verified attack count mismatch')
    out.sort(key=lambda r:(r['realm'],r['mana'],r['name']))
    source=(json.dumps(out,indent=2)+'\n').encode()
    void=('static const struct {const char *name;int cost;} hdg_void[]={\n'+''.join('    {"%s",%d},\n'%(n,m) for n,m in zip(names,costs))+'};\n').encode()
    return source,void

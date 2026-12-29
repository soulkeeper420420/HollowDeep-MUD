import json,unittest
from pathlib import Path
from catalog import catalog
from stage_update import patch
HERE=Path(__file__).resolve().parent
class Tests(unittest.TestCase):
    def fixture(self):
        data=json.loads((HERE/'spell-catalog.json').read_bytes())
        voids=['harm','drain-mana','drain-soul','shadowbolt','mindflare','voidburn','annihilate']
        names={r['name']:r for r in data}
        g='} spllist[] = {\n'
        a='struct osp_t ospell[] = {\n'
        for i,r in enumerate(data):
            fn='hd_'+r['name'].replace('-','_') if r['realm']=='void' else 'offensive_spell'
            g+='{ "%s", X%d, %s },\n'%(r['name'],i,fn)
            if r['realm']!='void':a+='{ X%d, %s, %d, 1, 2, 3, 1 },\n'%(i,r['realm'].upper(),r['mana'])
        g+='{ "@", -1, 0 }\n};\n'+a+'{ -1, 0, 0, 0, 0, 0, 0 }\n};\n'
        m='static int voidrealm_attack(creature *p, cmd *command, int how, int kind) {\nstatic const int costs[] = {'+', '.join(str(names[n]['mana']) for n in voids)+'};\nstatic const char *const names[] = {'+', '.join('"'+n+'"' for n in voids)+'};\nif (how == CAST && p->mpcur < costs[kind]) return 0;\np->mpcur -= costs[kind];\n}\n'
        for i,n in enumerate(voids):m+='int hd_'+n.replace('-','_')+'(creature *p, cmd *c, int how) { return voidrealm_attack(p, c, how, '+str(i)+'); }\n'
        return g,m
    def test_catalog(self):
        g,m=self.fixture();a,b=catalog(g,m)
        self.assertEqual(a,(HERE/'spell-catalog.json').read_bytes());self.assertEqual(b,(HERE/'void_catalog.inc').read_bytes())
        with self.assertRaises(ValueError):catalog(g,m.replace('how, 1);','how, 0);'))
        with self.assertRaises(ValueError):catalog(g.replace('WIND','UNKNOWN'),m)
        with self.assertRaises(ValueError):catalog(g,m.replace('p->mpcur -= costs[kind];','p->mpcur -= 10;'))
    def test_patch(self):
        native={'global.c':'extern int hd_pack(creature *, cmd *);\n{ "pack", 276, hd_pack },\n','hollowdeep.c':'int hcommands(creature *player, cmd *command)\n','hollowdeep_help.c':'static const char *const hd_guide_progress[]={"old",NULL};\n    if (count==2 && !strcmp(token[1], "pack")) {\n'}
        topics=json.loads((HERE.parent/'help-guide/topics.json').read_bytes());r=patch(native,topics)
        self.assertIn('{ "grimoire", 277, hd_grimoire },',r['global.c']);self.assertIn('hdg_void[]',r['hollowdeep.c']);self.assertNotIn('#include "void_catalog.inc"',r['hollowdeep.c']);self.assertIn('grimoire mana',r['hollowdeep_help.c'])
        with self.assertRaises(ValueError):patch(r,topics)
        with self.assertRaises(ValueError):patch(dict(native,**{'global.c':native['global.c']+'{ "other", 277, fn },'}),topics)
if __name__=='__main__':unittest.main()

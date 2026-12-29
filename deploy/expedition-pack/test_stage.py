import json,tempfile,unittest
from pathlib import Path
from catalog import catalog,FILES
from stage_update import patch
HERE=Path(__file__).resolve().parent
class Tests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(catalog(HERE.parent/'provisions'),(HERE/'pack-catalog.json').read_bytes())
        rows=json.loads((HERE/'pack-catalog.json').read_bytes())
        self.assertEqual(len(rows),len(set(r['key'] for r in rows)))
        self.assertEqual(next(r['seconds'] for r in rows if r['key']=='bread'),360)
        self.assertEqual(next(r['seconds'] for r in rows if r['key']=='water'),540)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for n in FILES:(p/n).write_bytes((HERE.parent/'provisions'/n).read_bytes())
            (p/FILES[0]).write_text('unknown\n')
            with self.assertRaises(ValueError):catalog(p)
    def test_patch(self):
        source={'global.c':'extern int hd_compare(creature *, cmd *);\n{ "compare", 245, hd_compare },\n','hollowdeep_game.c':'#include "native_compare.inc"\n','hollowdeep_help.c':'static const char *const hd_guide_survival[]={"old",NULL};\nstatic const char *const hd_guide_equipment[]={"old",NULL};\n    if (count==2 && !strcmp(token[1], "compare")) {\n','provision_native.c':'static void hpv_consume(creature *p,enum hd_provision_kind kind,object *selected,int emergency) {\n'}
        topics=json.loads((HERE.parent/'help-guide/topics.json').read_bytes())
        result=patch(source,topics)
        self.assertIn('{ "pack", 276, hd_pack },',result['global.c'])
        self.assertIn('int hd_pack(creature',result['hollowdeep_game.c'])
        self.assertIn('EXPEDITION PACK',result['hollowdeep_help.c'])
        self.assertIn('pack supplies',result['hollowdeep_help.c'])
        self.assertIn('hpv_amount(o,p,HD_PROVISION_WATER',result['provision_native.c'])
        with self.assertRaises(ValueError):patch(result,topics)
        with self.assertRaises(ValueError):patch(dict(source,**{'global.c':source['global.c']+'{ "other", 276, h },'}),topics)
if __name__=='__main__':unittest.main()

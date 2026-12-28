import unittest,tempfile,json
from pathlib import Path
from commission_stage import *
S={
    'Makefile':b'OBJECTS = global.o\nfrp.new: $(OBJECTS)\n\tcc $(OBJECTS) -o $@\n',
    'room.c':b'#include "mstruct.h"\nvoid smoke() {\n  hd_bounty_monster_origin(crt_ptr, rom_ptr->perm_mon[i].misc);\n}\n',
    'creature.c':b'#include "mstruct.h"\nvoid smoke() {\n  crt_ptr->hpcur = 0;\n  hd_bounty_kill(party.players[bounty_member], crt_ptr);\n  hd_bounty_monster_forget(crt_ptr);\n}\n',
    'files1.c':b'#include "mstruct.h"\nvoid free_crt() {\n  free(crt_ptr);\n}\n',
}
for p in COMBAT:S[p]=b'#include "mstruct.h"\nvoid smoke() {\n  if(crt_ptr->hpcur < 1) {\n    die(crt_ptr, ply_ptr);\n  }\n}\n'
S['command7.c']=S['command7.c'].replace(b'#include "mstruct.h"',b'#include "hd_player_store.h"')
class StageTest(unittest.TestCase):
    def test_exact_and_opt_in(self):
        for name,raw in S.items():
            transformed=transform(name,raw)
            self.assertIn(MARK,transformed)
            if name=='command7.c':self.assertIn(b'#include "hd_player_store.h"\n#ifdef',transformed)
            self.assertNotIn(b'hd_perm_catalog_object',transformed)
            with self.assertRaises(ValueError):transform(name,transformed)
        self.assertIn(b'ifeq ($(PERM_COMMISSION_PLAYTEST),1)',transform('Makefile',S['Makefile']))
        self.assertIn(b'party.players[perm_member]==att_ptr',transform('creature.c',S['creature.c']))
        self.assertIn(b'#else\n    die(crt_ptr, ply_ptr);',transform('command5.c',S['command5.c']))
    def test_drift(self):
        for name,raw in S.items():
            with self.assertRaises(ValueError):transform(name,b'no anchors')
            with self.assertRaises(ValueError):transform(name,raw+raw)
        with self.assertRaises(ValueError):transform('command5.c',S['command5.c'].replace(b'hpcur < 1',b'hpcur > 1'))
        with self.assertRaises(ValueError):transform('creature.c',S['creature.c'].replace(b'crt_ptr->hpcur = 0;',b''))
    def test_clone_and_conflict(self):
        with tempfile.TemporaryDirectory(prefix='hd-perm-commission-',dir='/tmp') as d:
            root=Path(d);pins={name:sha(v) for name,v in S.items()}
            for name,v in S.items():(root/name).write_bytes(v)
            (root/'hd_perm_policy.c').write_text('collision')
            with self.assertRaises(ValueError):stage(root,pins)
            for name,v in S.items():self.assertEqual((root/name).read_bytes(),v)
            (root/'hd_perm_policy.c').unlink()
            (root/'command5.c').write_bytes(b'changed')
            with self.assertRaises(ValueError):stage(root,pins)
            (root/'command5.c').write_bytes(S['command5.c'])
            changed=stage(root,pins)
            self.assertEqual(set(changed),set(TARGETS)|set(NEW.values()))
            for name,digest in changed.items():self.assertEqual(sha((root/name).read_bytes()),digest)
            self.assertIn(b'#include "hd_perm_origin.h"',(root/'hd_perm_commission.h').read_bytes())
if __name__=='__main__':unittest.main()

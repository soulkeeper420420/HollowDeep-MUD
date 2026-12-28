#!/usr/bin/env python3
"""Add the non-issuing permanent-monster commissioning hooks to a disposable
native source clone. A reviewed private source inventory is required; this
script never installs, restarts, edits world data or enables real rewards."""
import argparse,hashlib,json,re
from pathlib import Path

COMBAT=('command5.c','command7.c','command8.c','magic1.c')
TARGETS=('room.c','creature.c','files1.c','Makefile',*COMBAT)
NEW={
    'policy.c':'hd_perm_policy.c','policy.h':'hd_perm_policy.h',
    'native_origin.c':'hd_perm_origin.c','native_origin.h':'hd_perm_origin.h',
    'native_types.h':'hd_perm_types.h',
    'native_commission.c':'hd_perm_commission.c','native_commission.h':'hd_perm_commission.h',
}
MARK=b'HD_PERM_COMMISSION'
SOURCE=Path(__file__).resolve().parent

def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def once(raw,old,new,label):
    require(raw.count(old)==1,label+': expected one exact anchor')
    return raw.replace(old,new,1)
def header(raw,label):
    anchor=(b'#include "hd_player_store.h"' if label=='command7.c' else b'#include "mstruct.h"')
    if label=='command7.c':require(b'#include "mstruct.h"' not in raw, 'command7.c: alternate header drift')
    return once(raw,anchor,anchor+b'''
#ifdef HD_PERM_COMMISSION
#define HD_PERM_NATIVE_TYPES_H
#include "hd_perm_commission.h"
#endif''',label)
def guarded(raw,expr,insert,label):
    pattern=re.compile(rb'(?m)^([ \t]*)'+expr+rb'[ \t]*$')
    found=list(pattern.finditer(raw));require(len(found)==1,label+': exact anchor count')
    m=found[0]
    value=m.group(0)
    return raw[:m.start()]+value+b'\n#ifdef HD_PERM_COMMISSION\n'+m.group(1)+insert+b'\n#endif'+raw[m.end():]
def transform(name,raw):
    require(MARK not in raw,name+': already commissioned')
    if name=='Makefile':
        old=b'frp.new: $(OBJECTS)'
        chunk=b'''# Isolated proof build only. No reward issuing implementation.
ifeq ($(PERM_COMMISSION_PLAYTEST),1)
CFLAGS += -DHD_PERM_COMMISSION -DHD_PERM_COMMISSION_TRACE
OBJECTS += hd_perm_policy.o hd_perm_origin.o hd_perm_commission.o
endif

'''
        return once(raw,old,chunk+old,name)
    raw=header(raw,name)
    if name=='room.c':
        return guarded(raw,rb'hd_bounty_monster_origin\(crt_ptr, rom_ptr->perm_mon\[i\]\.misc\);',
          b'hd_perm_commission_native_spawn(rom_ptr, crt_ptr, i, rom_ptr->perm_mon[i].misc);',name)
    if name=='creature.c':
        expr=rb'(?m)^([ \t]*)hd_bounty_monster_forget\(crt_ptr\);[ \t]*$'
        matches=list(re.finditer(expr,raw));require(len(matches)==1,'creature.c: exact terminal anchor count')
        match=matches[0];prior=raw[max(0,match.start()-450):match.start()]
        require(b'crt_ptr->hpcur = 0;' in prior and b'hd_bounty_kill(party.players[bounty_member], crt_ptr);' in prior,
          'creature.c: terminal party/HP verification anchor drift')
        insert=b'''
#ifdef HD_PERM_COMMISSION
            {
                int perm_member, perm_credit=0;
                for (perm_member=0; perm_member<party.count; ++perm_member)
                    if (party.players[perm_member]==att_ptr) perm_credit=1;
                hd_perm_commission_native_terminal(crt_ptr, att_ptr, perm_credit);
            }
#endif'''
        return raw[:match.end()]+insert+raw[match.end():]
    if name=='files1.c':
        pattern=re.compile(rb'(?m)^([ \t]*)free\(crt_ptr\);[ \t]*$')
        hits=list(pattern.finditer(raw));require(len(hits)==1,'files1.c: exact free anchor count')
        match=hits[0];require(b'free_crt(' in raw[:match.start()],'files1.c: missing destruction function')
        return raw[:match.start()]+b'#ifdef HD_PERM_COMMISSION\n'+match.group(1)+b'hd_perm_commission_native_free(crt_ptr);\n#endif\n'+raw[match.start():]
    require(name in COMBAT,'Unexpected native file')
    hits=list(re.finditer(rb'(?m)^([ \t]*)die\(crt_ptr, ply_ptr\);[ \t]*$',raw))
    require(len(hits)==1,name+': exact lethal damage call count')
    match=hits[0]
    prior=raw[max(0,match.start()-550):match.start()]
    require(re.search(rb'if\s*\(\s*crt_ptr->hpcur\s*<\s*1\s*\)',prior) is not None,
      name+': direct already-lethal HP proof missing')
    replacement=b'#ifdef HD_PERM_COMMISSION\n'+match.group(1)+b'hd_perm_commission_native_combat(crt_ptr, ply_ptr, die);\n#else\n'+match.group(0)+b'\n#endif'
    return raw[:match.start()]+replacement+raw[match.end():]
def renamed_modules():
    out={}
    for src,dst in NEW.items():
        raw=(SOURCE/src).read_bytes()
        for old,new in NEW.items():
            if old.endswith('.h'):raw=raw.replace(b'#include "'+old.encode()+b'"',b'#include "'+new.encode()+b'"')
        out[dst]=raw
    return out
def stage(root,pins):
    # All input files must be exact reviewed hash matches and distinct from
    # live root. The invoking private operator performs the full source seal.
    require(root.is_dir() and root.resolve()==root and root.parent==Path('/tmp') and root.name.startswith('hd-perm-commission-'), 'Expected fresh /tmp candidate directory')
    require(all(name in pins for name in TARGETS),'Missing reviewed target pin')
    changes={}
    for name in TARGETS:
        p=root/name
        require(p.is_file() and not p.is_symlink(),name+': not regular staged file')
        raw=p.read_bytes();require(sha(raw)==pins[name],name+': baseline hash changed')
        changes[name]=transform(name,raw)
    for name,raw in renamed_modules().items():
        require(not (root/name).exists() and not (root/name).is_symlink(),name+': target exists')
        changes[name]=raw
    # All replacements precomputed, no mutation until every anchor succeeds.
    for name,raw in changes.items():(root/name).write_bytes(raw)
    return {name:sha(raw) for name,raw in changes.items()}
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate',type=Path);parser.add_argument('source_pins',type=Path)
    a=parser.parse_args()
    print(json.dumps(stage(a.candidate,json.loads(a.source_pins.read_text())),sort_keys=True))

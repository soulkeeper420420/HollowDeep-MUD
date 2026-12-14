"""Shared, checked edits for stock and native object paths."""
MODULES = ('command2.c','command3.c','command6.c','command7.c','command8.c','command10.c',
           'creature.c','player.c','magic7.c','dm4.c')

def patch(name, text):
    def edit(a,b,count=1):
        nonlocal text
        if text.count(a)!=count:
            raise ValueError(f'{name}: expected {count} anchors for {a!r}, got {text.count(a)}')
        text=text.replace(a,b)
    def guard(anchor,mask,count=1):
        edit(anchor,'if (hi_mask(obj_ptr) & ('+mask+')) { print(fd,"Item protection prevents that action.\\n"); return 0; }\n        '+anchor,count)
    head='#include "mstruct.h"'
    edit(head,head+'\n#include "hd_item_flags.h"')
    if name=='command2.c':
        guard('del_obj_crt(obj_ptr, ply_ptr);\n\t\tprint(fd, "You drop','HI_FLOOR')
        guard('if(obj_ptr == cnt_ptr) {','HI_CONTAINER')
        for f,mask in [('drop_all_obj(ply_ptr, cnt_ptr);','HI_CONTAINER'),('drop_all_rom(ply_ptr);','HI_FLOOR')]:
            edit(f,'otag *scan;\n            for (scan=ply_ptr->first_obj; scan; scan=scan->next_tag)\n'
                 '                if (hi_mask(scan->obj)&'+mask+') { print(fd,"Protected item carried. Drop individual items.\\n"); return 0; }\n            '+f)
    elif name=='command3.c':
        guard('print(fd, "%I shocks you and you drop it.', 'HI_FLOOR',6)
        for a in ['del_obj_crt(obj_ptr, ply_ptr);\n\t\t\n\t\tswitch(obj_ptr->wearflag)',
                  'ply_ptr->ready[WIELD-1] = obj_ptr;', 'ply_ptr->ready[HELD-1] = obj_ptr;']:
            edit(a,'if (!hi_equip(ply_ptr,obj_ptr)) { print(fd,"Bound or unique equipment restriction.\\n"); return 0; }\n        '+a)
        a='if(obj_ptr->wearflag == NECK) {\n\t\t\t\tif(ply_ptr->ready[NECK1-1])'
        edit(a,'if (!hi_equip(ply_ptr,obj_ptr)) { op=temp; continue; }\n            '+a)
    elif name=='command6.c':
        guard('if(obj_ptr->questnum) chance = 0;', 'HI_TRANSFER')
    elif name=='command7.c':
        guard('gold = obj_ptr->value / 3;', 'HI_SELL|HI_LOCK')
        edit('if(ply_ptr->ready[WIELD-1] &&\n\t   !F_ISSET', 'if(ply_ptr->ready[WIELD-1] && !(hi_mask(ply_ptr->ready[WIELD-1])&HI_FLOOR) &&\n\t   !F_ISSET')
    elif name=='command8.c':
        guard('if(obj_ptr->questnum) {\n\t\tprint(fd, "You can','HI_TRANSFER')
    elif name=='magic7.c':
        guard('if(obj_ptr->questnum) {','HI_TRANSFER')
    elif name=='command10.c':
        guard('for (i=0;i <  5; i++)','HI_TRANSFER')
    elif name=='player.c':
        a='if(obj_ptr->wearflag == NECK) {\n\t\t\t\tif(ply_ptr->ready[NECK1-1])'
        edit(a,'if (!hi_can_equip(ply_ptr,obj_ptr,1)) { op=otemp; continue; }\n            '+a)
        edit('ac = MAX(-127,MIN(127,ac));','ac -= hi_armor(ply_ptr);\n\tac = MAX(-127,MIN(127,ac));')
    elif name=='creature.c':
        edit('if(crt_ptr->ready[WIELD-1] &&\n           !F_ISSET','if(crt_ptr->ready[WIELD-1] && !(hi_mask(crt_ptr->ready[WIELD-1])&HI_DEATH) &&\n           !F_ISSET')
        a='if(att_ptr->type == PLAYER)\n                    add_obj_rom(crt_ptr->ready[i],'
        edit(a,'F_CLR(crt_ptr->ready[i], OWEARS);\n                if(att_ptr->type == PLAYER && !(hi_mask(crt_ptr->ready[i])&HI_DEATH))\n                    add_obj_rom(crt_ptr->ready[i],')
        edit('If you had a weapon, it was dropped where you died.', 'Check your inventory and equipment after death.')
    elif name=='dm4.c':
        guard('strncpy(obj_ptr->use_output,&cmnd->fullstr[i],80);','HI_INVALID')
    return text

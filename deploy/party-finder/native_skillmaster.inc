/* Player-facing preview only, pending the reviewed private ledger adapter.
 * No quotes are issued, no skill or money is changed; no trainer location
 * or points balance is invented. Constants come from the portable policy. */
#include "skillmaster.h"

static int hd_skillmaster_preview(const creature *p,int detailed)
{
    if (!p || p->type != PLAYER || p->fd < 0 || p->fd >= PMAX ||
        p->level < 1 || (unsigned)p->level > HDSM_LEVEL_CAP ||
        p->class < ASSASSIN || p->class > DM) return 0;
    print(p->fd,"SKILLMASTER - PREVIEW ONLY\n");
    print(p->fd,"Permanent learned skills (proposed; not enabled).\n");
    print(p->fd,"Darkvision: level %u, %u points, %u gold.\n",
          HDSM_DARKVISION_LEVEL,HDSM_DARKVISION_COST,HDSM_DARKVISION_GOLD);
    if (detailed) {
        print(p->fd,"Proposed: see in dark rooms without a light source.\n");
        print(p->fd,"Does not overcome blindness or reveal hidden things.\n");
        if (p->class >= CARETAKER) print(p->fd,"Native staff sight uses existing rules.\n");
        else if (p->race == ELF || p->race == DWARF)
            print(p->fd,"Your race already has native sight in darkness.\n");
        else if ((unsigned)p->level < HDSM_DARKVISION_LEVEL)
            print(p->fd,"Your current level is below the proposed minimum.\n");
        else print(p->fd,"Your current level meets the proposed minimum.\n");
        if (p->gold < 0 || (unsigned long)p->gold > INT32_MAX)
            print(p->fd,"Your gold balance cannot be safely compared.\n");
        else if ((unsigned long)p->gold < HDSM_DARKVISION_GOLD)
            print(p->fd,"Your gold is short of the proposed lesson price.\n");
        else print(p->fd,"Your gold meets the proposed lesson price.\n");
    }
    print(p->fd,"Points balance unavailable: training is not enabled.\n");
    print(p->fd,"No lesson, quote, deduction or visibility change occurs.\n");
    if (!detailed) print(p->fd,"Use skills trainer darkvision for details.\n");
    return 0;
}

static int hd_skillmaster_dispatch(const creature *p,int count,char token[5][32])
{
    int named, base;
    if (count < 1) return 0;
    named = strlen(token[0]) >= 6 && !strncmp("skillmaster",token[0],strlen(token[0]));
    if (!named && !(count >= 2 && !strcmp(token[0],"skills") &&
            (!strcmp(token[1],"trainer") || !strcmp(token[1],"learn") ||
             !strcmp(token[1],"confirm") || !strcmp(token[1],"cancel")))) return 0;
    if (!p || p->type != PLAYER || p->fd < 0 || p->fd >= PMAX) return 1;
    base = named ? 1 : 2;
    if (!named && strcmp(token[1],"trainer")) {
        print(p->fd,"Skillmaster purchasing is not enabled. No changes made.\n");
        return 1;
    }
    if (count == base) hd_skillmaster_preview(p,0);
    else if (count == base+1 && !strcmp(token[base],"darkvision"))
        hd_skillmaster_preview(p,1);
    else print(p->fd,"Use skillmaster [darkvision] or skills trainer [darkvision].\n");
    return 1;
}

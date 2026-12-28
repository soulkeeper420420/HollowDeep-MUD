/* Emit one native, permanent, stationary service NPC in the exact ABI.
   No player data or native binary is required. Output is a creature record;
   the separate room planner inserts it only after exact room validation. */
#include "mstruct.h"
#include <stdio.h>
#include <string.h>
int main(void)
{
    creature c;
    if(sizeof c!=1184||sizeof(room)!=480||sizeof(exit_)!=44)return 2;
    memset(&c,0,sizeof c);
    strcpy(c.name,"Sister Veyra");
    strcpy(c.description,"A lantern-robed healer watches over the fountain.");
    strcpy(c.talk,"Ask me for healing: talk healer heal.");
    strcpy(c.key[0],"healer");strcpy(c.key[1],"veyra");strcpy(c.key[2],"hd-healer-v1");
    c.fd=-1;c.level=10;c.type=MONSTER;c.class=CLERIC;c.race=HUMAN;
    c.strength=c.dexterity=c.constitution=c.intelligence=c.piety=12;
    c.hpmax=c.hpcur=40;c.mpmax=c.mpcur=0;
    c.armor=10;c.thaco=20;c.ndice=c.sdice=1;
    c.rom_num=1000;
    F_SET(&c,MPERMT);F_SET(&c,MUNSTL);F_SET(&c,MUNKIL);F_SET(&c,MNOPRE);F_SET(&c,MNRGLD);
    if(fwrite(&c,sizeof c,1,stdout)!=1||fflush(stdout))return 3;
    return 0;
}

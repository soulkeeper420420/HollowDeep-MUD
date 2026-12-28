/* Original permanent service NPC. This hook is called only after normal
   native target resolution and the command dispatcher permission gates. */
static int hd_fountain_healer(creature *p,creature *npc,cmd *c)
{
    ctag *t;
    unsigned count=0;
    room *r=p?p->parent_rom:NULL;
    if(!p||!npc||!c||!r||p->type!=PLAYER||npc->type!=MONSTER||
        p->rom_num!=1000||r->rom_num!=1000||npc->parent_rom!=r||
        strcmp(npc->name,"Sister Veyra")||strcmp(npc->key[0],"healer")||
        strcmp(npc->key[2],"hd-healer-v1")||!F_ISSET(npc,MPERMT)||
        !F_ISSET(npc,MUNKIL)||!F_ISSET(npc,MUNSTL)||
        c->num!=3||c->val[1]!=1||c->val[2]!=1||strcmp(c->str[2],"heal"))return 0;
    if(p->hpcur<=0||p->hpmax<=0||p->mpmax<0||
       F_ISSET(r,RPHARM)||F_ISSET(r,RFIRER)||F_ISSET(r,RWATER)||F_ISSET(r,RPPOIS)) {
        print(p->fd,"Sister Veyra cannot heal you in these conditions.\n");return 1;
    }
    if(p->first_enm)goto combat;
    for(t=r->first_mon;t;t=t->next_tag)if(++count>4096||!t->crt||is_enm_crt(p->name,t->crt))goto combat;
    for(t=r->first_ply;t;t=t->next_tag)if(++count>4096||!t->crt||(t->crt!=p&&is_enm_crt(p->name,t->crt)))goto combat;
    if(p->hpcur>=p->hpmax&&p->mpcur>=p->mpmax) {
        print(p->fd,"Sister Veyra says, \"Your health and mana are already full.\"\n");return 1;
    }
    if(p->hpcur<p->hpmax)p->hpcur=p->hpmax;
    if(p->mpcur<p->mpmax)p->mpcur=p->mpmax;
    print(p->fd,"Sister Veyra restores your health and mana to full, free of charge.\n");
    broadcast_rom(p->fd,p->rom_num,"Sister Veyra tends to %M.",p);
    return 1;
combat:
    print(p->fd,"Sister Veyra will only heal you outside combat.\n");
    return 1;
}

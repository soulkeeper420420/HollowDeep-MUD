/* Included by hollowdeep_game.c. Exact unambiguous inventory keywords only. */
static const char *const hi_names[] = {
    "SOULBOUND","BIND_ON_EQUIP","NODROP","NOSELL","NOTRADE",
    "QUEST_ITEM","SET_PIECE","SALVAGEABLE","UNIQUE_EQUIP","KEPT_ON_DEATH"
};
static void hi_describe(creature *p,const object *o)
{
    unsigned i,m=hi_mask(o);
    if (!m) return;
    if (m==HI_INVALID) { print(p->fd,"Damaged item marks. Ask a DM for help.\n"); return; }
    print(p->fd,"Item marks:");
    for (i=0;i<10;i++) if (m&(1u<<i)) print(p->fd," %s",hi_names[i]);
    print(p->fd,"\n");
    if (m&HI_BOUND) print(p->fd,"Bound to %s.\n",(const char *)hi_record(o)+7);
    if (m&HI_SET) print(p->fd,"Set %d: %d equipped. Two pieces improve AC by 2, four by 5.\n",
                          (int)hi_record(o)[6],hi_pieces(p,hi_record(o)[6]));
}
static int hi_command(creature *p,const cmd *c)
{
    char verb[25],key[25],flag[25],value[25],extra;
    int n,edit;
    unsigned i,m,set,bit;
    otag *t;
    object *o=NULL;
    if (p->type!=PLAYER || F_ISSET(p,PALIAS) || F_ISSET(p,PBLIND) ||
        !memchr(c->fullstr,0,sizeof c->fullstr)) return 0;
    n=sscanf(c->fullstr,"%24s %24s %24s %24s %c",verb,key,flag,value,&extra);
    if (n<1) return 0;
    edit=!strcasecmp(verb,"*itemflag");
    if (edit && p->class<DM) { print(p->fd,"Native DM required.\n"); return 0; }
    if (edit ? n!=4 : (strcasecmp(verb,"salvage") || (n!=2 && n!=3))) goto usage;
    for (t=p->first_obj;t;t=t->next_tag) {
        object *a=t->obj;
        if (strlen(key)>=20 || !a || (F_ISSET(a,OINVIS) && !F_ISSET(p,PDINVI))) continue;
        if (strncasecmp(a->key[0],key,20) && strncasecmp(a->key[1],key,20) &&
            strncasecmp(a->key[2],key,20) && strncasecmp(a->name,key,80)) continue;
        if (o) { print(p->fd,"Multiple matches. Isolate one copy first.\n"); return 0; }
        o=a;
    }
    if (!o) { print(p->fd,"Use an exact carried item keyword.\n"); return 0; }
    m=hi_mask(o);
    if (m==HI_INVALID || !strncmp(o->key[2],"hdartifact-",11) || o->first_obj || F_ISSET(o,OCONTN) || F_ISSET(o,OWEARS) ||
        o->type<0 || (o->type>ARMOR && o->type!=MISC) || !memchr(o->name,0,sizeof o->name)) {
        print(p->fd,"That item cannot be changed.\n"); return 0;
    }
    if (!edit) {
        if (!(m&HI_SALVAGE) || (m&(HI_CONTAINER|HI_KEEP)) || o->questnum || o->special ||
            F_ISSET(o,OCURSE) || F_ISSET(o,OPERM2) || F_ISSET(o,OPERMT) || F_ISSET(o,OTEMPP)) {
            print(p->fd,"That item cannot be salvaged.\n"); return 0;
        }
        if (n==2 || strcasecmp(flag,"confirm")) {
            print(p->fd,"Recycle %s into one metal scrap? Type salvage %s confirm.\n",o->name,key); return 0;
        }
        /* One node becomes one material. No second currency or inventory write. */
        {
            object scrap={0};
            strcpy(scrap.name,"metal scrap"); strcpy(scrap.key[0],"scrap"); strcpy(scrap.key[1],"metal");
            strcpy(scrap.description,"A small piece of reclaimed metal.");
            scrap.type=MISC; scrap.parent_crt=o->parent_crt;
            scrap.weight=o->weight>0 ? 1 : 0;
            *o=scrap;
        }
        print(p->fd,"You recover one metal scrap.\n"); return 0;
    }
    for (i=0;i<10;i++) if (!strcasecmp(flag,hi_names[i])) break;
    if (i==10) goto usage;
    bit=1u<<i; set=m ? hi_record(o)[6] : 0;
    if (!strcasecmp(value,"off")) { m&=~bit; if (bit==HI_SET) set=0; }
    else {
        if (bit==HI_SET) {
            if (o->type!=ARMOR || !o->wearflag || o->wearflag==HELD || o->wearflag==WIELD ||
                strlen(value)>2 || strspn(value,"0123456789")!=strlen(value) || !(set=atoi(value))) goto usage;
        } else if (strcasecmp(value,"on")) goto usage;
        if ((bit&(HI_UNIQUE|HI_BIND)) && !o->wearflag) goto usage;
        if (bit==HI_BOUND) m&=~HI_BIND;
        if (bit==HI_BIND && (m&HI_BOUND)) goto usage;
        m|=bit;
    }
    if (!hi_write(o,m,set,(m&HI_BOUND)?p->name:"")) {
        print(p->fd,"No safe space for marks. Original item unchanged.\n"); return 0;
    }
    print(p->fd,"Updated %s on %s.\n",hi_names[i],o->name);
    hi_describe(p,o);
    return 0;
usage:
    print(p->fd,"salvage <keyword> [confirm] | help identify\n");
    if (p->class>=DM) print(p->fd,"*itemflag <keyword> <flag> on|off (SET_PIECE takes 1-99 or off)\n");
    return 0;
}

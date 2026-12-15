#!/usr/bin/env python3
"""Exercise actual old and new death hooks and collection stores with native headers."""
import argparse
from pathlib import Path
import subprocess
import tempfile

import bestiary_hooks
import hunt_hooks
import outskirts_book_hooks as new
import rarity_hooks

HERE=new.HERE
HARNESS=r'''
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mstruct.h"
static char output[8192];
static int roll,calls,drops;
static object loot;
static void print(int fd,const char *fmt,...) {
    va_list ap;
    size_t n=strlen(output);
    va_start(ap,fmt);
    int used=vsnprintf(output+n,sizeof output-n,fmt,ap);
    va_end(ap);
    assert(used>=0 && (size_t)used<sizeof output-n);
}
static void add_obj_crt(object *o,creature *m) {
    assert(!drops);
    loot=*o;
    drops++;
    free(o);
}
#undef mrand
#define mrand(a,b) (++calls,roll)
#include "candidate.inc"

static creature hero,mob;
static room r;
static etag hit;
static void setup(const struct out_entry *e) {
    memset(&mob,0,sizeof mob);
    mob.type=MONSTER; mob.level=e->level;
    strcpy(mob.name,e->name); strcpy(mob.key[0],e->key);
    r.rom_num=e->room;
    if(e->permanent) F_SET(&mob,MPERMT);
    mob.parent_rom=hero.parent_rom=&r;
    mob.first_enm=&hit;
    strcpy(hit.enemy,hero.name); hit.damage=5;
}
static void kill_at(int chance) {
    output[0]=0;
    drops=calls=0; roll=chance;
    coast_drop(&mob,&hero);
}
static void show(const char *filter,int outskirts) {
    cmd c={0};
    strcpy(c.str[0],"bestiary");
    strcpy(c.str[1],outskirts?"outskirts":filter);
    if(outskirts) strcpy(c.str[2],filter);
    c.num=outskirts?2+!!*filter:1+!!*filter;
    output[0]=0;
    oc_bestiary(&hero,&c);
    assert(strlen(output)<4096);
}
int main(void) {
    struct out_book b;
    struct oc_book old,before;
    char path[80],oldpath[80];
    struct stat st;
    hero.type=PLAYER; hero.class=FIGHTER; hero.hpcur=20;
    strcpy(hero.name,"Trailhero");
    show("",1); assert(strstr(output,"0/29") && strstr(output,"dunes: 0/7"));
    show("",0); assert(strstr(output,"0/18"));
    /* Seed the original book via the real legacy death hook. */
    const struct out_entry rat={8920,1,0,0,"Wharf rat","rat",-1};
    setup(&rat);
    kill_at(100);
    assert(!drops && calls==1 && oc_read(&hero,&old,oldpath) && old.kills[0]==1);
    before=old;
    assert(stat(oldpath,&st)==0 && st.st_size==sizeof old);
    for(int i=0;i<OUT_COUNT;i++) {
        const struct out_entry *e=&out_entries[i];
        setup(e);
        /* Exhaustively enumerate every possible roll for this template.
         * Reward selection is pure; no item is attached or kill recorded. */
        int trail_count=0,rare_count=0,signature_count=0;
        object sample;
        for(int chance=1;chance<=100;chance++) {
            unsigned grade=out_reward(&mob,i,chance,&sample);
            assert(grade==(e->permanent?(chance<=2?4u:0u):
                          chance<=5?2u:chance<=25?1u:0u));
            trail_count+=grade==1;
            rare_count+=grade==2;
            signature_count+=grade==4;
        }
        assert(trail_count==(e->permanent?0:20));
        assert(rare_count==(e->permanent?0:5));
        assert(signature_count==(e->permanent?2:0));
        assert(!out_reward(&mob,i,0,&sample) && !out_reward(&mob,i,101,&sample));
        /* A failed equipment roll still discovers a monster and unlocks
         * titles. Test the roll immediately above the guardian cutoff. */
        kill_at(e->permanent?3:100);
        assert(strstr(output,"discovered") && !drops && calls==1);
        assert(!strstr(output,"New equipment recorded"));
        assert(!!strstr(output,"title unlocked")==!!(i==4||i==11||i==20||i==28));
        assert(out_read(&hero,&b,path) && b.kills[i]==1 && !b.drops[i]);
        show(e->key,1); assert(strstr(output,e->name) && strstr(output,"Kills: 1"));
        assert(strstr(output,"No equipment recorded yet."));
        int rolls[]={e->permanent?2:25,1};
        for(int j=0;j<2;j++) {
            int chance=rolls[j];
            kill_at(chance);
            assert(drops==1 && calls==2 && !strstr(output,"discovered"));
            const struct coast_item *choice=e->permanent?&out_signature[e->signature]:
                      chance==1?&out_rare[e->district]:&out_trail[e->level-1];
            assert(!strcmp(loot.key[0],choice->key));
            assert(oc_grade(&loot)==(e->permanent?3:chance==1?2:1));
            assert(loot.wearflag==choice->slot && loot.type==choice->type);
            show(e->key,1); assert(strstr(output,choice->name));
        }
        assert(out_read(&hero,&b,path) && b.kills[i]==3);
        assert(b.drops[i]==(e->permanent?4:3));
    }
    assert(out_total(&b)==OUT_COUNT);
    show("",1); assert(strstr(output,"29/29") && strstr(output,"Outskirts Chronicler"));
    show("dunes",1); assert(strstr(output,"Brassback") && !strstr(output,"Stormreave"));
    show("drops",1); assert(strstr(output,"Stormreave") && strstr(output,"Signature"));
    show("",0); assert(strstr(output,"1/18") && !strstr(output,"29/29"));
    assert(oc_read(&hero,&old,oldpath) && !memcmp(&old,&before,sizeof old));
    /* Staff, no contribution, invalid identity, wrong room, permanent state,
     * followers and unrelated monsters must not generate new rewards or XP. */
    for(int n=0;n<8;n++) {
        setup(&out_entries[0]);
        if(n==0) hit.damage=0;
        if(n==1) hero.class=CARETAKER;
        if(n==2) r.rom_num=8999;
        if(n==3) strcpy(mob.name,"Other hopper");
        if(n==4) F_SET(&mob,MPERMT);
        if(n==5) F_SET(&mob,MDMFOL);
        if(n==6) mob.level=2;
        if(n==7) hero.hpcur=0;
        kill_at(1);
        assert(!drops && !calls);
        hero.class=FIGHTER; hero.hpcur=20;
        assert(out_read(&hero,&b,path) && b.kills[0]==3);
    }
    strcpy(hero.name,"Otherhero");
    show("",1); assert(strstr(output,"0/29"));
    strcpy(hero.name,"../bad"); assert(!out_read(&hero,&b,path));
    strcpy(hero.name,"Trailhero");
    assert(out_read(&hero,&b,path));
    FILE *f=fopen(path,"wb");
    assert(f && fwrite("bad",1,3,f)==3 && !fclose(f));
    show("",1); assert(strstr(output,"unavailable"));
    setup(&out_entries[2]); kill_at(1);
    assert(drops==1 && strstr(output,"unavailable"));
    assert(!stat(path,&st) && st.st_size==3);
    assert(oc_read(&hero,&old,oldpath) && !memcmp(&old,&before,sizeof old));
    puts("PASS: all 2900 valid equipment rolls, 2% guardian signatures, 29 discoveries, 87 eligible kills, 27 gear definitions, legacy book preserved, invalid and corrupt records refused");
    return 0;
}
'''


def check(headers):
    source=(HERE/"oceancrest_loot.inc").read_text()
    for hooks in (rarity_hooks,hunt_hooks,bestiary_hooks,new):
        source=hooks.patch("creature.c",source)
    source=source.replace("#ifdef OC_BOOK_KILL","#if 1").replace(
        "#else\nstatic const struct oc_entry","static const struct oc_entry")
    source=source.replace("#ifdef OC_OUTSKIRTS_KILL","#if 1").replace(
        "#else\nstatic int out_bestiary","static int out_bestiary")
    # In this unit both native sides are combined. Inject the command-only
    # dispatcher after its definition, with an explicit forward declaration.
    marker="static int oc_bestiary(creature *p,cmd *c) {"
    assert source.count(marker)==1
    source=source.replace(marker,"static int out_bestiary(creature *,cmd *);\n"+marker+
        '\n    if(c->num>1 && !strcasecmp(c->str[1],"outskirts")) return out_bestiary(p,c);')
    original=(HERE/"oceancrest_bestiary.inc").read_text()
    patched=new.patch("global.c",original)
    assert patched.count("return out_bestiary(p,c);")==1
    # Compile the global.c command-side conditional independently too.
    command='#include "mstruct.h"\nvoid print(int,const char *,...);\n'+patched
    with tempfile.TemporaryDirectory(prefix="outskirts-book-") as tmp:
        root=Path(tmp)
        (root/"hollowdeep-data").mkdir()
        (root/"candidate.inc").write_text(source)
        common=["gcc","-m32","-std=gnu99","-I",str(headers),"-I",tmp,"-x","c","-"]
        subprocess.run(common+["-fsyntax-only"],input=command,text=True,check=True,timeout=30)
        subprocess.run(common+["-o",str(root/"check")],input=HARNESS,text=True,check=True,timeout=30)
        subprocess.run([str(root/"check")],cwd=root,check=True,timeout=20)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("headers",type=Path)
    args=parser.parse_args()
    check(args.headers)

"""Produce a read-only staged candidate from an exact independently pinned help source.
Only the existing help function is extended; registered command behavior and ACLs remain intact.
"""
import argparse,hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PUBLIC_NAMES="""help look l score report inventory inv equipment eq skills spells compass map search scan
north south east west up down northeast northwest southeast southwest out go enter open close lock unlock
get take put drop give hold ready wear remove wield identify id examine repair eat drink provisions
fish forage cook crafts bounty party group follow split say tell whisper reply chat emote
kill attack flee cast study learn rest sleep stand sit wait train hclass hprogress remort home
buy sell list trade bank deposit withdraw balance quest quests journal hunt treasure treasurehunt
mount dismount stable ride who time info status prompt title compare inspect
backstab kick bash parry dodge berserk track sneak hide circle steal pick meditate poison pray
quaff recite use read history news sendmail readmail mail ignore afk quit"""
ALLOW=tuple(sorted(set(PUBLIC_NAMES.split())))
def sha(b): return hashlib.sha256(b).hexdigest()
def once(t,old,new):
    if t.count(old)!=1: raise ValueError("Help integration anchor drift: "+old[:75])
    return t.replace(old,new,1)
def cstr(v):
    if not isinstance(v,str) or not v.isascii() or any(ord(c)<32 or ord(c)>126 for c in v):raise ValueError("Only printable ASCII guide text is allowed")
    return json.dumps(v,ensure_ascii=True)
def load_topics():
    rows=json.loads((ROOT/"topics.json").read_text())
    if not isinstance(rows,list) or not 1<=len(rows)<=20:raise ValueError("Invalid guide size")
    seen=set()
    for r in rows:
        if set(r)!={"id","title","category","keywords","summary","steps"} or not re.fullmatch(r"[a-z]{3,20}",r["id"]) or r["id"] in seen:raise ValueError("Invalid guide identity")
        seen.add(r["id"])
        for k in ("title","category","summary"):cstr(r[k])
        if not 1<=len(r["steps"])<=10:raise ValueError("Invalid guide steps")
        for pair in r["steps"]:
            if not isinstance(pair,list) or len(pair)!=2:raise ValueError("Invalid guide step")
            for v in pair:cstr(v)
        if not 1<=len(r["keywords"])<=30:raise ValueError("Invalid guide keywords")
        for v in r["keywords"]:cstr(v)
    return rows
def native_code():
    data=load_topics()
    allowed=",".join(cstr(x) for x in ALLOW)
    lines=['\n/* BEGIN HOLLOWDEEP FIELD GUIDE (generated from reviewed public guide source). */',
           (ROOT/"help_match.h").read_text(),
           'static const char *const hd_help_public_names[]={'+allowed+',NULL};',
           'static int hd_help_public_name(const char *name){size_t i;if(!hd_help_word(name))return 0;for(i=0;hd_help_public_names[i];i++)if(!strcmp(name,hd_help_public_names[i]))return 1;return 0;}',
           'typedef struct {const char *id,*title,*summary; const char *const *steps;} hd_guide_topic;']
    for r in data:
        lines.append('static const char *const hd_guide_'+r["id"]+'[]={'+','.join(cstr(v) for pair in r["steps"] for v in pair)+',NULL};')
    lines.append('static const hd_guide_topic hd_guide_topics[]={')
    for r in data:
        lines.append('{'+','.join(cstr(r[k]) for k in ("id","title","summary"))+',hd_guide_'+r["id"]+'},')
    lines.append('{NULL,NULL,NULL,NULL}};')
    lines.append(r'''
/* Only conservative public allowlisted commands and documented spells are
 * suggested; staff commands never enter this new discovery list. Existing
 * exact lookup and its independent role checks stay unchanged. */
static void hd_help_suggestions(creature *player,const char *query)
{
    hd_help_match out[HD_HELP_LIMIT];size_t count=0,k;int i;char file[160];
    if(!hd_help_word(query)||strlen(query)<2){
        print(player->fd,"Use help suggest <word> or help guide.\n");return;
    }
    for(i=0;i<1024&&cmdlist[i].cmdno;i++){
        const char *name=cmdlist[i].cmdstr;
        int n=cmdlist[i].cmdno;
        if(!hd_help_public_name(name)||n<1||n==89||n==92||n==93||n==94||n==95||n==HD_LOG_COMMAND||(n>=101&&n<=149)||(n>=261&&n<=264)||hd_help_score(query,name)==HD_HELP_NO_SCORE)continue;
        snprintf(file,sizeof file,"%s/help.%d",DOCPATH,n);
        if(access(file,R_OK)==0)hd_help_offer(out,&count,query,name,0);
    }
    for(i=0;i<1024&&spllist[i].splno!=-1;i++){
        const char *name=spllist[i].splstr;int n=spllist[i].splno;
        if(n<0||hd_help_score(query,name)==HD_HELP_NO_SCORE)continue;
        snprintf(file,sizeof file,"%s/spell.%d",DOCPATH,n);
        if(access(file,R_OK)==0)hd_help_offer(out,&count,query,name,1);
    }
    for(k=0;hd_guide_topics[k].id;k++)hd_help_offer(out,&count,query,hd_guide_topics[k].id,2);
    if(!count){print(player->fd,"No close public help topics. Try help search <text> or help guide.\n");return;}
    print(player->fd,"FIELD GUIDE — possible matches:\n");
    for(k=0;k<count;k++){
        if(out[k].kind==2)print(player->fd,"  help guide %s (field guide)\n",out[k].name);
        else print(player->fd,"  help %s (%s)\n",out[k].name,out[k].kind==1?"spell":"command");
    }
    print(player->fd,"Choose a topic explicitly; suggestions never execute commands.\n");
}
static void hd_guide_show(creature *player,const char *topic)
{
    size_t i,k;
    if(!topic){
        print(player->fd,"HOLLOWDEEP ADVENTURER'S FIELD GUIDE\n");
        for(i=0;hd_guide_topics[i].id;i++)print(player->fd,"  help guide %-10s %s\n",hd_guide_topics[i].id,hd_guide_topics[i].title);
        print(player->fd,"For specific help, use help <command> or help suggest <word>.\n");
        return;
    }
    for(i=0;hd_guide_topics[i].id;i++)if(!strcmp(topic,hd_guide_topics[i].id)){
        const hd_guide_topic *t=&hd_guide_topics[i];
        print(player->fd,"%s\n%s\n",t->title,t->summary);
        for(k=0;t->steps[k];k+=2)print(player->fd,"  %s — %s\n",t->steps[k],t->steps[k+1]);
        print(player->fd,"Back to topics: help guide\n");return;
    }
    print(player->fd,"Unknown guide topic. Try help guide for the topic list.\n");
}
/* END HOLLOWDEEP FIELD GUIDE */
'''.replace("—","-"))
    return "\n".join(lines)+"\n"
def stage(src):
    if "BEGIN HOLLOWDEEP FIELD GUIDE" in src:raise ValueError("Already staged")
    a=src.index("int help(creature *player, cmd *command)")
    # The independently pinned implementations close this top-level function at an
    # unindented brace; never edit unrelated staff functions or their help strings.
    b=src.index('\n}\n',a)+3
    part=src[a:b]
    part=once(part,"if (count < 2) goto usage;",'''if (count < 2) goto usage;
    if (!strcmp(token[1], "guide")) {
        if (count>3) goto usage;
        hd_guide_show(player,count==3?token[2]:NULL);return 0;
    }
    if (!strcmp(token[1], "suggest")) {
        if (count!=3) goto usage;
        hd_help_suggestions(player,token[2]);return 0;
    }''')
    if part.count("help <command> | help commands <page> | help search <text> [page]")==1:
        part=once(part,"help <command> | help commands <page> | help search <text> [page]","help <command> | help guide | help suggest <word>\\nhelp commands <page> | help search <text> [page]")
    else:
        part=once(part,"help <command> | help commands [page] | help search <text> [page]","help <command> | help guide | help suggest <word>\\nhelp commands [page] | help search <text> [page]")
    part=once(part,'if (found > 1) { print(player->fd, "Command is not unique. Use help search %s.\\n", token[1]); return 0; }',
                      'if (found > 1) { print(player->fd, "Command is not unique.\\n"); hd_help_suggestions(player,token[1]); return 0; }')
    part=once(part,'print(player->fd, found ? "Spell name not unique.\\n" : "No matching command or spell. Use help search <text>.\\n");',
                      'print(player->fd, found ? "Spell name not unique.\\n" : "No exact command or spell match.\\n");\n    hd_help_suggestions(player,token[1]);')
    if part.count("help [command] | commands [page] | social [page] | search <text> [page]")==1:
        part=once(part,"help [command] | commands [page] | social [page] | search <text> [page]","help [command] | guide [topic] | suggest <word> | commands [page] | social [page] | search <text> [page]")
    else:
        part=once(part,"help [command] | help topics | help commands [page]","help [command] | help guide [topic] | help suggest <word>\\nhelp topics | help commands [page]")
    return src[:a]+native_code()+part+src[b:]
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--source",type=Path,required=True);ap.add_argument("--sha",required=True);ap.add_argument("--out",type=Path,required=True);a=ap.parse_args()
    if a.source.is_symlink() or not a.source.is_file() or a.out.exists() or a.out.is_symlink():raise ValueError("Unsafe staging path")
    raw=a.source.read_bytes()
    if sha(raw)!=a.sha:raise ValueError("Pinned native help preimage mismatch")
    result=stage(raw.decode("utf-8")).encode("utf-8")
    with a.out.open("xb") as f:f.write(result)
    print("HELP_FIELD_GUIDE_EXACT_STAGE_OK",sha(result))
if __name__=="__main__":main()

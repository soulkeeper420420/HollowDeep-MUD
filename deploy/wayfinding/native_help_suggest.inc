#include "wayfinding_policy.h"
/* Explicitly public player commands only. Never enumerate role tools, staff
   aliases or social commands as typo suggestions, even for administrators.
   Commands that lack an actual help page are omitted. */
static int hd_way_public_help(const char *name,int id)
{
    static const char *const names[]={
        "north","south","east","west","up","down","look","examine","inventory",
        "get","take","drop","put","wear","remove","equipment","hold","wield",
        "ready","help","health","score","information","who","whois","follow",
        "lose","group","party","track","peek","attack","kill","search","emote",
        "hide","go","enter","open","close","unlock","lock","pick","steal","flee",
        "cast","study","learn","read","recite","list","buy","sell","value","cost",
        "backstab","train","give","repair","time","circle","bash","save","talk",
        "drink","quaff","eat","welcome","turn","bribe","haste","pray","prepare",
        "use","sneak","teach","purchase","selection","trade","charm","meditate",
        "hcommands","huntguide","hclass","hquest","hprofile","hstance","spells",
        "skills","cooldowns","hclan","hparty","report","home","hhome","hprogress",
        "journal","identify","showid","compare","salvage","firststeps","compass",
        "provisions","crafts","fish","forage","cook","mount","remort"
    };
    size_t i;
    if(id<=0||!name)return 0;
    for(i=0;i<sizeof names/sizeof names[0];i++)if(!strcmp(name,names[i]))return 1;
    return 0;
}
static void hd_way_help_suggest(creature *player,const char *query,int spell_only)
{
    hd_way_suggestions list={{{0,0}},0};
    char path[160];
    int i;
    unsigned n;
    if(!hd_way_topic(query))return;
    if(!spell_only)for(i=0;cmdlist[i].cmdno;i++) {
        if(!hd_way_public_help(cmdlist[i].cmdstr,cmdlist[i].cmdno)||cmdlist[i].cmdstr[0]=='*')continue;
        snprintf(path,sizeof path,"%s/help.%d",DOCPATH,cmdlist[i].cmdno);
        if(!access(path,R_OK))hd_way_suggest_add(&list,query,cmdlist[i].cmdstr);
    }
    for(i=0;spllist[i].splno!=-1;i++) {
        snprintf(path,sizeof path,"%s/spell.%d",DOCPATH,spllist[i].splno);
        if(!access(path,R_OK))hd_way_suggest_add(&list,query,spllist[i].splstr);
    }
    if(!list.count)return;
    print(player->fd,"Did you mean: ");
    for(n=0;n<list.count;n++)print(player->fd,"%s%s",n?", ":"",list.row[n].name);
    print(player->fd,"? Try help %s.\n",list.row[0].name);
}

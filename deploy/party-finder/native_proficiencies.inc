/* Read-only inspection of the existing native combat proficiency curves.
 * The public curves narrow raw values to int and interpolate in long.
 * Keep the 32-bit intermediate multiplication in the reviewed safe range.
 * Never silently clamp or rewrite the player's stored points. */
#include <limits.h>
extern int profic(creature *, int);
extern int mprofic(creature *, int);
extern int mod_profic(creature *);
#define HD_PROF_SAFE_MAX 200000000L
#ifdef HD_PROFICIENCY_VOID
/* Enable only after reviewing the private Void reader and native formula. */
extern long hd_voidrealm_xp(creature *);
#endif
static int hd_prof_value(creature *p,int magical,int index,long raw)
{
    if(raw<0 || raw>HD_PROF_SAFE_MAX) return -1;
    return magical?mprofic(p,index):profic(p,index);
}
static void hd_prof_row(creature *p,const char *name,int magical,int index,long raw,int active)
{
    char line[140];
    int percent=hd_prof_value(p,magical,index,raw);
    if(percent<0)
        snprintf(line,sizeof line,"  %-7s %ld points | %% unavailable%s\n",name,raw,active?" *":"");
    else
        snprintf(line,sizeof line,"  %-7s %ld points | %d%%%s\n",name,raw,percent,active?" *":"");
    print(p->fd,"%s",line);
}
int hd_proficiencies(creature *p,cmd *command)
{
    static const char *weapon[]={"Sharp","Thrust","Blunt","Pole","Missile"};
    static const char *realm[]={"Earth","Wind","Fire","Water"};
    char token[5][32],line[128];
    int count,i,active=BLUNT;
    if(!p||p->type!=PLAYER||p->fd<0||p->fd>=PMAX)return 0;
    if(!command)return 0;
    count=words(command,token);
    if(count!=1 || strlen(token[0])<4 || strncmp("proficiencies",token[0],strlen(token[0]))) {
        print(p->fd,"Usage: proficiencies (your own weapon and magic progress).\n");
        return 0;
    }
    if(p->class<ASSASSIN||p->class>DM) {
        print(p->fd,"Proficiencies unavailable for this class.\n");return 0;
    }
    if(p->ready[WIELD-1]&&p->ready[WIELD-1]->type>=SHARP&&p->ready[WIELD-1]->type<=MISSILE)
        active=p->ready[WIELD-1]->type;
    print(p->fd,"YOUR COMBAT PROFICIENCIES\nWeapon skills (* active):\n");
    for(i=SHARP;i<=MISSILE;i++)hd_prof_row(p,weapon[i],0,i,p->proficiency[i],i==active);
    /* Do not call the legacy modifier for malformed negative weapon type. */
    if((!p->ready[WIELD-1] || p->ready[WIELD-1]->type>=0) &&
        hd_prof_value(p,0,active,p->proficiency[active])>=0) {
        snprintf(line,sizeof line,"  Active style: %s | accuracy bonus: +%d\n",weapon[active],mod_profic(p));
        print(p->fd,"%s",line);
    } else print(p->fd,"  Active accuracy bonus unavailable.\n");
    print(p->fd,"Magic realms:\n");
    for(i=EARTH;i<=WATER;i++)hd_prof_row(p,realm[i-1],1,i,p->realm[i-1],0);
#ifdef HD_PROFICIENCY_VOID
    hd_prof_row(p,"Void",1,VOID_REALM,hd_voidrealm_xp(p),0);
#else
    print(p->fd,"  Void: not available in this native build.\n");
#endif
    print(p->fd,"Points and percentages use existing class-based native curves.\n");
    print(p->fd,"Accuracy bonus is the proficiency component, not hit chance.\n");
    return 0;
}

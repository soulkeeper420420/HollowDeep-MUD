/* Include only in the native command dispatcher after its normal declarations. */
#include "wayfinding_policy.h"
static int hd_way_rewrite_exit(creature *player,cmd *command)
{
    char word[20];
    xtag *xp;
    hd_way_exit_match matches={0,0}; unsigned count=0;
    if(!player||player->type!=PLAYER||!player->parent_rom||!command||command->num!=1||
       !hd_way_exit_word(command->fullstr,sizeof command->fullstr,command->str[0],word))return 0;
    for(xp=player->parent_rom->first_ext;xp;xp=xp->next_tag) {
        if(++count>4096||!xp->ext||!memchr(xp->ext->name,0,sizeof xp->ext->name))return 0;
        hd_way_exit_add(&matches,word,xp->ext->name,sizeof xp->ext->name,
            F_ISSET(xp->ext,XSECRT)||F_ISSET(xp->ext,XNOSEE)||F_ISSET(xp->ext,XINVIS));
    }
    if(!hd_way_exit_unique(&matches))return 0;
    memset(command,0,sizeof *command);
    command->num=2;
    strcpy(command->str[0],"go");
    strcpy(command->str[1],word);
    command->val[0]=command->val[1]=1;
    snprintf(command->fullstr,sizeof command->fullstr,"go %s",word);
    return 1;
}

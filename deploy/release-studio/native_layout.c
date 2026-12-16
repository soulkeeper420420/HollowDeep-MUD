/* Trusted compiler probe; prints only ABI metadata, never reads game records. */
#include <stdio.h>
#include <stddef.h>
#include "mstruct.h"
#define FIELD(t,f) printf("\"%s\":[%u,%u],", #f, (unsigned)offsetof(t,f), (unsigned)sizeof(((t*)0)->f))
#define END printf("\"end\":0}")
int main(void) {
    unsigned int one=1;
    if (*(unsigned char*)&one!=1 || sizeof(void*)!=4 || sizeof(long)!=4 ||
        sizeof(room)!=480 || sizeof(exit_)!=44 || sizeof(creature)!=1184 ||
        sizeof(object)!=352 || sizeof(struct lasttime)!=12 ||
        MFILESIZE!=100 || OFILESIZE!=100) return 2;
    printf("{\"version\":1,\"room_max\":%d,\"monster_max\":%d,\"item_max\":%d,\"slots\":100,\"monster_type\":%d,\"scroll_type\":%d,\"spell_slots\":%u,",
           RMAX,CMAX,OMAX,MONSTER,SCROLL,(unsigned)sizeof(((creature*)0)->spells)*8);
    printf("\"room\":{"); FIELD(room,random); FIELD(room,perm_mon); FIELD(room,perm_obj); END;
    printf(",\"timer\":{"); FIELD(struct lasttime,misc); END;
    printf(",\"monster\":{"); FIELD(creature,name); FIELD(creature,type); FIELD(creature,level);
    FIELD(creature,hpcur); FIELD(creature,hpmax); FIELD(creature,mpcur); FIELD(creature,mpmax);
    FIELD(creature,experience); FIELD(creature,gold); FIELD(creature,ndice); FIELD(creature,sdice);
    FIELD(creature,strength); FIELD(creature,dexterity); FIELD(creature,constitution);
    FIELD(creature,intelligence); FIELD(creature,piety); FIELD(creature,carry); END;
    printf(",\"item\":{"); FIELD(object,name); FIELD(object,type); FIELD(object,weight);
    FIELD(object,value); FIELD(object,ndice); FIELD(object,sdice); FIELD(object,magicpower); END;
    puts("}"); return 0;
}

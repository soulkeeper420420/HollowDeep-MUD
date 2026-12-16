/* Bounded read-only reference inspection for saved native data.
 * Never call load_rom/load_crt/load_obj, deserialize linked lists, or use
 * serialized pointers. A page is not a complete reference/rename audit. */
#ifndef HD_DM_REFS_H
#define HD_DM_REFS_H
#define HD_REF_PAGE 50

/* 1 = header read; 0 = missing file/record; -1 = unverified. */
static int hd_ref_read(int dir,const char *name,void *record,size_t width,
                       unsigned index,unsigned slots,size_t minimum)
{
    struct stat st;
    int fd;
    ssize_t n;
    off_t offset=(off_t)index*width;
    fd=openat(dir,name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    if (fd<0) return errno==ENOENT?0:-1;
    if (fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size<0) {
        close(fd); return -1;
    }
    if (slots) {
        if (st.st_size>(off_t)(slots*width) || st.st_size%(off_t)width) {
            close(fd); return -1;
        }
        if (st.st_size<offset+(off_t)width) {
            close(fd); return 0;
        }
    } else if (st.st_size<(off_t)minimum) {
        close(fd); return -1;
    }
    do { n=pread(fd,record,width,offset); } while (n<0 && errno==EINTR);
    close(fd);
    return n==(ssize_t)width?1:-1;
}

static int hd_dm_refs(creature *player,int count,char token[5][32])
{
    int monster=!strcmp(token[0],"*mrefs"),carry=0,dir,status;
    unsigned id,start=1,last,limit,i,j,missing=0,invalid=0,examined=0,matches=0;
    char name[32];
    if (!player || player->type!=PLAYER || player->class<DM) {
        if (player) print(player->fd,"Native DM required for reference inspection.\n");
        return 0;
    }
    if (count<2 || count>4 ||
        !hd_dm_number(token[1],monster?CMAX-1:OMAX-1,&id) || !id) goto usage;
    if (monster) {
        if (count>3 || (count==3 && !hd_dm_number(token[2],RMAX-1,&start))) goto usage;
    } else {
        if (count>=3) {
            if (!strcmp(token[2],"carry")) carry=1;
            else if (strcmp(token[2],"rooms")) goto usage;
        }
        if (count==4 && !hd_dm_number(token[3],carry?CMAX-1:RMAX-1,&start)) goto usage;
    }
    if (!start) goto usage;
    if (sizeof(void*)!=4 || sizeof(long)!=4 || sizeof(room)!=480 ||
        sizeof(creature)!=1184 || MFILESIZE!=100) {
        print(player->fd,"Native record layout is unverified; reference scan refused.\n"); return 0;
    }
    dir=open(carry?MONPATH:ROOMPATH,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
    if (dir<0) {
        print(player->fd,"Reference source directory unavailable; no scan performed.\n"); return 0;
    }
    limit=carry?CMAX-1:RMAX-1;
    last=start+HD_REF_PAGE-1;
    if (last>limit) last=limit;
    print(player->fd,"SAVED REFERENCES: %s %u | %s %u-%u\n",
          monster?"monster":"object",id,carry?"monster templates":"rooms",start,last);
    for (i=start;i<=last;i++) {
        unsigned random_count=0,permanent_count=0,carry_count=0,slot1=0;
        if (carry) {
            creature m;
            snprintf(name,sizeof name,"m%02u",i/MFILESIZE);
            status=hd_ref_read(dir,name,&m,sizeof m,i%MFILESIZE,MFILESIZE,0);
            if (status==1) {
                if (hd_dm_zero_bytes(&m,sizeof m)) status=0;
                else if (m.type!=MONSTER || m.level<=0 || m.hpmax<=0 ||
                    !hd_dm_template_text(m.name,sizeof m.name) ||
                    !hd_dm_template_text(m.key[0],sizeof m.key[0])) status=-1;
            }
            if (status==1) {
                slot1=m.carry[0]==(short)id;
                for (j=1;j<10;j++) if (m.carry[j]==(short)id) carry_count++;
                if (slot1 || carry_count) {
                    print(player->fd,"Monster %u: carry slots 2-10=%u; slot 1 raw match=%u\n",
                          i,carry_count,slot1);
                    matches++;
                }
            }
        } else {
            room r;
            snprintf(name,sizeof name,"r%05u",i);
            status=hd_ref_read(dir,name,&r,sizeof r,0,0,sizeof r+6*sizeof(int));
            if (status==1 && (r.rom_num!=(int)i ||
                !hd_dm_template_text(r.name,sizeof r.name))) status=-1;
            if (status==1) {
                for (j=0;j<10;j++) {
                    if (monster && r.random[j]==(short)id) random_count++;
                    if ((monster?r.perm_mon[j].misc:r.perm_obj[j].misc)==(short)id)
                        permanent_count++;
                }
                if (random_count || permanent_count) {
                    print(player->fd,"Room %u: wandering=%u; permanent=%u\n",
                          i,random_count,permanent_count);
                    matches++;
                }
            }
        }
        if (status==1) examined++;
        else if (status==0) missing++;
        else invalid++;
    }
    close(dir);
    print(player->fd,"Matching records %u | checked %u | missing/empty %u | unverified %u\n",
          matches,examined,missing,invalid);
    if (last<limit) print(player->fd,"Next start: %u\n",last+1);
    else print(player->fd,"End of this source range.\n");
    print(player->fd,"Saved headers only. Not a complete reference or rename audit.\n");
    if (carry) print(player->fd,"Slot 1 may be a fleeing threshold, not an object reference.\n");
    return 0;
usage:
    print(player->fd,"Use *mrefs <id> [start-room] or *orefs <id> [rooms|carry [start]].\n"); return 0;
}
#endif

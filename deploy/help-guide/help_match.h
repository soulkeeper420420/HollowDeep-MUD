/* Original bounded typo ranking. No command execution or filesystem access. */
#ifndef HD_HELP_MATCH_H
#define HD_HELP_MATCH_H
#include <stddef.h>
#include <string.h>
#define HD_HELP_NAME_MAX 31
#define HD_HELP_LIMIT 6
#define HD_HELP_NO_SCORE 10000
typedef struct { const char *name; unsigned char kind; int score; } hd_help_match;
static int hd_help_word(const char *s) {
    size_t i, n;
    if (!s) return 0;
    n = strnlen(s, HD_HELP_NAME_MAX + 1);
    if (!n || n > HD_HELP_NAME_MAX) return 0;
    for(i=0;i<n;i++) if (!((s[i]>='a'&&s[i]<='z') || (s[i]>='0'&&s[i]<='9') || s[i]=='-' || s[i]=='_')) return 0;
    return 1;
}
static int hd_help_min(int a,int b) { return a<b?a:b; }
/* Optimal string alignment: insert/delete/substitute/adjacent transpose. */
static int hd_help_distance(const char *a,const char *b) {
    unsigned char row[HD_HELP_NAME_MAX+1][HD_HELP_NAME_MAX+1];
    size_t n,m,i,j;
    if (!hd_help_word(a)||!hd_help_word(b)) return HD_HELP_NO_SCORE;
    n=strlen(a);m=strlen(b);
    for(i=0;i<=n;i++) row[i][0]=(unsigned char)i;
    for(j=0;j<=m;j++) row[0][j]=(unsigned char)j;
    for(i=1;i<=n;i++) for(j=1;j<=m;j++){
        int d=hd_help_min(row[i-1][j]+1,row[i][j-1]+1);
        d=hd_help_min(d,row[i-1][j-1]+(a[i-1]!=b[j-1]));
        if(i>1&&j>1&&a[i-1]==b[j-2]&&a[i-2]==b[j-1]) d=hd_help_min(d,row[i-2][j-2]+1);
        row[i][j]=(unsigned char)d;
    }
    return row[n][m];
}
static int hd_help_score(const char *q,const char *name) {
    size_t n,m;int d,limit;
    if(!hd_help_word(q)||!hd_help_word(name))return HD_HELP_NO_SCORE;
    n=strlen(q);m=strlen(name);
    if(!strcmp(q,name))return 0;
    if(n<2)return HD_HELP_NO_SCORE;
    if(n<m&&!strncmp(q,name,n))return 10+(int)(m-n);
    if(n>=3&&strstr(name,q))return 60+(int)(m-n);
    if(n<3)return HD_HELP_NO_SCORE;
    limit=n<6?1:2;
    if(n>m+(size_t)limit||m>n+(size_t)limit)return HD_HELP_NO_SCORE;
    d=hd_help_distance(q,name);
    return d<=limit?100*d+(int)(m>n?m-n:n-m):HD_HELP_NO_SCORE;
}
static int hd_help_better(const hd_help_match *a,const hd_help_match *b) {
    if(a->score!=b->score)return a->score<b->score;
    if(strcmp(a->name,b->name))return strcmp(a->name,b->name)<0;
    return a->kind<b->kind;
}
static void hd_help_offer(hd_help_match out[HD_HELP_LIMIT],size_t *count,
                         const char *query,const char *name,unsigned char kind){
    hd_help_match v;size_t i,pos;
    if(!count||*count>HD_HELP_LIMIT)return;
    v.name=name;v.kind=kind;v.score=hd_help_score(query,name);
    if(v.score==HD_HELP_NO_SCORE)return;
    for(i=0;i<*count;i++) if(!strcmp(out[i].name,name)&&out[i].kind==kind)return;
    for(pos=0;pos<*count;pos++)if(hd_help_better(&v,&out[pos]))break;
    if(pos==HD_HELP_LIMIT)return;
    if(*count<HD_HELP_LIMIT)(*count)++;
    for(i=*count-1;i>pos;i--)out[i]=out[i-1];
    out[pos]=v;
}
#endif

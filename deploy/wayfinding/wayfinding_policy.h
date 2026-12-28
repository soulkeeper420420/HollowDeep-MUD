#ifndef HD_WAYFINDING_POLICY_H
#define HD_WAYFINDING_POLICY_H
#include <stddef.h>
#include <string.h>
#define HD_WAY_WORD_MAX 31
#define HD_WAY_SUGGEST_MAX 5

static inline unsigned char hd_way_lower(unsigned char c) {
    return c >= 'A' && c <= 'Z' ? (unsigned char)(c + ('a'-'A')) : c;
}
static inline int hd_way_char(unsigned char c) {
    c=hd_way_lower(c);
    return (c>='a' && c<='z') || (c>='0' && c<='9') || c=='-';
}
/* Only a literal word, no articles, numeric selectors, delimiters, or arguments.
   The caller already attempted every registered command and abbreviation. */
static inline int hd_way_exit_word(const char *raw,size_t cap,const char *parsed,char out[20]) {
    size_t i=0,n=0;
    if(!raw||!parsed||!out||!memchr(raw,0,cap))return 0;
    while(raw[i]==' ')++i;
    while(raw[i] && raw[i]!=' ') {
        if(n==19||!hd_way_char((unsigned char)raw[i]))return 0;
        out[n++]=(char)hd_way_lower((unsigned char)raw[i++]);
    }
    while(raw[i]==' ')++i;
    out[n]=0;
    return n>0 && out[0]>='a' && out[0]<='z' && !raw[i] && !strcmp(parsed,out);
}
/* Count all prefix matches, even concealed ones. This deliberately declines
   ambiguous shortcuts rather than letting the native prefix lookup select a
   different exit. No hidden name or ambiguity detail is disclosed. */
typedef struct hd_way_exit_match { unsigned prefixes, visible_exact; } hd_way_exit_match;
static inline void hd_way_exit_add(hd_way_exit_match *m,const char *word,const char *name,size_t cap,int concealed) {
    size_t n=strlen(word);
    if(!name||!memchr(name,0,cap)||!n||strncmp(word,name,n))return;
    if(m->prefixes<2)++m->prefixes;
    if(!concealed&&!strcmp(word,name)&&m->visible_exact<2)++m->visible_exact;
}
static inline int hd_way_exit_unique(const hd_way_exit_match *m) {
    return m->prefixes==1 && m->visible_exact==1;
}
static inline int hd_way_topic(const char *s) {
    size_t n=0;
    if(!s)return 0;
    for(;s[n];++n)if(n==HD_WAY_WORD_MAX||!hd_way_char((unsigned char)s[n]))return 0;
    return n>=3;
}
/* Optimal-string-alignment edit distance: adjacent transpositions count once.
   Bounded by 31 characters and a fixed stack allocation; no mutable globals. */
static inline unsigned hd_way_distance(const char *a,const char *b) {
    unsigned d[HD_WAY_WORD_MAX+1][HD_WAY_WORD_MAX+1],i,j,n,m,x,y,z;
    if(!hd_way_topic(a)||!hd_way_topic(b))return HD_WAY_WORD_MAX+1;
    n=(unsigned)strlen(a);m=(unsigned)strlen(b);
    for(i=0;i<=n;i++)d[i][0]=i;
    for(j=0;j<=m;j++)d[0][j]=j;
    for(i=1;i<=n;i++)for(j=1;j<=m;j++) {
        x=d[i-1][j]+1;y=d[i][j-1]+1;z=d[i-1][j-1]+(hd_way_lower((unsigned char)a[i-1])!=hd_way_lower((unsigned char)b[j-1]));
        d[i][j]=x<y?x:y;if(z<d[i][j])d[i][j]=z;
        if(i>1&&j>1&&hd_way_lower((unsigned char)a[i-1])==hd_way_lower((unsigned char)b[j-2])&&
          hd_way_lower((unsigned char)a[i-2])==hd_way_lower((unsigned char)b[j-1])&&d[i-2][j-2]+1<d[i][j])d[i][j]=d[i-2][j-2]+1;
    }
    return d[n][m];
}
typedef struct hd_way_suggestion { const char *name; unsigned distance; } hd_way_suggestion;
typedef struct hd_way_suggestions { hd_way_suggestion row[HD_WAY_SUGGEST_MAX]; unsigned count; } hd_way_suggestions;
static inline void hd_way_suggest_add(hd_way_suggestions *s,const char *query,const char *name) {
    unsigned i,p,d,limit;
    if(!hd_way_topic(query)||!hd_way_topic(name))return;
    limit=strlen(query)<6?1:2;
    d=hd_way_distance(query,name);
    if(!d||d>limit)return;
    for(i=0;i<s->count;i++)if(!strcmp(s->row[i].name,name))return;
    for(p=0;p<s->count;p++)if(d<s->row[p].distance||(d==s->row[p].distance&&strcmp(name,s->row[p].name)<0))break;
    if(p>=HD_WAY_SUGGEST_MAX)return;
    if(s->count<HD_WAY_SUGGEST_MAX)++s->count;
    for(i=s->count-1;i>p;--i)s->row[i]=s->row[i-1];
    s->row[p].name=name;s->row[p].distance=d;
}
#endif

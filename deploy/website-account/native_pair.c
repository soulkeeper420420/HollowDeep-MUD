#define _GNU_SOURCE
#include "native_pair.h"
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
static int hex32(const char *s){
    size_t i;if(!s||strlen(s)!=32)return 0;
    for(i=0;i<32;i++)if(!((s[i]>='0'&&s[i]<='9')||(s[i]>='a'&&s[i]<='f')))return 0;
    return 1;
}
static int name_ok(const char *s){
    size_t i,n;if(!s||(n=strlen(s))<3||n>19)return 0;
    for(i=0;i<n;i++)if(!((s[i]>='a'&&s[i]<='z')||(s[i]>='A'&&s[i]<='Z')))return 0;
    return 1;
}
int hd_web_native_pair(const char *code,const char *generation,const char *character,const char *socket_path){
    struct sockaddr_un addr={0};char frame[100];int fd,n;ssize_t result;
    if(!hex32(code)||!hex32(generation)||!name_ok(character)||!socket_path||socket_path[0]!='/'||
       strlen(socket_path)>=sizeof addr.sun_path)return 0;
    n=snprintf(frame,sizeof frame,"HDWEB1 %s %s %s",code,generation,character);
    if(n<=0||(size_t)n>=sizeof frame)return 0;
    addr.sun_family=AF_UNIX;strcpy(addr.sun_path,socket_path);
    fd=socket(AF_UNIX,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
    if(fd<0)return 0;
    result=sendto(fd,frame,(size_t)n,MSG_DONTWAIT,(struct sockaddr *)&addr,sizeof addr);
    close(fd);
    return result==n;
}

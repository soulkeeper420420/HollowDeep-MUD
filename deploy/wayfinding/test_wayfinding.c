#include <assert.h>
#include <stdio.h>
#include "wayfinding_policy.h"
int main(void) {
    char word[20];
    hd_way_exit_match m={0,0};
    hd_way_suggestions s={{{0,0}},0};
    assert(hd_way_exit_word(" Gate ",7,"gate",word)&&!strcmp(word,"gate"));
    assert(!hd_way_exit_word("gate 2",7,"gate",word));
    assert(!hd_way_exit_word("gate#2",7,"gate",word));
    assert(!hd_way_exit_word("the gate",9,"gate",word));
    assert(!hd_way_exit_word("abcdefghijklmnopqrst",21,"abcdefghijklmnopqrst",word));
    assert(!hd_way_exit_word("gate",4,"gate",word));
    hd_way_exit_add(&m,"gate","gate",5,0);assert(hd_way_exit_unique(&m));
    hd_way_exit_add(&m,"gate","gateway",8,1);assert(!hd_way_exit_unique(&m));
    m=(hd_way_exit_match){0,0};hd_way_exit_add(&m,"gate","gate",5,1);assert(!hd_way_exit_unique(&m));
    m=(hd_way_exit_match){0,0};hd_way_exit_add(&m,"gate","gateway",8,0);assert(!hd_way_exit_unique(&m));
    assert(hd_way_distance("bakstab","backstab")==1);
    assert(hd_way_distance("froage","forage")==1);
    assert(hd_way_distance("compas","compass")==1);
    assert(hd_way_distance("xyz","abc")==3);
    assert(!hd_way_topic("*dm"));assert(!hd_way_topic("go"));assert(!hd_way_topic("x y"));
    hd_way_suggest_add(&s,"froage","forage");hd_way_suggest_add(&s,"froage","forage");
    hd_way_suggest_add(&s,"froage","*forage");hd_way_suggest_add(&s,"froage","mount");
    assert(s.count==1&&!strcmp(s.row[0].name,"forage"));
    s=(hd_way_suggestions){0};
    hd_way_suggest_add(&s,"cats","cots");hd_way_suggest_add(&s,"cats","cuts");hd_way_suggest_add(&s,"cats","cast");
    hd_way_suggest_add(&s,"cats","bats");hd_way_suggest_add(&s,"cats","rats");hd_way_suggest_add(&s,"cats","hats");
    assert(s.count==5&&!strcmp(s.row[0].name,"bats")&&!strcmp(s.row[1].name,"cast")&&!strcmp(s.row[4].name,"hats"));
    puts("WAYFINDING_POLICY_OK");return 0;
}

/* Private native store adapter: included after the native home snapshot
 * definitions, inside the atomic player store translation unit. */
enum hd_reward_transaction hd_perm_store_award(creature *p,object *o,void *ctx)
{
    creature snapshot;
    otag tags[HD_HOME_NATIVE_INVENTORY_MAX],*live=NULL,**link;
    struct home_memory_walk walk;int saved;
    (void)ctx;
    if(!p||!o||hd_perm_host_fenced(p)||!home_live_walk(p,&walk))return HD_REWARD_NO_COMMIT;
    live=calloc(1,sizeof *live);if(!live)return HD_REWARD_NO_COMMIT;
    if(!home_snapshot(p,NULL,o,&snapshot,tags)){free(live);return HD_REWARD_NO_COMMIT;}
    saved=hd_store_save_player(p->name,&snapshot);
    if(saved!=HD_STORE_OK){
        free(live);
        if(saved==HD_STORE_UNCERTAIN){
            /* Native snapshot may already contain o; fence stale memory.
             * Detached allocation belongs to this uncertain transaction. */
            free(o);hd_perm_host_fence(p);return HD_REWARD_UNCERTAIN;
        }
        return HD_REWARD_NO_COMMIT;
    }
    o->parent_crt=p;link=&p->first_obj;
    while(*link&&!home_before(o,(*link)->obj))link=&(*link)->next_tag;
    live->obj=o;live->next_tag=*link;*link=live;
    return HD_REWARD_COMMITTED;
}
enum hd_reward_transaction hd_perm_store_consume(creature *p,object *o,void *ctx)
{
    creature snapshot;otag tags[HD_HOME_NATIVE_INVENTORY_MAX],**link,*old;
    struct home_memory_walk walk;int saved;
    (void)ctx;
    if(!p||!o||hd_perm_host_fenced(p)||!home_live_walk(p,&walk))return HD_REWARD_NO_COMMIT;
    link=&p->first_obj;while(*link&&(*link)->obj!=o)link=&(*link)->next_tag;
    if(!(old=*link)||!home_snapshot(p,o,NULL,&snapshot,tags))return HD_REWARD_NO_COMMIT;
    saved=hd_store_save_player(p->name,&snapshot);
    if(saved!=HD_STORE_OK){
        if(saved==HD_STORE_UNCERTAIN){hd_perm_host_fence(p);return HD_REWARD_UNCERTAIN;}
        return HD_REWARD_NO_COMMIT;
    }
    *link=old->next_tag;free(old);o->parent_crt=NULL;free_obj(o);
    return HD_REWARD_COMMITTED;
}

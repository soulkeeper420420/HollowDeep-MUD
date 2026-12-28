#include "native_save.h"
#include <string.h>
#include <stdlib.h>

typedef struct {
    hd_perm_native_snapshot *snapshot;
    hd_perm_native_classify classify;
    void *context;
    int strict;
} walk;

static int copy_node(walk *w, const object *src, unsigned depth,
                     object *parent, otag **out)
{
    hd_perm_native_snapshot *s = w->snapshot;
    enum hd_perm_native_kind kind;
    const otag *child;
    otag **tail, *next;
    object *copy;
    unsigned i;
    *out = NULL;
    if (!src || depth > HD_NATIVE_SAVE_DEPTH || s->nodes >= HD_NATIVE_SAVE_LIMIT)
        return 0;
    for (i = 0; i < s->nodes; ++i)
        if (s->seen[i] == src) return 0;
    s->seen[s->nodes++] = src;
    kind = w->classify(src, w->context);
    if (kind == HD_NATIVE_TEMPORARY) {
        /* Session artifacts must be leaves. Do not silently destroy
         * ordinary property in an impossible temporary container. */
        if (w->strict || src->first_obj) return 0;
        ++s->omitted;
        return 1;
    }
    if (kind != HD_NATIVE_ORDINARY) return 0;
    i = s->retained++;
    copy = &s->objects[i];
    *copy = *src;
    copy->first_obj = NULL;
    copy->parent_obj = parent;
    copy->parent_crt = parent ? NULL : &s->player;
    copy->parent_rom = NULL;
    s->tags[i].obj = copy;
    s->tags[i].next_tag = NULL;
    tail = &copy->first_obj;
    for (child = src->first_obj; child; child = child->next_tag) {
        if (!copy_node(w, child->obj, depth + 1, copy, &next)) return 0;
        if (next) { *tail = next; tail = &next->next_tag; }
    }
    *out = &s->tags[i];
    return 1;
}

int hd_perm_native_snapshot_build(const creature *p, hd_perm_native_snapshot *s,
                                  hd_perm_native_classify fn, void *ctx)
{
    walk w;
    const otag *tag;
    otag **tail, *next;
    unsigned i;
    if (!s) return 0;
    memset(s, 0, sizeof *s);
    if (!p || !fn || p->type != PLAYER) return 0;
    /* Never guess equipment normalization or derived stat semantics.
     * Require the real native save adapter to normalize its detached copy. */
    for (i = 0; i < MAXWEAR; ++i) if (p->ready[i]) return 0;
    s->player = *p;
    s->player.first_obj = NULL;
    s->player.first_fol = NULL;
    s->player.first_enm = NULL;
    s->player.first_tlk = NULL;
    s->player.following = NULL;
    s->player.parent_rom = NULL;
    w = (walk){s, fn, ctx, 0};
    tail = &s->player.first_obj;
    for (tag = p->first_obj; tag; tag = tag->next_tag) {
        if (!copy_node(&w, tag->obj, 1, NULL, &next)) goto fail;
        if (next) {
            if (++s->roots > HD_NATIVE_SAVE_ROOTS) goto fail;
            *tail = next; tail = &next->next_tag;
        }
    }
    if (sizeof(creature) + sizeof(int) +
        (size_t)s->retained * (sizeof(object) + sizeof(int)) > HD_NATIVE_SAVE_BYTES) goto fail;
    /* Native structs write pointer bytes, but those pointers are not
     * persisted identities. The normal reader reconstructs all links. */
    return 1;
fail:
    memset(s, 0, sizeof *s);
    return 0;
}

int hd_perm_native_storage_allowed(const object *o, hd_perm_native_classify fn, void *ctx)
{
    /* A bounded scratch graph avoids trusting recursive arbitrary input. */
    hd_perm_native_snapshot *s;
    walk w;
    otag *ignored;
    int ok;
    if (!o || !fn) return 0;
    s = calloc(1, sizeof *s);
    if (!s) return 0;
    w = (walk){s, fn, ctx, 1};
    ok = copy_node(&w, o, 1, NULL, &ignored);
    free(s);
    return ok;
}

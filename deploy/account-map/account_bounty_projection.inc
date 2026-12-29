/* Include at the end of the reviewed native bounty implementation. */
#include "account_bounty_projection.h"
#ifdef HD_CHARACTER_BOUNTIES
/* Called only by the authenticated account-map session. Recheck body ownership
 * here; the caller also checks the current generation before publication. */
int hd_bounty_profile_read(creature *player, struct hd_bounty_profile *out)
{
    struct hd_bounty_record state;
    struct hd_bounty_profile view;
    const struct bounty_contract *contract;
    const char *rank;
    if (!player || !out || player->type != PLAYER || player->fd < 0 ||
        player->fd >= PMAX || Ply[player->fd].ply != player ||
        F_ISSET(player, PALIAS) || !memchr(player->name, 0, sizeof player->name) ||
        !hd_bounty_read(player->name, &state) || !hd_bounty_record_valid(&state))
        return 0;
    memset(&view, 0, sizeof view);
    view.completed = state.completed;
    view.reputation = state.reputation;
    memcpy(view.standing, state.local.earned, sizeof view.standing);
    view.redeemed = state.redeemed;
    if (!hd_faction_valid(view.reputation, view.standing, view.redeemed)) return 0;
    rank = state.completed ? rank_name(state.reputation) : "Applicant";
    if (strlen(rank) >= sizeof view.rank) return 0;
    strcpy(view.rank, rank);
    if (state.active_id) {
        contract = &contracts[state.active_id - 1];
        if (contract->required < 1 || (unsigned)contract->required > HD_BOUNTY_PROGRESS_MAX ||
            state.progress > (unsigned)contract->required ||
            strlen(contract->title) >= sizeof view.title) return 0;
        view.active_id = state.active_id;
        view.progress = state.progress;
        view.required = (uint32_t)contract->required;
        strcpy(view.title, contract->title);
    }
    *out = view;
    return 1;
}
#endif

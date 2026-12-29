"""Stage the optional projection against the reviewed public native catalog.
A different private source needs its own independent review, not a relaxed pin.
"""
from pathlib import Path
import argparse
import hashlib

HERE=Path(__file__).resolve().parent
PINS={
    "hollowdeep_bounty.c":"5744b39aaefaf259ed51ed2e1d658e596e55921b4bb8205fe16c10fa663cad29",
    "hollowdeep_bounty.h":"dfd4bd7e9685aa93069319c380345e721b08660202e0fb0a29a1863952502e7d",
}
FILES=("account_bounty.inc","account_bounty_projection.h","account_bounty_projection.inc")
HOOK=b'\n#ifdef HD_CHARACTER_BOUNTIES\n#include "account_bounty_projection.inc"\n#endif\n'

# Exact anchors from the pinned public native bounty core.
FACTION_EDITS = (
    (
        b'#include "hollowdeep_bounty.h"\n',
        b'#include "hollowdeep_bounty.h"\n'
        b'#include "account_bounty_projection.h"\n',
    ),
    (
        b'    print(player->fd, "bounty history | bounty rank\\nbounty merchant | bounty redeem <key>\\n");\n',
        b'    print(player->fd, "bounty history | bounty rank\\nbounty merchant | bounty redeem <key>\\n");\n'
        b'    print(player->fd, "bounty factions | bounty faction <region>\\n");\n',
    ),
    (
        b'static void show_rank(creature *player, const struct hd_bounty_record *state)\n',
        b'/* Regional rank display. Uses the existing persisted board points and rewards.\n'
        b' * No new grant path, currency, save receipt or repeatable-contract rules. */\n'
        b'static const char *const faction_names[HD_REGION_COUNT] = {\n'
        b'    "Brownhaven Ward", "Oceancrest Tidewatch", "Kista Trailwardens"\n'
        b'};\n'
        b'static void show_faction(creature *player, const struct hd_bounty_record *state,\n'
        b'                         unsigned region, int detail)\n'
        b'{\n'
        b'    unsigned i;\n'
        b'    uint32_t points = state->local.earned[region], target = hd_faction_next(points);\n'
        b'    print(player->fd, "%s | %s | %u standing\\n",\n'
        b'          faction_names[region], hd_faction_rank_name(points), (unsigned)points);\n'
        b'    if (target) print(player->fd, "  Next: %s at %u (%u more)\\n",\n'
        b'                      hd_faction_rank_name(target), (unsigned)target, (unsigned)(target - points));\n'
        b'    else print(player->fd, "  Highest regional rank reached.\\n");\n'
        b'    for (i = region * 2U; i < region * 2U + 2U; ++i) {\n'
        b'        const struct hd_service_reward *item = &hd_service_catalog()[i];\n'
        b'        if (state->redeemed & (1U << i))\n'
        b'            print(player->fd, "  %s - redeemed\\n", item->name);\n'
        b'        else if (points >= item->points)\n'
        b'            print(player->fd, "  %s - eligible: bounty redeem %s\\n", item->name, item->key);\n'
        b'        else print(player->fd, "  %s - %u more standing (requires %u)\\n",\n'
        b'                   item->name, (unsigned)(item->points - points), item->points);\n'
        b'    }\n'
        b'    if (detail) {\n'
        b'        print(player->fd, "Guild desk: %s, %s%s\\n", boards[region].place,\n'
        b'              boards[region].name, board_at(player) == (int)region ? " [You are here]" : "");\n'
        b'        for (i = region * 2U; i < region * 2U + 2U; ++i)\n'
        b'            print(player->fd, "  %s [%s] - %u regional standing per claim\\n",\n'
        b'                  contracts[i].title, contracts[i].id, contracts[i].reputation);\n'
        b'        print(player->fd, "Check bounty %s for today\'s posted contract.\\n",\n'
        b'              region == 0U ? "brownhaven" : region == 1U ? "oceancrest" : "kista");\n'
        b'    }\n'
        b'}\n'
        b'\n'
        b'static void show_factions(creature *player, const struct hd_bounty_record *state,\n'
        b'                          int region)\n'
        b'{\n'
        b'    unsigned i;\n'
        b'    if (!hd_faction_valid(state->reputation, state->local.earned, state->redeemed)) {\n'
        b'        print(player->fd, "Regional standing is unavailable. No rewards were changed.\\n");\n'
        b'        return;\n'
        b'    }\n'
        b'    print(player->fd, "REGIONAL FACTIONS / Hunter\'s Guild\\n");\n'
        b'    if (region >= 0) show_faction(player, state, (unsigned)region, 1);\n'
        b'    else for (i = 0; i < HD_REGION_COUNT; ++i) show_faction(player, state, i, 0);\n'
        b'    print(player->fd, "Daily regional claims earn standing; weekly elite hunts grant global reputation only.\\n");\n'
        b'    print(player->fd, "Standing is never spent on redemption. Visit the issuing desk to claim gear once.\\n");\n'
        b'    print(player->fd, "bounty faction brownhaven | oceancrest | kista\\n");\n'
        b'}\n'
        b'\n'
        b'static void show_rank(creature *player, const struct hd_bounty_record *state)\n',
    ),
    (
        b'    if (words == 2 && !strcmp(action, "rank")) { show_rank(player, &state); return 0; }\n',
        b'    if (words == 2 && !strcmp(action, "rank")) { show_rank(player, &state); return 0; }\n'
        b'    if (words == 2 && !strcmp(action, "factions")) { show_factions(player, &state, -1); return 0; }\n'
        b'    if (words == 3 && !strcmp(action, "faction")) {\n'
        b'        static const char *const keys[HD_REGION_COUNT] = {"brownhaven", "oceancrest", "kista"};\n'
        b'        for (i = 0; i < HD_REGION_COUNT; ++i) if (!strcmp(argument, keys[i])) {\n'
        b'            show_factions(player, &state, (int)i); return 0;\n'
        b'        }\n'
        b'        print(player->fd, "Unknown faction. Use bounty factions for the three regions.\\n");\n'
        b'        return 0;\n'
        b'    }\n',
    ),
    (
        b'        print(player->fd, "Daily claims build local standing. See bounty merchant for rewards.\\n");\n',
        b'        print(player->fd, "Daily claims build local standing. See bounty factions for ranks and bounty merchant for rewards.\\n");\n',
    ),
    (
        b'    if (strcmp(rank_name(state.reputation), rank_name(next.reputation)))\n'
        b'        print(player->fd, "Hunter rank gained: %s!\\n", rank_name(next.reputation));\n',
        b'    if (strcmp(rank_name(state.reputation), rank_name(next.reputation)))\n'
        b'        print(player->fd, "Hunter rank gained: %s!\\n", rank_name(next.reputation));\n'
        b'    if (c->board >= 0) {\n'
        b'        struct hd_bounty_record committed;\n'
        b'        if (hd_bounty_read(player->name, &committed) && hd_bounty_record_valid(&committed) &&\n'
        b'            hd_faction_valid(committed.reputation, committed.local.earned, committed.redeemed)) {\n'
        b'            unsigned region = (unsigned)c->board;\n'
        b'            uint32_t points = committed.local.earned[region];\n'
        b'            print(player->fd, "%s standing: %u (%s)\\n", faction_names[region],\n'
        b'                  (unsigned)points, hd_faction_rank_name(points));\n'
        b'            if (hd_faction_rank(points) > hd_faction_rank(state.local.earned[region]))\n'
        b'                print(player->fd, "Regional rank gained: %s - %s!\\n",\n'
        b'                      faction_names[region], hd_faction_rank_name(points));\n'
        b'        }\n'
        b'    }\n',
    ),
)

def transform(core):
    for before, after in FACTION_EDITS:
        if core.count(before) != 1:
            raise ValueError('Regional faction anchor differs')
        core = core.replace(before, after)
    return core + HOOK

def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Require a regular reviewed source: "+path.name)
    return path.read_bytes()

def stage(source,output):
    source=source.resolve(strict=True)
    output=output.absolute()
    if output.exists() or output.is_symlink() or source==output.resolve() or source in output.resolve().parents:
        raise ValueError("Require fresh output outside source")
    snapshots={}
    for name,sha in PINS.items():
        data=read(source/name)
        if hashlib.sha256(data).hexdigest()!=sha:
            raise ValueError("Native bounty predecessor differs: "+name)
        snapshots[name]=data
    files={"hollowdeep_bounty.c":transform(snapshots["hollowdeep_bounty.c"])}
    files.update({name:read(HERE/name) for name in FILES})
    output.mkdir(mode=0o700)
    for name,data in files.items():
        (output/name).write_bytes(data)
    return {name:hashlib.sha256(data).hexdigest() for name,data in files.items()}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    print(stage(args.source,args.output))

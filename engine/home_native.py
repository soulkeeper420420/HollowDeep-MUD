#!/usr/bin/env python3
"""Install home admission, save fences and building guards in reviewed native sources.

Only the complete pinned reader-compatible files are accepted. All transformations
are prepared before any output is written. This adapter never changes a live tree
or copies private native source into the public repository.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re


PINS = {
    "Makefile": "d90b6730191880e05d61a19aeb9953b4a108b9e65917d6f5e22673c89fca7895",
    "room.c": "f24eb8c109740e1dad15f6eed769a3575f73f27bd3e7a0ec7bbf082394399e87",
    "player.c": "893ac3cdaffe963efbf0b2f8c51619b873097a98b5053965c351fb6132bb9e32",
    "command1.c": "3483406c3f108eaad1666735c5dcce1929a52b1130d2ff05cdf8ba85a17ea3c9",
    "io.c": "d619f7b36b4fe369f742711610d4c6a9017607a42b0f747240a40ccbb62ed0ae",
    "atomic_player_snapshot.c": "2656c21204432b9c9331c530b6e7ce1018586882faa760747438fcdcc80c5e81",
    "hd_necro_skeleton.c": "3abf02fef275903538e184eddef251b1650e7d2ef57f17363d63bb388d1fdba8",
    "hd_conjure_runtime.c": "f73c6c3cd3a55e3ae9821d34b47b01c440a04f126b7230567b5dbaaa83273670",
    "command2.c": "7f17336f33749fca2fcb4e213b290fdb997967c5679c95c3fddc134f61d85c14",
    "command6.c": "1d85464cadffc4a74fd2df622c32f48c970ea850fa7973180ef7557baaec1a8b",
    "command7.c": "a3fc699c830ade464ca45919808188d8434c143142fae83395e17f6d8869a39b",
    "command10.c": "34c9a47e32b1e5cae800097b66e0d76b53df2fd0bcfd4e705a6b35f7cb156164",
    "magic4.c": "4e6cf6c485cd5be8ab4ace155cec5fe53bf5feb574a200e1a27185a0b548b2c4",
    "magic5.c": "60734f3c2cfbb4226fc553dd287d4ad36818c97bac5edd300d0b02cbbca97d67",
    "magic7.c": "86a112083a4b8a33687f4a8cd3e67055c17d0b3eb369b209897285e202636f43",
    "dm1.c": "6d45b5f75c425644fb4ccfb60198d76cf0a89bc8a3a33c2cbfc152a1356070e2",
    "hollowdeep_build.c": "a519744df1539554921b3745dddccf73d0b4e44b7cfbc18ca0125ddcb75e70ec",
    "hd79_breath_travel_runtime.c": "083417fc5238aa3c4d857febf82a391e216ba138faa68be43aa64eaf79a711fd",
    "global.c": "6e1233254a4fcce71b57c4f6dbf38644c63dfdec3a5fb7b507b7d0bc32d2f352",
    "hollowdeep_help.c": "4daf089d21c94dea5d34898b0b2fd31f4718a725662dd876c8cb179cc190af82",
    "hollowdeep_ranges.c": "180b84e63a3f2d3197552b2a022345ecda274a1c1b4ec297932e60ca9fff8bef",
    "dm3.c": "94ee4ede93a5a16ac273c0118942a42816006c4e5e578f6d982b0e982b8600ba",
    "dm2.c": "af7c81f62954a63ab8deb0aec0f3cf6b42bc3a986b8eb3f9ac4d2b6e1b6d65ea",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def replace(data, before, after, label, count=1):
    if data.count(before) != count:
        raise ValueError(f"The reviewed native home boundary changed: {label}.")
    return data.replace(before, after, count)


def in_function(data, name, edit):
    matches = list(re.finditer(r"(?ms)^(?:static\s+)?(?:int|void) " + re.escape(name) + r"\(.*?^\}", data))
    if len(matches) != 1:
        raise ValueError(f"Expected one reviewed native function: {name}.")
    found = matches[0]
    return data[:found.start()] + edit(found.group()) + data[found.end():]


def include(data):
    found = re.search(r'^#include "(?:mstruct|hd_player_store)\.h"[^\n]*\n', data, re.M)
    if not found:
        raise ValueError("Native home model include changed.")
    return data[:found.end()] + '#ifdef HD_HOME_NATIVE\n#include "hollowdeep_home.h"\n#endif\n' + data[found.end():]


def guard(expression, indent="\t", result="0", actor="ply_ptr"):
    return ("#ifdef HD_HOME_NATIVE\n" + indent +
            f"if (!hd_home_native_route({actor}, {expression})) return{(' ' + result) if result else ''};\n" +
            "#endif\n")


def transform(name, original):
    if name not in PINS or digest(original) != PINS[name]:
        raise ValueError(f"The complete native {name} differs from its reviewed pin.")
    data = original.decode("latin-1")
    if name == "Makefile":
        data = replace(data, "OBJECTS += hd_home_record.o\n\n",
                       "OBJECTS += hd_home_record.o\nCFLAGS += -DHD_HOME_NATIVE\n"
                       "OBJECTS += hollowdeep_home.o\n\n", "native home writer objects")
        data = replace(data, "hollowdeep_help.h\n", "hollowdeep_help.h hollowdeep_home.h hd_home_store.h hd_home_record.h\n",
                       "native module header dependencies")
        data += ("\nhollowdeep_home.o: hollowdeep_home.h hd_home_store.h hd_home_record.h\n"
                 "hd_player_store.o: hd_home_store.inc hd_home_store.h hd_home_record.h\n")
        return data.encode("latin-1")
    if name == "atomic_player_snapshot.c":
        data = replace(data, '#include "atomic_player_snapshot.h"\n',
                       '#include "atomic_player_snapshot.h"\n#ifdef HD_HOME_NATIVE\n'
                       'extern int hd_home_blocks_save(const char *name);\n#endif\n', "atomic fence declaration")
        # The exact write boundary is installed by the reviewed native adapter.
        return patch_atomic(data).encode("latin-1")
    data = include(data)
    editors = {
        "room.c": patch_room, "player.c": patch_player, "command1.c": patch_command1,
        "io.c": patch_io, "hd_necro_skeleton.c": patch_army,
        "hd_conjure_runtime.c": patch_conjure, "command2.c": patch_command2,
        "command6.c": patch_command6, "command7.c": patch_command7,
        "command10.c": patch_command10, "magic4.c": patch_magic4,
        "magic5.c": patch_magic5, "magic7.c": patch_magic7, "dm1.c": patch_dm1,
        "hollowdeep_build.c": patch_build, "hd79_breath_travel_runtime.c": patch_breath,
        "global.c": patch_global, "hollowdeep_help.c": patch_help,
        "hollowdeep_ranges.c": patch_ranges, "dm3.c": patch_dm3, "dm2.c": patch_dm2,
    }
    return editors[name](data).encode("latin-1")


def patch_ranges(data):
    data = replace(data, "        length = strlen(range->name);\n",
                   "#ifdef HD_HOME_NATIVE\n"
                   "        if (range->first <= (int)(HD_HOME_FIRST_ROOM + HD_HOME_PLOT_COUNT - 1U) &&\n"
                   "            range->last >= (int)HD_HOME_REGISTRY_ROOM) goto bad;\n"
                   "#endif\n        length = strlen(range->name);\n", "existing builder range reservation")
    data = replace(data, "    if (role == HD_ROLE_OWNER) return 1;\n",
                   "#ifdef HD_HOME_NATIVE\n    if (hd_home_build_reserved(room_number)) return 0;\n#endif\n"
                   "    if (role == HD_ROLE_OWNER) return 1;\n", "owner building reservation")
    data = replace(data, "        if (state.count == RANGE_MAX)",
                   "#ifdef HD_HOME_NATIVE\n"
                   "        if (first <= (int)(HD_HOME_FIRST_ROOM + HD_HOME_PLOT_COUNT - 1U) &&\n"
                   "            last >= (int)HD_HOME_REGISTRY_ROOM) {\n"
                   '            print(player->fd, "Housing Registry and home rooms are reserved from builder assignments.\\n");\n'
                   "            return 1;\n        }\n#endif\n        if (state.count == RANGE_MAX)",
                   "new builder range reservation")
    return replace(data, "Owners have access to all rooms.", "Owners have access to unreserved rooms.",
                   "builder owner help")


def patch_build(data):
    data = replace(data, "    if (location->rom_num < 1 || location->rom_num >= RMAX) return 0;\n",
                   "#ifdef HD_HOME_NATIVE\n    if (hd_home_build_reserved(location->rom_num)) return 0;\n#endif\n"
                   "    if (location->rom_num < 1 || location->rom_num >= RMAX) return 0;\n", "room write reservation")
    data = replace(data, "    ok = hd_build_access(player, id);\n",
                   "#ifdef HD_HOME_NATIVE\n"
                   "    if (strcmp(action, \"info\") && hd_home_build_reserved(id)) {\n"
                   '        print(player->fd, "The Housing Registry and home rooms are reserved from building.\\n"); return 0;\n'
                   "    }\n#endif\n    ok = hd_build_access(player, id);\n", "remote build target reservation")
    data = replace(data, "        link_at = &current->first_ext;\n",
                   "#ifdef HD_HOME_NATIVE\n"
                   '        if (hd_home_exit_reserved(current->rom_num, rest, !strcmp(action, "link") ? id : -1)) {\n'
                   '            print(player->fd, "Housing connections are reserved from building.\\n"); return 0;\n'
                   "        }\n#endif\n        link_at = &current->first_ext;\n", "role-based exit reservation")
    return replace(data, "        if (in_combat(target))",
                   guard("destination->rom_num", "        ", actor="player") + "        if (in_combat(target))",
                   "role-based transport before side effects")


def patch_help(data):
    return replace(data, "        catalog(player, 0, NULL, 1); return 0;\n",
                   "#ifdef HD_HOME_NATIVE\n"
                   '        print(player->fd, "Personal homes: hhome status, list, buy, enter, guests and storage. See help hhome.\\n");\n'
                   "#endif\n        catalog(player, 0, NULL, 1); return 0;\n", "native home command discovery")


def patch_dm3(data):
    def exits(body):
        body = replace(body, "\tcmnd->str[2][24] = 0;\n",
                       "#ifdef HD_HOME_NATIVE\n"
                       "\tif (hd_home_exit_reserved(rom_ptr->rom_num, cmnd->str[2], cmnd->val[2])) {\n"
                       '\t\tprint(fd, "Housing connections are reserved from building.\\n"); return 0;\n'
                       "\t}\n#endif\n\tcmnd->str[2][24] = 0;\n", "native remote exit reservation")
        return replace(body, "\t\t\t\tstrcpy(cmnd->str[3], cmnd->str[2]);\n",
                       "\t\t\t\tstrcpy(cmnd->str[3], cmnd->str[2]);\n"
                       "#ifdef HD_HOME_NATIVE\n"
                       "\t\tif (hd_home_exit_reserved(cmnd->val[2], cmnd->str[3], rom_ptr->rom_num)) {\n"
                       '\t\t\tprint(fd, "Housing connections are reserved from building.\\n"); return 0;\n'
                       "\t\t}\n#endif\n", "native reverse exit before either edit")
    data = in_function(data, "dm_set_ext", exits)
    data = in_function(data, "dm_set_xflg", lambda body: replace(
        body, "    num = cmnd->val[2];\n",
        "#ifdef HD_HOME_NATIVE\n"
        "    if (hd_home_exit_reserved(rom_ptr->rom_num, xp->ext->name, xp->ext->room)) {\n"
        '        print(fd, "Housing connections are reserved from building.\\n"); return 0;\n'
        "    }\n#endif\n    num = cmnd->val[2];\n", "native protected exit flags"))
    data = in_function(data, "dm_set_rom", lambda body: replace(
        body, "\trom_ptr = ply_ptr->parent_rom;\n",
        "\trom_ptr = ply_ptr->parent_rom;\n#ifdef HD_HOME_NATIVE\n"
        "\tif (hd_home_build_reserved(rom_ptr->rom_num) || rom_ptr->rom_num == 2034) {\n"
        '\t\tprint(ply_ptr->fd, "Housing rooms and their approach are reserved from room settings.\\n"); return 0;\n'
        "\t}\n#endif\n", "native room settings reservation"))
    data = in_function(data, "link_rom", lambda body: replace(
        body, "\txp = (*rom_ptr)->first_ext;\n",
        "#ifdef HD_HOME_NATIVE\n"
        "\tif (!rom_ptr || !*rom_ptr || hd_home_exit_reserved((*rom_ptr)->rom_num, dir, tonum)) return;\n"
        "#endif\n\txp = (*rom_ptr)->first_ext;\n", "central native exit creation reservation"))
    return in_function(data, "del_exit", lambda body: replace(
        body, "\txp = (*rom_ptr)->first_ext;\n",
        "#ifdef HD_HOME_NATIVE\n"
        "\tif (!rom_ptr || !*rom_ptr || hd_home_exit_reserved((*rom_ptr)->rom_num, dir, -1)) return 0;\n"
        "#endif\n\txp = (*rom_ptr)->first_ext;\n", "central native exit deletion reservation"))


def patch_dm2(data):
    return in_function(data, "dm_add_rom", lambda body: replace(
        body, '\tsprintf(file, "%s/r%05d", ROOMPATH, cmnd->val[1]);\n',
        "#ifdef HD_HOME_NATIVE\n\tif (hd_home_build_reserved(cmnd->val[1])) {\n"
        '\t\tprint(fd, "Housing rooms are reserved from building.\\n"); return 0;\n'
        '\t}\n#endif\n\tsprintf(file, "%s/r%05d", ROOMPATH, cmnd->val[1]);\n',
        "native remote room creation reservation"))


def patch_room(data):
    data = in_function(data, "add_ply_rom", lambda body: replace(
        body, "\tply_ptr->parent_rom = rom_ptr;\n",
        "#ifdef HD_HOME_NATIVE\n\trom_ptr = hd_home_resolve_entry(ply_ptr, rom_ptr);\n"
        "\tif (!rom_ptr) return;\n#endif\n\tply_ptr->parent_rom = rom_ptr;\n", "central room insertion"))
    data = in_function(data, "display_rom", lambda body: replace(
        body, "\tfd = ply_ptr->fd;\n",
        "#ifdef HD_HOME_NATIVE\n\tif (!hd_home_view_allowed(ply_ptr, rom_ptr)) return;\n#endif\n"
        "\tfd = ply_ptr->fd;\n", "central room display"))
    def traps(body):
        body = replace(body, "\tif(!rom_ptr->trap) {\n",
                       "#ifdef HD_HOME_NATIVE\n"
                       "\tif (hd_home_pending_reload(ply_ptr) || !ply_ptr->parent_rom) return;\n"
                       "\trom_ptr = ply_ptr->parent_rom;\n#endif\n\tif(!rom_ptr->trap) {\n",
                       "trap caller uses actual destination")
        return replace(body, '\t\t\t\tprint(fd, "You fell into a pit trap!\\n");\n',
                       guard("rom_ptr->trapexit", "\t\t\t\t", "") +
                       '\t\t\t\tprint(fd, "You fell into a pit trap!\\n");\n', "pit destination before effects")
    return in_function(data, "check_traps", traps)


def patch_player(data):
    data = in_function(data, "init_ply", lambda body: replace(
        body, "\tadd_ply_rom(ply_ptr, rom_ptr);\n",
        "#ifdef HD_HOME_NATIVE\n\tif (!hd_home_prepare_login(ply_ptr, &rom_ptr)) return;\n#endif\n"
        "\tadd_ply_rom(ply_ptr, rom_ptr);\n#ifdef HD_HOME_NATIVE\n"
        "\tif (hd_home_pending_reload(ply_ptr)) return;\n#endif\n", "login before insertion and native update"))
    return in_function(data, "update_ply", lambda body: replace(
        body, "\tt = time(0);\n", "#ifdef HD_HOME_NATIVE\n"
        "\tif (hd_home_pending_reload(ply_ptr)) return;\n#endif\n\tt = time(0);\n", "periodic update reload fence"))


def patch_command10(data):
    def sneak(body):
        body = replace(body, "    fd = ply_ptr->fd;\n",
                       "    fd = ply_ptr->fd;\n#ifdef HD_HOME_NATIVE\n"
                       "    if (hd_home_is_room(ply_ptr->rom_num)) {\n"
                       '        print(fd, "Leave your home with out or hhome leave.\\n"); return 0;\n'
                       "    }\n#endif\n", "sneak home source before costs")
        return replace(body, "    if(F_ISSET(ext_ptr, XLOCKD)) {\n",
                       guard("ext_ptr->room", "    ") + "    if(F_ISSET(ext_ptr, XLOCKD)) {\n",
                       "sneak destination before costs")
    return in_function(data, "sneak", sneak)


def patch_command7(data):
    def flee(body):
        body = replace(body, "\tfd = ply_ptr->fd;\n",
                       "\tfd = ply_ptr->fd;\n#ifdef HD_HOME_NATIVE\n"
                       "\tif (hd_home_is_room(ply_ptr->rom_num)) {\n"
                       '\t\tprint(fd, "Leave your home with out or hhome leave.\\n"); return 0;\n'
                       "\t}\n#endif\n", "flee home source before weapon drop")
        return replace(body, "\tif(xp) do {\n",
                       "\tif(xp) do {\n#ifdef HD_HOME_NATIVE\n"
                       "\t\tif (hd_home_is_room(xp->ext->room)) continue;\n#endif\n",
                       "flee home destination before weapon drop")
    return in_function(data, "flee", flee)


def patch_magic4(data):
    def teleport(body):
        body = replace(body, "\trom_ptr = ply_ptr->parent_rom;\n",
                       "\trom_ptr = ply_ptr->parent_rom;\n" + guard("rom_ptr->rom_num"),
                       "teleport home source")
        return replace(body, "if(rtn > -1 && F_ISSET(new_rom, RNOTEL))",
                       "if(rtn > -1 && (F_ISSET(new_rom, RNOTEL)\n#ifdef HD_HOME_NATIVE\n"
                       "                || hd_home_is_room(new_rom->rom_num)\n#endif\n                ))",
                       "random teleport home destinations", count=2)
    return in_function(data, "teleport", teleport)


def patch_magic5(data):
    for name in ("recall", "summon", "magictrack"):
        data = in_function(data, name, lambda body: replace(
            body, "\trom_ptr = ply_ptr->parent_rom;\n",
            "\trom_ptr = ply_ptr->parent_rom;\n" + guard("rom_ptr->rom_num"), "magic home source"))
    data = in_function(data, "summon", lambda body: replace(
        body, "\t\tif(F_ISSET(crt_ptr->parent_rom,RNOLEA))\n",
        "\t\tif(F_ISSET(crt_ptr->parent_rom,RNOLEA)\n#ifdef HD_HOME_NATIVE\n"
        "                   || hd_home_is_room(crt_ptr->rom_num)\n#endif\n                   )\n",
        "summon protects occupants"))
    return in_function(data, "magictrack", lambda body: replace(
        body, "\t\tif(crt_ptr->class >= CARETAKER) {\n",
        guard("crt_ptr->rom_num", "\t\t") + "\t\tif(crt_ptr->class >= CARETAKER) {\n",
        "tracking home target before costs"))


def patch_magic7(data):
    return in_function(data, "locate_player", lambda body: replace(
        body, "   if(spell_fail(ply_ptr, how)) {\n",
        "#ifdef HD_HOME_NATIVE\n    if (!hd_home_view_allowed(ply_ptr, crt_ptr->parent_rom)) return 0;\n#endif\n"
        "   if(spell_fail(ply_ptr, how)) {\n", "clairvoyance before spell costs and display"))


def patch_dm1(data):
    def transport(body):
        anchor = "\t\t}\n/* OLD DM-FOLLOW CODE */"
        if body.count(anchor) != 2:
            raise ValueError("Native staff transport branches changed.")
        body = body.replace(anchor, "\t\t}\n" + guard("rom_ptr->rom_num", "\t\t") + "/* OLD DM-FOLLOW CODE */", 1)
        body = replace(body, anchor, "\t\t}\n" + guard("crt_ptr->rom_num", "\t\t") + "/* OLD DM-FOLLOW CODE */",
                       "staff transport to player before alias/follower effects")
        return replace(body, "\t\tdel_ply_rom(crt_ptr, crt_ptr->parent_rom);\n",
                       guard("crt_ptr2->rom_num", "\t\t") + "\t\tdel_ply_rom(crt_ptr, crt_ptr->parent_rom);\n",
                       "staff bring destination before unlink")
    return in_function(data, "dm_teleport", transport)


def patch_atomic(data):
    return replace(data,
                   "    dirfd = open(player_dir, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);\n",
                   "#ifdef HD_HOME_NATIVE\n    if (hd_home_blocks_save(name)) return HD_SNAPSHOT_ERROR;\n#endif\n"
                   "    dirfd = open(player_dir, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);\n",
                   "atomic home fence before file IO")


def patch_army(data):
    return replace(data, "            checkpoint(session, &expired);\n    }\n    session->owner = NULL;\n",
                   "#ifdef HD_HOME_NATIVE\n        if (!hd_home_pending_reload(owner))\n#endif\n"
                   "            checkpoint(session, &expired);\n    }\n    session->owner = NULL;\n",
                   "Army cleanup skips stale snapshot but detaches companions")


def patch_conjure(data):
    return replace(data, "        sync_vitals(s);\n    destroy(s);\n    memset(s,0,sizeof *s);\n",
                   "#ifdef HD_HOME_NATIVE\n    if (!hd_home_pending_reload(owner))\n#endif\n"
                   "        sync_vitals(s);\n    destroy(s);\n    memset(s,0,sizeof *s);\n",
                   "conjuration cleanup skips stale snapshot but destroys session")


def patch_io(data):
    data = replace(data, "\t\t\t\tsave_ply(Ply[fd].ply->name, Ply[fd].ply);\n",
                   "#ifdef HD_HOME_NATIVE\n\t\t\tif (!hd_home_pending_reload(Ply[fd].ply))\n#endif\n"
                   "\t\t\t\tsave_ply(Ply[fd].ply->name, Ply[fd].ply);\n", "disconnect home save fence")
    data = replace(data, "\thd_remort_forget(fd);\n#endif\n",
                   "\thd_remort_forget(fd);\n#endif\n#ifdef HD_HOME_NATIVE\n\thd_home_forget(fd);\n#endif\n",
                   "release home fence after cleanup before fd reuse")
    data = replace(data, "if(Spy[fh] > -1)",
                   "if(Spy[fh] > -1\n#ifdef HD_HOME_NATIVE\n"
                   "           && (!Ply[fh].ply || !hd_home_is_room(Ply[fh].ply->rom_num))\n#endif\n           )",
                   "suppress native output spying in homes", count=2)
    return replace(data, "if(Spy[i] > -1)",
                   "if(Spy[i] > -1\n#ifdef HD_HOME_NATIVE\n"
                   "               && (!Ply[i].ply || !hd_home_is_room(Ply[i].ply->rom_num))\n#endif\n               )",
                   "suppress native input spying in homes")


def patch_command1(data):
    for name, indent in (("login", "\t\t\t"), ("create_ply", "\t\t")):
        data = in_function(data, name, lambda body, indentation=indent: replace(
            body, indentation + "init_ply(Ply[fd].ply);\n",
            indentation + "init_ply(Ply[fd].ply);\n#ifdef HD_HOME_NATIVE\n" +
            indentation + "if (hd_home_pending_reload(Ply[fd].ply)) {\n" +
            indentation + "\toutput_buf(); disconnect(fd); return;\n" +
            indentation + "}\n#endif\n", "login aborts before companion recovery or first save"))
    data = replace(data, "            hd_necro_skeleton_checkpoint_all();\n",
                   "#ifdef HD_HOME_NATIVE\n"
                   "        if (!Ply[fd].ply || !hd_home_pending_reload(Ply[fd].ply))\n#endif\n"
                   "            hd_necro_skeleton_checkpoint_all();\n", "post-command companion snapshot fence")
    data = replace(data, "\tif(hd_staff_blocks_command(Ply[fd].ply, cmdlist[cmdno].cmdno)) return 0;\n",
                   "\tif(hd_staff_blocks_command(Ply[fd].ply, cmdlist[cmdno].cmdno)) return 0;\n"
                   "#ifdef HD_HOME_NATIVE\n"
                   "\tn = hd_home_command_guard(Ply[fd].ply, cmdlist[cmdno].cmdno, cmdlist[cmdno].cmdstr);\n"
                   "\tif (n) return n == DISCONNECT ? DISCONNECT : 0;\n#endif\n",
                   "resolved command guard before rest and native dispatch")
    return replace(data, "\t\thd79_rest_before_command(Ply[fd].ply,cmdlist[cmdno].cmdstr);\n",
                   "#ifdef HD_HOME_NATIVE\n"
                   '\tif (strcmp(cmdlist[cmdno].cmdstr, "hhome") && strcmp(cmdlist[cmdno].cmdstr, "home"))\n'
                   "#endif\n\t\thd79_rest_before_command(Ply[fd].ply,cmdlist[cmdno].cmdstr);\n",
                   "literal home queries do not mutate rest state")


def patch_global(data):
    return replace(data, '\t{ "train", 46, train },\n',
                   '\t{ "train", 46, train },\n#ifdef HD_HOME_NATIVE\n'
                   '\t{ "hhome", 244, hd_home },\n\t{ "home", 244, hd_home },\n#endif\n',
                   "home command and alias registration")


def movement_checkpoint(body):
    return replace(body, "        if (hd79_breath_precommit(ply_ptr,rom_ptr)<0)\n            return(0);\n",
                   "        if (hd79_breath_precommit(ply_ptr,rom_ptr)<0) {\n"
                   "#ifdef HD_HOME_NATIVE\n"
                   "            if (hd_home_is_room(ply_ptr->rom_num) || hd_home_pending_reload(ply_ptr))\n"
                   "                return hd_home_travel_failure(ply_ptr);\n#endif\n"
                   "            return 0;\n        }\n", "movement failure preserves home reload fence")


def patch_command2(data):
    data = in_function(data, "move", lambda body: movement_checkpoint(replace(
        body, "\tif(F_ISSET(xp->ext, XPLSEL)) {\n",
        guard("xp->ext->room") + "\tif(F_ISSET(xp->ext, XPLSEL)) {\n", "ordinary move before access costs")))
    return in_function(data, "look", lambda body: replace(
        body, "\t\tif(obj_ptr->special) {\n",
        "\t\tif(obj_ptr->special\n#ifdef HD_HOME_NATIVE\n"
        "                   && !hd_home_is_room(ply_ptr->rom_num)\n#endif\n                   ) {\n",
        "quiet home inspection skips mutating object specials"))


def patch_command6(data):
    return in_function(data, "go", lambda body: movement_checkpoint(replace(
        body, "\tif(F_ISSET(ext_ptr, XLOCKD)) {\n",
        guard("ext_ptr->room") + "\tif(F_ISSET(ext_ptr, XLOCKD)) {\n", "named move before access costs")))


def patch_breath(data):
    return in_function(data, "hd79_breath_precommit", lambda body: replace(
        body, "    /* NPCs and existing immortal/admin tools retain native logic. */\n",
        "#ifdef HD_HOME_NATIVE\n"
        "    if (hd_home_pending_reload(player) || !hd_home_precommit_allowed(player,destination)) {\n"
        "        (void)hd_home_travel_failure(player);\n        return -1;\n    }\n#endif\n"
        "    /* NPCs and existing immortal/admin tools retain native logic. */\n",
        "home permit before Breath preparation, staff bypass or checkpoint"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    destination = args.destination.resolve()
    if destination.exists() or destination == source or source in destination.parents:
        parser.error("Use a new private destination outside the native source tree")
    files = {}
    for name in PINS:
        path = source / name
        if path.is_symlink() or not path.is_file():
            parser.error(f"Expected a regular native source file: {name}")
        files[name] = transform(name, path.read_bytes())
    destination.mkdir(mode=0o700)
    for name, data in files.items():
        path = destination / name
        path.write_bytes(data)
        path.chmod(0o600)
    print(json.dumps({name: digest(data) for name, data in files.items()}, sort_keys=True))


if __name__ == "__main__":
    main()

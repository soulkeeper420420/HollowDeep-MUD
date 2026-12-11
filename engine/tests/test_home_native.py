#!/usr/bin/env python3
"""Verify pinned native home integration and run the actual native building editors."""
import argparse
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", type=Path, required=True,
                    help="Exact current reader-compatible native source directory")
parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
parser.add_argument("--runner")
parser.add_argument("--sanitize", action="store_true")
args = parser.parse_args()
source = args.source.resolve(strict=True)
engine = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tested_home_native", engine / "home_native.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
checks = 0


def check(value, label):
    global checks
    if not value:
        raise AssertionError(label)
    checks += 1


def function(text, name):
    found = re.search(r"(?ms)^(?:static\s+)?(?:int|void) " + re.escape(name) + r"\(.*?^\}", text)
    if not found:
        raise AssertionError(f"Missing actual native function {name}")
    return found.group()


def before(text, first, second, label):
    check(first in text and second in text and text.index(first) < text.index(second), label)


def rejects(name, data):
    try:
        adapter.transform(name, data)
    except ValueError:
        check(True, "rejected changed source")
    else:
        raise AssertionError(f"Accepted changed native source: {name}")


originals, transformed = {}, {}
check(len(adapter.PINS) == 23, "complete native hook set")
for name in adapter.PINS:
    path = source / name
    check(path.is_file() and not path.is_symlink(), f"regular source: {name}")
    original = path.read_bytes()
    result = adapter.transform(name, original)
    check(result != original and bool(result), f"changed native source: {name}")
    for bad in (b"", original + b"\n", original[:-1], result):
        rejects(name, bad)
    originals[name] = original
    transformed[name] = result.decode("latin-1")
rejects("unknown.c", b"unreviewed")

room = transformed["room.c"]
addition = function(room, "add_ply_rom")
before(addition, "hd_home_resolve_entry", "ply_ptr->parent_rom = rom_ptr", "entry resolver before actual insertion")
check("if (!rom_ptr) return;" in addition, "failed fallback aborts insertion")
before(function(room, "display_rom"), "hd_home_view_allowed", 'print(fd, "\\n")', "display ACL before any contents")
traps = function(room, "check_traps")
before(traps, "hd_home_pending_reload", "if(!rom_ptr->trap)", "fenced trap caller stops")
before(traps, "rom_ptr = ply_ptr->parent_rom", "if(!rom_ptr->trap)", "trap caller refreshes potentially redirected room")
before(traps, "hd_home_native_route(ply_ptr, rom_ptr->trapexit)", "del_ply_rom", "pit target denied before unlink")

player = transformed["player.c"]
initialize = function(player, "init_ply")
before(initialize, "hd_home_prepare_login", "add_ply_rom", "login ACL before insertion")
before(initialize, "hd_home_prepare_login", "update_ply", "afflicted login fallback before damage")
before(initialize, "hd_home_pending_reload", "compute_ac", "failed insertion aborts equipment/stat restoration")
before(function(player, "update_ply"), "hd_home_pending_reload", "t = time(0)", "fenced periodic updates stop")
check(function(player, "uninit_ply").count("hd_home_pending_reload") == 0,
      "companion detachment still runs during home reload")

commands = transformed["command1.c"]
dispatch = function(commands, "process_cmd")
before(dispatch, "hd_staff_blocks_command", "hd_home_command_guard", "moderation precedes home command guard")
before(dispatch, "hd_home_command_guard", "hd79_rest_before_command", "home command guard before rest mutation")
before(dispatch, "hd_home_command_guard", "special_cmd", "home guard before native special dispatch")
check("cmdlist[cmdno].cmdno, cmdlist[cmdno].cmdstr" in dispatch, "numeric and resolved alias both checked")
check('strcmp(cmdlist[cmdno].cmdstr, "hhome")' in dispatch and
      'strcmp(cmdlist[cmdno].cmdstr, "home")' in dispatch, "home preview and alias preserve rest")
for name in ("login", "create_ply"):
    body = function(commands, name)
    before(body, "init_ply(Ply[fd].ply)", "hd_home_pending_reload", "login fence immediately follows initialization")
    check("output_buf(); disconnect(fd); return;" in body, "login failure flushes and closes")
before(function(commands, "create_ply"), "hd_home_pending_reload", "save_ply", "create login failure before first save")
check("if (!Ply[fd].ply || !hd_home_pending_reload(Ply[fd].ply))" in commands, "post-command companion write fence")

for filename, name, target in (("command2.c", "move", "xp->ext->room"),
                               ("command6.c", "go", "ext_ptr->room")):
    body = function(transformed[filename], name)
    before(body, f"hd_home_native_route(ply_ptr, {target})", "hd79_breath_precommit", "ordinary target ACL before durable movement")
    before(body, "hd_home_native_route", "del_ply_rom", "ordinary target ACL before unlink")
    check("return hd_home_travel_failure(ply_ptr);" in body, "uncertain home exit reload fence")
look = function(transformed["command2.c"], "look")
before(look, "!hd_home_is_room(ply_ptr->rom_num)", "special_obj", "quiet look skips object effects")
sneak = function(transformed["command10.c"], "sneak")
before(sneak, "hd_home_is_room(ply_ptr->rom_num)", "You need to hide", "home sneak denied before readiness mutation")
before(sneak, "hd_home_native_route", "del_ply_rom", "sneak destination denied before unlink")
flee = function(transformed["command7.c"], "flee")
before(flee, "hd_home_is_room(ply_ptr->rom_num)", "t = time(0)", "home flee denied before costs")
before(flee, "hd_home_is_room(xp->ext->room)", "del_ply_rom", "home exits skipped during flee selection")

teleport = function(transformed["magic4.c"], "teleport")
check(teleport.count("hd_home_is_room(new_rom->rom_num)") == 2, "both random teleport selection branches exclude homes")
before(teleport, "hd_home_native_route", "spell_fail", "teleport home source before spell costs")
for name in ("recall", "summon", "magictrack"):
    body = function(transformed["magic5.c"], name)
    before(body, "hd_home_native_route(ply_ptr, rom_ptr->rom_num)", "del_ply_rom", "magic source guard before transport")
check("hd_home_is_room(crt_ptr->rom_num)" in function(transformed["magic5.c"], "summon"), "summon cannot capture home occupant")
track = function(transformed["magic5.c"], "magictrack")
before(track, "hd_home_native_route(ply_ptr, crt_ptr->rom_num)", "dec_daily", "tracking target ACL before daily charge")
clairvoyance = function(transformed["magic7.c"], "locate_player")
before(clairvoyance, "hd_home_view_allowed", "spell_fail", "remote display blocked before spell charge")
check(function(transformed["dm1.c"], "dm_teleport").count("hd_home_native_route") == 3,
      "all native staff transport branches guarded")
breath = function(transformed["hd79_breath_travel_runtime.c"], "hd79_breath_precommit")
before(breath, "hd_home_precommit_allowed", "ensure_breath", "home permit checked before Breath record preparation")

atomic = transformed["atomic_player_snapshot.c"]
before(atomic, "if (hd_home_blocks_save(name))", "dirfd = open", "atomic name fence precedes directory IO")
check("hd_remort_blocks_save" in atomic, "existing remort write fence retained")
io = transformed["io.c"]
disconnect = function(io, "disconnect")
before(disconnect, "hd_home_pending_reload", "save_ply", "disconnect avoids stale player save")
before(disconnect, "free_crt", "hd_home_forget", "home name fence survives creature freeing")
before(disconnect, "hd_home_forget", "Numwaiting", "home fence cleared before fd reuse")
check(io.count("!hd_home_is_room(Ply[fh].ply->rom_num)") == 2 and
      io.count("!hd_home_is_room(Ply[i].ply->rom_num)") == 1, "input and both output spying guards")
army = function(transformed["hd_necro_skeleton.c"], "hd_necro_skeleton_logout")
before(army, "hd_home_pending_reload(owner)", "checkpoint(session, &expired)", "Army logout snapshot fence")
conjure = transformed["hd_conjure_runtime.c"]
body = function(conjure, "hd_cj_logout")
before(body, "hd_home_pending_reload(owner)", "sync_vitals(s)", "conjuration logout snapshot fence")
check("destroy(s);" in body and "memset(s,0,sizeof *s);" in body, "conjuration cleanup retained")

global_c, make = transformed["global.c"], transformed["Makefile"]
for alias in ("hhome", "home"):
    check(f'{{ "{alias}", 244, hd_home }}' in global_c, f"registered alias {alias}")
check("OBJECTS += hd_home_record.o" in make and "OBJECTS += hollowdeep_home.o" in make, "reader and writer objects both linked")
check("CFLAGS += -DHD_HOME_NATIVE" in make, "native home feature enabled explicitly")
check("hd_player_store.o: hd_home_store.inc hd_home_store.h hd_home_record.h" in make,
      "incremental store rebuild includes transaction source dependency")
check("hollowdeep_home.o: hollowdeep_home.h hd_home_store.h hd_home_record.h" in make, "handler header dependency")
check("help hhome" in transformed["hollowdeep_help.c"], "native discoverability")

ranges = transformed["hollowdeep_ranges.c"]
before(function(ranges, "hd_build_access"), "hd_home_build_reserved", "role == HD_ROLE_OWNER", "owner role cannot bypass reservation")
check("range->first <= (int)(HD_HOME_FIRST_ROOM + HD_HOME_PLOT_COUNT - 1U)" in ranges,
      "existing overlapping range fails closed")
before(function(ranges, "hd_build_ranges"), "Housing Registry and home rooms are reserved", "state.entries[state.count++]",
       "new overlapping assignment rejected before mutation")
build = transformed["hollowdeep_build.c"]
before(function(build, "save_room"), "hd_home_build_reserved", "lstat", "role builder room save reservation")
before(function(build, "hbuild"), "hd_home_build_reserved(id)", "hd_build_access", "remote target reserved before owner bypass")
before(function(build, "hbuild"), "hd_home_exit_reserved", "link_at = &current->first_ext", "role builder connection before edit")
before(function(build, "hdm"), "hd_home_native_route", "del_ply_rom", "role staff transport target ACL")
dm3 = transformed["dm3.c"]
before(function(dm3, "dm_set_ext"), "hd_home_exit_reserved", "del_exit", "native remote exit before deletion")
before(function(dm3, "dm_set_ext"), "hd_home_exit_reserved(cmnd->val[2]", "link_rom", "reverse reservation before either edit")
before(function(dm3, "dm_set_xflg"), "hd_home_exit_reserved", "F_CLR", "native exit flags reserved")
before(function(dm3, "dm_set_rom"), "hd_home_build_reserved", "rom_ptr->traffic =", "native room settings reserved")
for name in ("link_rom", "del_exit"):
    before(function(dm3, name), "hd_home_exit_reserved", "xp = (*rom_ptr)->first_ext", "central exit mutation reservation")
before(function(transformed["dm2.c"], "dm_add_rom"), "hd_home_build_reserved", "ff = open", "remote room creation reserved before file IO")

with tempfile.TemporaryDirectory(prefix="hollowdeep-home-native-") as temporary:
    work = Path(temporary)
    declarations = ('#include "mstruct.h"\n#include "hollowdeep_home.h"\n'
                    '#include <stdlib.h>\n#include <string.h>\n'
                    'extern void print(int,const char *,...);\nextern void zero(void *,int);\n'
                    'extern char low(char);\nextern int load_rom(int,room **);\n'
                    'extern int resave_rom(int);\nint dm_set_xflg(creature *,cmd *);\n'
                    'void link_rom(room **,short,char *);\nint del_exit(room **,char *);\n'
                    'void expand_exit_name(char *);\nint opposite_exit_name(char *,char *);\n')
    names = ("link_rom", "del_exit", "expand_exit_name", "opposite_exit_name",
             "dm_set_ext", "dm_set_xflg", "dm_set_rom")
    (work / "native.c").write_text(declarations + "\n".join(function(dm3, name) for name in names))
    (work / "ranges.c").write_text(ranges)
    flags = ["-std=gnu99", "-I", str(source), "-I", str(engine / "extensions")]
    if args.sanitize:
        flags += ["-g", "-O1", "-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
    strict = [*flags, "-Wall", "-Wextra", "-Werror"]
    subprocess.run([args.cc, *flags, "-DHD_HOME_NATIVE", "-c", str(work / "native.c"), "-o", str(work / "native.o")], check=True)
    subprocess.run([args.cc, *strict, "-DHD_HOME_NATIVE", "-c", str(work / "ranges.c"), "-o", str(work / "ranges.o")], check=True)
    subprocess.run([args.cc, *strict, "-c", str(engine / "extensions/hollowdeep_home.c"), "-o", str(work / "home.o")], check=True)
    executable = work / "home-native-build"
    subprocess.run([args.cc, *strict, str(engine / "tests/home_build_test.c"), str(work / "native.o"),
                    str(work / "ranges.o"), str(work / "home.o"), "-o", str(executable)], check=True)
    subprocess.run(([args.runner] if args.runner else []) + [str(executable)], check=True, timeout=30, cwd=work)
print(f"{checks} native home integration checks passed across {len(transformed)} pinned files.")

#!/usr/bin/env python3
"""Prove staging refuses unknown mutation/dispatch paths and never writes inputs."""
import argparse
import hashlib
from pathlib import Path
import tempfile
import unittest
from stage_native import NATIVE, SUPPORT, stage, transform

class StageTests(unittest.TestCase):
    def setUp(self):
        self.raw = {p.name: p.read_bytes() for p in SOURCE.iterdir()
                    if p.is_file() and not p.is_symlink() and (p.name == "Makefile" or p.suffix in (".c", ".h", ".inc"))}
    def reject(self, file, old, new):
        changed = dict(self.raw)
        self.assertIn(old, changed[file])
        changed[file] = changed[file].replace(old, new, 1)
        with self.assertRaises(ValueError):
            transform(changed)
    def test_exact_source(self):
        result = transform(self.raw)
        self.assertTrue(set(SUPPORT) <= set(result))
        self.assertEqual(result["command1.c"].count(b"hd_finder_native_login(fd);"), 2)
        self.assertEqual(result["hollowdeep_social.c"].count(b"hd_finder_native_command(player, command)"), 1)
        self.assertEqual(result["hollowdeep_staff.c"].count(b"hd_finder_native_withdraw_name(target)"), 2)
        self.assertEqual(set(result) - set(self.raw), set(SUPPORT))
        self.assertTrue(all(result[k] == self.raw[k] for k in self.raw if k not in NATIVE))
    def test_dispatch_changes(self):
        self.reject("hollowdeep_social.c", b"return party_view(player, command, 1);", b"return party_view(player, command, 0);")
    def test_login_path_changes(self):
        self.reject("command1.c", b"hd_game_log_event(Ply[fd].ply, HD_GAME_JOIN);", b"/* missing login hook */")
    def test_extra_visibility_writer(self):
        changed = dict(self.raw)
        changed["magic3.c"] += b"\nvoid alternate(creature *p) { F_SET(p, PINVIS); }\n"
        with self.assertRaises(ValueError):
            transform(changed)
    def test_missing_disconnect(self):
        self.reject("io.c", b"ctag\t*crm, *ctemp;", b"ctag\t*crm, *other;")
    def test_duplicate_source(self):
        changed = dict(self.raw)
        changed["finder.c"] = b"/* existing finder */"
        with self.assertRaises(ValueError):
            transform(changed)
    def test_source_only_and_unchanged_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp) / "input", Path(tmp) / "output"
            source.mkdir()
            for name, content in self.raw.items():
                (source / name).write_bytes(content)
            (source / "frp.new").write_bytes(b"not a binary")
            before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir()}
            result = stage(source, output)
            self.assertEqual(set(result), set(NATIVE) | set(SUPPORT))
            self.assertFalse((output / "frp.new").exists())
            self.assertTrue((output / "party-finder-stage.json").exists())
            after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir()}
            self.assertEqual(before, after)
            with self.assertRaises(ValueError):
                stage(source, output)
            self.assertEqual(before, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir()})
    def test_spy_dispatch_and_no_socket_capture(self):
        result = transform(self.raw)
        self.assertIn(b'"spy", 122, dm_spy', result["global.c"])
        self.assertNotIn(b'scwrite(Spy[', result["io.c"])
        self.assertNotIn(b'WriteFile((HANDLE)Spy[', result["io.c"])
        self.assertNotIn(b'if(Spy[fh]', result["io.c"])
        self.assertIn(b'hd_spy_output(fd, msg)', result["io.c"])
        self.assertIn(b'hd_spy_logout(fd)', result["io.c"])
        self.assertIn(b'hd_spy_command(ply_ptr, cmnd)', result["dm2.c"])
        self.assertNotIn(b'F_SET(ply_ptr, PSPYON)', result["dm2.c"])
    def test_showid_registration_and_original_identify(self):
        result = transform(self.raw)
        self.assertIn(b'"showid", 245, hd_showid', result["global.c"])
        self.assertIn(b'"id", 245, hd_identify', result["global.c"])
        self.assertIn(b'#include "native_showid.inc"', result["hollowdeep_game.c"])
        self.assertIn(b'normal channel restrictions'.lower(), result["hollowdeep_help.c"].lower())
        self.reject("global.c", b'{ "id", 245, hd_identify },', b'{ "id", 245, other },')
    def test_event_board_dispatch_and_support(self):
        result = transform(self.raw)
        self.assertIn(b'#include "native_event.inc"', result["native_bridge.c"])
        self.assertIn(b'event_command(p, command->fullstr', result["native_bridge.c"])
        self.assertIn(b'Event Board: hparty events', result["hollowdeep_help.c"])
        self.assertIn(b'native_event.inc', result["Makefile"])
    def test_cooldowns_registration_and_review(self):
        result = transform(self.raw)
        self.assertIn(b'"cooldowns", 97, skills', result["global.c"])
        self.assertIn(b'#include "native_cooldowns.inc"', result["hollowdeep_help.c"])
        self.assertIn(b'Native cooldowns: cooldowns', result["hollowdeep_help.c"])
        self.assertIn(b'hollowdeep_help.o: native_cooldowns.inc', result["Makefile"])
        self.reject("command9.c", b"600L", b"601L")
        self.reject("command12.c", b"600L", b"601L")
        self.reject("command5.c", b"LT_SERCH", b"LT_HIDES")
    def test_daily_registration_and_quota_semantics(self):
        result = transform(self.raw)
        self.assertIn(b'"daily", 97, skills', result["global.c"])
        self.assertIn(b'#include "native_daily.inc"', result["hollowdeep_help.c"])
        self.assertIn(b'Daily quotas: daily', result["hollowdeep_help.c"])
        self.assertIn(b'daily | skills daily: view your native daily quotas', result["hollowdeep_help.c"])
        self.assertIn(b'native_daily.inc', result["Makefile"])
        self.reject("global.c", b'{ "hcommands", 84, hcommands },', b'{ "daily", 84, hcommands },')
        self.reject("misc.c", b"time1.tm_yday != time2.tm_yday", b"time1.tm_mday != time2.tm_mday")
        self.reject("player.c", b"daily[DL_BROAD].max = 5", b"daily[DL_BROAD].max = 7")
        self.reject("magic5.c", b"DL_FHEAL", b"DL_TRACK")
        self.reject("magic4.c", b"DL_ENCHA", b"DL_CHARM")
        self.reject("dm4.c", b"daily[DL_BROAD].cur = 0", b"daily[DL_BROAD].cur = 1")
        self.reject("hollowdeep_remort.c", b"result.daily[i].cur = result.daily[i].max;", b"result.daily[i].cur = 0;")
        changed = dict(self.raw)
        changed["unexpected.c"] = b"void custom(creature *p) { dec_daily(&p->daily[6]); }"
        with self.assertRaises(ValueError):
            transform(changed)

    def test_skillmaster_preview_and_policy_reference(self):
        result = transform(self.raw)
        self.assertIn(b'"skillmaster", 97, skills', result["global.c"])
        self.assertIn(b'#include "native_skillmaster.inc"', result["hollowdeep_help.c"])
        self.assertIn(b"Skillmaster preview: skills trainer", result["hollowdeep_help.c"])
        self.assertEqual(result["skillmaster.h"], (Path(__file__).parent.parent / "skillmaster" / "skillmaster.h").read_bytes())
        self.assertEqual(result["room.c"], self.raw["room.c"])
        self.assertIn(b"native_skillmaster.inc skillmaster.h", result["Makefile"])
        self.reject("global.c", b'{ "hcommands", 84, hcommands },', b'{ "skillmaster", 84, hcommands },')
        self.reject("room.c", b'ply_ptr->race == ELF', b'ply_ptr->race == HUMAN')

    def test_compare_registration_and_scope(self):
        result = transform(self.raw)
        self.assertIn(b'"compare", 245, hd_compare', result["global.c"])
        self.assertIn(b'"id", 245, hd_identify', result["global.c"])
        self.assertIn(b'#include "native_compare.inc"', result["hollowdeep_game.c"])
        self.assertIn(b'compare <item keyword> [number]', result["hollowdeep_help.c"])
        self.assertIn(b'hollowdeep_game.o: native_showid.inc native_compare.inc', result["Makefile"])
        self.reject("command3.c", b"case NECK:", b"case NECK2:")
    def test_huntguide_registration_and_catalog(self):
        from huntguide_catalog import render, CATALOG
        result = transform(self.raw)
        self.assertIn(b'"huntguide", 84, hd_huntguide', result["global.c"])
        self.assertIn(b'"hcommands", 84, hcommands', result["global.c"])
        self.assertIn(b'#include "native_huntguide.inc"', result["hollowdeep_help.c"])
        self.assertEqual(result["native_huntguide_data.inc"], render().encode())
        self.assertEqual(CATALOG.read_text(), render())
    def test_huntplan_shares_catalog_and_party_bridge(self):
        result = transform(self.raw)
        self.assertIn(b'#include "native_huntplan.inc"', result["native_bridge.c"])
        self.assertIn(b'huntplan_command(p, command->fullstr', result["native_bridge.c"])
        self.assertIn(b'#include "native_huntguide_catalog.h"', result["native_huntguide.inc"])
        self.assertIn(b'#include "native_huntguide_catalog.h"', result["native_huntplan.inc"])
        self.assertIn(b'hparty huntplan (same-room party level bands)', result["hollowdeep_help.c"])
        self.assertIn(b'native_huntplan.inc', result["Makefile"])
    def test_firststeps_discovery_and_collision(self):
        result = transform(self.raw)
        self.assertIn(b'"firststeps", 265, hd_firststeps', result["global.c"])
        self.assertIn(b'#include "native_firststeps.inc"', result["hollowdeep_help.c"])
        self.assertIn(b'firststeps [gear|combat|magic|progress|party]', result["hollowdeep_help.c"])
        self.assertIn(b'native_firststeps.inc', result["Makefile"])
        self.reject("global.c", b'{ "hcommands", 84, hcommands },', b'{ "hcommands", 265, hcommands },')
        self.reject("global.c", b'{ "hcommands", 84, hcommands },', b'{ "firststeps", 84, hcommands },')
    def test_proficiency_command_collision_and_discovery(self):
        result = transform(self.raw)
        self.assertIn(b'"proficiencies", 266, hd_proficiencies', result["global.c"])
        self.assertIn(b'"prof", 266, hd_proficiencies', result["global.c"])
        self.assertIn(b'#include "native_proficiencies.inc"', result["hollowdeep_help.c"])
        self.assertIn(b"Combat training: proficiencies", result["hollowdeep_help.c"])
        self.assertIn(b"native_proficiencies.inc", result["Makefile"])
        self.reject("global.c", b'{ "hcommands", 84, hcommands },', b'{ "hcommands", 266, hcommands },')
        self.reject("global.c", b'{ "hcommands", 84, hcommands },', b'{ "prof", 84, hcommands },')
        self.assertEqual(result["player.c"], self.raw["player.c"])

    def test_spy_ignores_unrelated_registry(self):
        changed = dict(self.raw)
        # An independent registry may reuse a command ID without dispatching
        # interpreter commands through that number.
        extra = b'\nstruct { char *name; int id; int (*fn)(); } other_registry[] = { {"other", 1, unrelated_handler} };\n'
        changed["global.c"] += extra
        result = transform(changed)
        self.assertTrue(result["global.c"].endswith(extra))
    def test_spy_rejects_unparsed_command_table_entry(self):
        self.reject("global.c", b'{ "north", 1, move },',
                    b'{ "north", 1, (alternate_handler) },')
    def test_spy_rejects_missing_or_duplicate_command_table(self):
        self.reject("global.c", b'} cmdlist[] = {', b'} other_commands[] = {')
        changed = dict(self.raw)
        changed["global.c"] += b'\nstruct dummy cmdlist[] = { {"north", 1, move}\n};\n'
        with self.assertRaisesRegex(ValueError, "Expected one native command table"):
            transform(changed)
    def test_spy_changed_gameplay_handler(self):
        self.reject("global.c", b'"inventory", 6, inventory', b'"inventory", 6, psend')
    def test_reviewed_player_store_chain(self):
        changed = dict(self.raw)
        old = b'#include "mstruct.h"'
        shim = b'#include "hd_player_store.h"'
        changed["command1.c"] = changed["command1.c"].replace(old, shim, 1)
        changed["hd_player_store.h"] = old + b"\n"
        result = transform(changed)
        self.assertIn(shim + b'\n#include "native_bridge.h"', result["command1.c"])
        changed["hd_player_store.h"] = b"/* missing declarations */\n"
        with self.assertRaises(ValueError):
            transform(changed)
    def test_reviewed_housing_legacy_forwarding(self):
        changed = dict(self.raw)
        old = b'\t\t\tif(Spy[i] > -1) {'
        protected = (b'\t\t\tif(Spy[i] > -1\n#ifdef HD_HOME_NATIVE\n'
                     b'\t\t\t\t&& (!Ply[i].ply || !hd_home_is_room(Ply[i].ply->rom_num))\n'
                     b'#endif\n\t\t\t) {')
        self.assertIn(old, changed["io.c"])
        # Scope the substitution to the raw-input block, not teardown.
        changed["io.c"] = changed["io.c"].replace(old, protected, 1)
        result = transform(changed)
        self.assertNotIn(b'scwrite(Spy[', result["io.c"])
        changed["io.c"] = changed["io.c"].replace(b'!hd_home_is_room(Ply[i].ply->rom_num)', b'1', 1)
        with self.assertRaises(ValueError):
            transform(changed)
    def test_unknown_legacy_spy_hook(self):
        changed = dict(self.raw)
        changed["magic3.c"] += b"\nvoid alternate(int fd) { Spy[fd] = 1; }\n"
        with self.assertRaises(ValueError):
            transform(changed)
    def test_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "input"
            source.mkdir()
            (source / "mstruct.h").symlink_to(SOURCE / "mstruct.h")
            with self.assertRaises(ValueError):
                stage(source, Path(tmp) / "output")
            self.assertFalse((Path(tmp) / "output").exists())

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    SOURCE = args.source.resolve()
    unittest.main(argv=[__file__], verbosity=2)

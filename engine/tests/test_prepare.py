#!/usr/bin/env python3
"""Offline preparation checks; pass the unchanged original distribution archive."""
import argparse
import importlib.util
from pathlib import Path
import re
import tarfile
import tempfile
import unittest

arguments = argparse.ArgumentParser()
arguments.add_argument('--archive', type=Path, required=True)
args, remaining = arguments.parse_known_args()
spec = importlib.util.spec_from_file_location('hollowdeep_manage', Path(__file__).resolve().parents[1] / 'manage.py')
manage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(manage)


class PrepareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='hollowdeep-prepare-test-')
        cls.root = Path(cls.temporary.name)
        cls.world = manage.prepare_archive(args.archive, cls.root / 'world', 'Realmkeeper')

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_preserves_world_and_notices_without_old_accounts_or_binaries(self):
        self.assertTrue(any((self.world / 'rooms').iterdir()))
        self.assertTrue((self.world / 'bin/COPYRIGHT').is_file())
        self.assertTrue((self.world / 'bin/DISCLAIMER').is_file())
        self.assertFalse(any(path.is_file() for path in (self.world / 'player').rglob('*')))
        self.assertFalse((self.world / 'src_3.00/frp.new').exists())
        self.assertEqual((self.world / 'help/help.54').read_bytes(), (self.world / 'help/help.53').read_bytes())
        self.assertFalse((self.world / 'help/help.54').is_symlink())

    def test_uses_only_selected_admin_and_local_runtime_paths(self):
        header = (self.world / 'src_3.00/mtype.h').read_text(encoding='latin-1')
        names = re.findall(r'^#define DMNAME\d*\s+"([^"]*)"', header, re.M)
        self.assertEqual(names, ['Realmkeeper', '', '', '', '', '', ''])
        self.assertIn('#define PLAYERPATH "player"', header)
        self.assertEqual(manage.load_work(self.world)[1]['default_bind'], '127.0.0.1')

    def test_registers_extension_and_uses_32_bit_foreground_build(self):
        source = self.world / 'src_3.00'
        table = (source / 'global.c').read_text(encoding='latin-1')
        for number, command in enumerate(manage.EXTENSION_COMMANDS, 84):
            self.assertIn(f'{{ "{command}", {number}, {command} }}', table)
            self.assertTrue((self.world / 'help' / f'help.{number}').is_file())
        makefile = (source / 'Makefile').read_text()
        self.assertIn('-m32', makefile)
        self.assertIn('-DDEBUG', makefile)
        io = (source / 'io.c').read_text(encoding='latin-1')
        self.assertIn('getenv("HOLLOWDEEP_BIND") : "127.0.0.1"', io)
        self.assertIn('fd >= Tablesize || fd >= PMAX', io)
        self.assertIn('signal(SIGTERM, SIG_DFL)', io)
        self.assertIn('hollowdeep_staff.o', makefile)
        self.assertIn('hollowdeep_stance.o', makefile)
        self.assertIn('hollowdeep_build.o', makefile)
        self.assertIn('hollowdeep_ranges.o', makefile)
        self.assertIn('hollowdeep_bonus.o', makefile)
        self.assertIn('hollowdeep_remort.o', makefile)
        self.assertIn('hollowdeep_home.o', makefile)
        self.assertIn('hollowdeep.o: hollowdeep_journal.inc', makefile)
        self.assertNotIn('HD74_PRIVATE_NATIVE', makefile)
        self.assertNotIn('HD_HOME_NATIVE', makefile)
        self.assertNotIn('hd_player_store.o', makefile)
        self.assertNotIn('hd_home_store.inc', makefile)
        self.assertIn('#include "hollowdeep_remort.h"', table)
        self.assertIn('#include "hollowdeep_home.h"', table)
        self.assertIn('{ "group", 20, hd_group }', table)
        self.assertIn('{ "party", 20, hd_group }', table)
        self.assertIn('hd_party_grouped(ply_ptr)', (source / "player.c").read_text(encoding="latin-1"))
        self.assertIn('hd_who_progress(fd, Ply[i].ply)', (source / "command5.c").read_text(encoding="latin-1"))
        for number, command, handler in ((243, 'remort', 'hd_remort'),
                                         (243, 'rebirth', 'hd_remort'),
                                         (244, 'hhome', 'hd_home'),
                                         (244, 'home', 'hd_home'),
                                         (250, 'journal', 'hd_journal'),
                                         (250, 'hjournal', 'hd_journal'),
                                         (201, 'hprogress', 'hd_remort_progress')):
            self.assertIn(f'{{ "{command}", {number}, {handler} }}', table)
            self.assertTrue((self.world / 'help' / f'help.{number}').is_file())
        self.assertEqual((source / 'hollowdeep_remort.c').read_bytes(),
                         (manage.ROOT / 'extensions/hollowdeep_remort.c').read_bytes())
        for name in ('hollowdeep_home.c', 'hollowdeep_home.h', 'hd_home_store.h', 'hd_home_record.h', 'hollowdeep_journal.inc'):
            self.assertEqual((source / name).read_bytes(), (manage.ROOT / 'extensions' / name).read_bytes())
        self.assertFalse((source / 'hd_home_store.inc').exists())
        self.assertFalse((self.world / 'rooms/r08500').exists())
        self.assertEqual((source / 'creature.c').read_text().count('hd_bonus_xp('), 1)
        self.assertIn('hd_party_award_shared(&party, crt_ptr)', (source / 'creature.c').read_text())
        self.assertEqual((source / 'creature.c').read_text().count('hd_bonus_gold('), 1)
        self.assertEqual((source / 'command2.c').read_text().count('hd_bonus_can_take_gold('), 4)
        dispatch = (source / 'command1.c').read_text(encoding='latin-1')
        self.assertIn('hd_staff_blocks_command(Ply[fd].ply, cmdlist[cmdno].cmdno)', dispatch)
        self.assertEqual((source / 'command5.c').read_text(encoding='latin-1').count('hd_stance_threshold('), 1)
        self.assertEqual((source / 'combat.c').read_text(encoding='latin-1').count('hd_stance_threshold('), 2)

    def test_say_echoes_once_and_preserves_room_and_silence_checks(self):
        source = self.world / 'src_3.00'
        command2 = (source / 'command2.c').read_text(encoding='latin-1')
        say = command2[command2.index('int say('):]
        say = say[:say.index('\n}\n')]
        self.assertNotIn('PLECHO', say)
        self.assertNotIn('Ok.', say)
        self.assertEqual(say.count('You say,'), 1)
        self.assertIn('broadcast_rom(fd, rom_ptr->rom_num, "%M says, \\"%s\\""'.replace('\\\\', '\\'), say)
        self.assertLess(say.index('PSILNC'), say.index('You say,'))
        self.assertLess(say.index('Say what?'), say.index('You say,'))
        self.assertIn('You always see the message you sent', (self.world / 'help/help.4').read_text())

    def test_modern_compiler_declarations_and_message_lengths(self):
        source = self.world / 'src_3.00'
        declarations = (source / 'mextern.h').read_text(encoding='latin-1')
        globals_ = (source / 'global.c').read_text(encoding='latin-1')
        size = re.search(r'Weather\[(\d+)\]', declarations).group(1)
        self.assertEqual(size, re.search(r'Weather\[(\d+)\]', globals_).group(1))
        updates = (source / 'update.c').read_text(encoding='latin-1')
        for message in (r'\n\rThe Watcher has locked your account.\n\r',
                        r'\n\rSend questions to auth@moria.bio.uci.edu.\n\r'):
            self.assertIn(f'"{message}", sizeof("{message}") - 1)', updates)

    def test_does_not_replace_existing_world(self):
        marker = self.world / 'player' / 'DoNotReplace'
        marker.write_text('saved character')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            manage.prepare_archive(args.archive, self.world, 'Realmkeeper')
        self.assertEqual(marker.read_text(), 'saved character')
        marker.unlink()

    def test_fresh_world_has_bard_stage_and_preserves_public_route(self):
        stage = (self.world / 'rooms/r02048').read_bytes()
        self.assertEqual(stage[184], 0x48)
        self.assertIn(b'Bards may train here when they have enough experience and gold.', stage)
        self.assertIn(b'Use hclass progress to review the requirements, then use train.', stage)
        with tarfile.open(args.archive) as archive:
            for number in (2034, 2047):
                name = f'rooms/r{number:05d}'
                self.assertEqual((self.world / name).read_bytes(), archive.extractfile(name).read())

    def test_fresh_world_has_all_academy_halls(self):
        import struct
        entrance = (self.world / 'rooms/r01000').read_bytes()
        def exits(raw):
            return [(raw[484+i*44:504+i*44].split(b'\0')[0].decode(),
                     struct.unpack_from('<h',raw,504+i*44)[0])
                    for i in range(struct.unpack_from('<i',raw,480)[0])]
        self.assertIn(('academy',8971),exits(entrance))
        lobby = (self.world / 'rooms/r08971').read_bytes()
        self.assertIn(('out',1000),exits(lobby))
        self.assertEqual(len(exits(lobby)),11)
        for class_id in range(1,11):
            data = (self.world / f'rooms/r{8971+class_id:05d}').read_bytes()
            self.assertEqual(data[96:104],bytes(8))
            self.assertEqual(data[192:456],bytes(264))
            actual = sum(1<<i for i in range(4) if data[184]&(1<<(6-i)))
            self.assertEqual(actual,class_id)
            self.assertEqual(exits(data),[('out',8971)])
            self.assertIn(8971+class_id,[n for _,n in exits(lobby)])
            self.assertTrue(data[185]&8)

    def test_bad_archive_and_invalid_admin_fail_before_creation(self):
        damaged = self.root / 'damaged.tar.gz'
        damaged.write_bytes(b'not the verified source archive')
        destination = self.root / 'refused'
        with self.assertRaisesRegex(ValueError, 'checksum'):
            manage.prepare_archive(damaged, destination, 'Realmkeeper')
        self.assertFalse(destination.exists())
        with self.assertRaisesRegex(ValueError, 'Admin'):
            manage.prepare_archive(args.archive, destination, '../admin')
        self.assertFalse(destination.exists())

    def test_extension_sync_backs_up_edits_without_changing_core_source(self):
        target = self.world / 'src_3.00/hollowdeep.c'
        original = target.read_bytes()
        edited = original + b'\n/* A local source change worth retaining. */\n'
        target.write_bytes(edited)
        core = (self.world / 'src_3.00/global.c').read_bytes()
        manage.sync_extensions(self.world)
        self.assertEqual(target.read_bytes(), original)
        backups = list(self.world.glob('extension-backup-*/hollowdeep.c'))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), edited)
        self.assertEqual((self.world / 'src_3.00/global.c').read_bytes(), core)

    def test_extension_sync_does_not_apply_bard_patch_to_existing_rooms(self):
        room = self.world / 'rooms/r02048'
        prepared = room.read_bytes()
        with tarfile.open(args.archive) as archive:
            previous_room = archive.extractfile('rooms/r02048').read()
        try:
            room.write_bytes(previous_room)
            manage.sync_extensions(self.world)
            self.assertEqual(room.read_bytes(), previous_room)
        finally:
            room.write_bytes(prepared)

    def test_journal_include_sync_stays_in_source_and_requires_registered_commands(self):
        source = self.world / 'src_3.00'
        target = source / 'hollowdeep_journal.inc'
        original = target.read_bytes()
        table = source / 'global.c'
        original_table = table.read_text(encoding='latin-1')
        try:
            target.write_bytes(original + b'\n/* retained local edit */\n')
            table.write_text(original_table.replace('{ "journal", 250, hd_journal }',
                                                   '{ "journal", 250, obsolete_journal }'))
            with self.assertRaisesRegex(ValueError, 'guarded'):
                manage.sync_extensions(self.world)
            self.assertTrue(target.read_bytes().endswith(b'/* retained local edit */\n'))
            table.write_text(original_table)
            manage.sync_extensions(self.world)
            self.assertEqual(target.read_bytes(), original)
            self.assertFalse((self.world / 'help/hollowdeep_journal.inc').exists())
            self.assertTrue(any(self.world.glob('extension-backup-*/hollowdeep_journal.inc')))
        finally:
            table.write_text(original_table)
            target.write_bytes(original)

    def test_old_remort_build_or_dispatch_requires_guarded_update(self):
        source = self.world / 'src_3.00'
        table = source / 'global.c'
        makefile = source / 'Makefile'
        original_table, original_make = table.read_text(), makefile.read_text()
        stage = (self.world / 'rooms/r02048').read_bytes()
        cases = ((makefile, 'hollowdeep_remort.o', ''),
                 (table, '#include "hollowdeep_remort.h"', ''),
                 (table, '{ "remort", 243, hd_remort }', '{ "remort", 243, old_remort }'),
                 (table, '{ "rebirth", 243, hd_remort }', '{ "rebirth", 243, old_remort }'),
                 (table, '{ "hprogress", 201, hd_remort_progress }', '{ "hprogress", 201, old_progress }'))
        try:
            for path, before, after in cases:
                with self.subTest(path=path.name, missing=before):
                    table.write_text(original_table)
                    makefile.write_text(original_make)
                    original = path.read_text()
                    self.assertIn(before, original)
                    path.write_text(original.replace(before, after, 1))
                    backups = set(self.world.glob('extension-backup-*'))
                    with self.assertRaisesRegex(ValueError, 'guarded'):
                        manage.sync_extensions(self.world)
                    self.assertEqual(set(self.world.glob('extension-backup-*')), backups)
                    self.assertEqual((self.world / 'rooms/r02048').read_bytes(), stage)
        finally:
            table.write_text(original_table)
            makefile.write_text(original_make)

    def test_old_home_build_or_dispatch_requires_guarded_update(self):
        source = self.world / 'src_3.00'
        table, makefile = source / 'global.c', source / 'Makefile'
        original_table, original_make = table.read_text(), makefile.read_text()
        cases = ((makefile, 'hollowdeep_home.o', ''),
                 (table, '#include "hollowdeep_home.h"', ''),
                 (table, '{ "hhome", 244, hd_home }', '{ "hhome", 244, old_home }'),
                 (table, '{ "home", 244, hd_home }', '{ "home", 244, old_home }'))
        try:
            for path, before, after in cases:
                with self.subTest(path=path.name, missing=before):
                    table.write_text(original_table); makefile.write_text(original_make)
                    original = path.read_text()
                    self.assertIn(before, original)
                    path.write_text(original.replace(before, after, 1))
                    backups = set(self.world.glob('extension-backup-*'))
                    with self.assertRaisesRegex(ValueError, 'guarded'):
                        manage.sync_extensions(self.world)
                    self.assertEqual(set(self.world.glob('extension-backup-*')), backups)
        finally:
            table.write_text(original_table); makefile.write_text(original_make)


if __name__ == '__main__':
    unittest.main(argv=['test_prepare.py', *remaining])

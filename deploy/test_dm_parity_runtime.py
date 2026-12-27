#!/usr/bin/env python3
"""Native socket regression for DM aliases; disposable localhost only."""
import argparse
import importlib.util
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine/tests'))
from test_runtime import (PLAIN_PROMPT, SmokeFailure, available_port, connect,
                          help_pattern, stop, wait_for_completed_quit)

DENIED = 'Native caretaker/DM permission required'
INSPECT = ('*rcheck', '*mcheck', '*ocheck', '*activec', '*activeo', '*rspawns', '*mtemplate', '*otemplate', '*mrefs', '*orefs')
BUILD = ('*rbuild', '*rset', '*rdescribe', '*link', '*blist', '*rname', '*runlink', '*rtraffic', '*rspawn', '*rperm', '*rrespawn', '*rpermobj', '*rorespawn', '*rlevels', '*rflagset', '*xdoor', '*xflagset')
MOD = ('*boot', '*mute', '*unmute')
EDIT = ('*mset', '*oset', '*mcreate', '*ocreate', '*mcopy', '*ocopy', '*mloot', '*mdescribe', '*odescribe', '*mbehavior', '*owearslot')


def check_index(response, allowed, denied=()):
    for word in allowed:
        if not re.search(r'(?<!\S)' + re.escape(word) + r'(?!\S)', response):
            raise SmokeFailure('missing registered staff command: ' + word)
    for word in denied:
        if re.search(r'(?<!\S)' + re.escape(word) + r'(?!\S)', response):
            raise SmokeFailure('unavailable staff command exposed: ' + word)


def replay(args):
    spec = importlib.util.spec_from_file_location('dm_manage', ROOT / 'engine/manage.py')
    manage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(manage)
    passwords = [secrets.token_hex(6) for _ in range(3)]
    clients = []
    with tempfile.TemporaryDirectory(prefix='hollowdeep-dm-parity-') as tmp:
        base = Path(tmp)
        world = manage.prepare_archive(args.archive.resolve(), base / 'world', 'Realmkeeper')
        subprocess.run([sys.executable, str(ROOT / 'engine/manage.py'), 'build',
                        '--work', str(world), '--cc', args.cc], check=True, timeout=240)
        # Emit a deterministic native monster record only in the disposable world.
        compiler = base / 'native-records'
        subprocess.run([args.cc, '-I', str(world / manage.SOURCE_DIR),
                        str(ROOT / 'deploy/oceancrest-native-records.c'), '-o', str(compiler)],
                       check=True, timeout=60)
        record = subprocess.check_output([str(compiler), 'monster', 'Replay shore crab', 'crab',
                                           'A synthetic crab.', '3', '24', '40', '8', '1', '4',
                                           '10', '18', '0'])
        template_path = world / 'objmon/m09'
        with template_path.open('r+b' if template_path.exists() else 'w+b') as stream:
            stream.seek(len(record))
            stream.write(record)
            stream.seek(10 * len(record))
            stream.write(bytes(3 * len(record)))
        object_source = base / 'object-fixture.c'
        object_source.write_text(
            '#include "mstruct.h"\n#include <stdio.h>\n#include <string.h>\n'
            'int main(void) { object o={0}; strcpy(o.name,"Replay amber blade"); '
            'strcpy(o.key[0],"blade"); o.value=123; o.ndice=2; o.sdice=6; '
            'o.type=SHARP; o.wearflag=WIELD; o.shotsmax=o.shotscur=20; '
            'return fwrite(&o,sizeof o,1,stdout)!=1; }\n')
        object_compiler = base / 'object-fixture'
        subprocess.run([args.cc, '-I', str(world / manage.SOURCE_DIR), str(object_source),
                        '-o', str(object_compiler)], check=True, timeout=60)
        item = subprocess.check_output([str(object_compiler)])
        if len(item) != 352:
            raise SmokeFailure('unexpected native object record size')
        item_path = world / 'objmon/o09'
        with item_path.open('r+b' if item_path.exists() else 'w+b') as stream:
            stream.seek(len(item))
            stream.write(item)
            stream.seek(10 * len(item))
            stream.write(bytes(3 * len(item)))
        executable = world / manage.SOURCE_DIR / 'frp.new'
        if executable.read_bytes()[:5] != b'\x7fELF\x01':
            raise SmokeFailure('expected ELF32 build')
        port = available_port(0)
        with (base / 'engine.log').open('ab') as log:
            def launch():
                return subprocess.Popen([str(executable), str(port), '-r'], cwd=world,
                                        env={**os.environ, 'HOLLOWDEEP_BIND': '127.0.0.1'},
                                        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)

            def join(index, name, *, owner=False, existing=False):
                client = connect(port, process, passwords, **({'prompt_pattern': PLAIN_PROMPT} if owner else {}))
                clients.append(client)
                if existing:
                    client.login(name, passwords[index], **({'welcome': 'Realmkeeper the '} if owner else {}))
                else:
                    client.create(name, passwords[index])
                return client

            process = launch()
            try:
                admin = join(0, 'Smokehero')
                mod = join(1, 'Smokefriend')
                owner = join(2, 'Realmkeeper', owner=True)
                for command in ('*dm', '*cflags player', '*rbuild info', '*rset name No',
                                '*rdescribe No', '*link north 2', '*blist',
                                '*boot Smokefriend', '*mute Smokefriend 1', '*unmute Smokefriend',
                                '*rcheck', '*mcheck nobody', '*ocheck nothing', '*activec', '*activeo',
                                '*rname No', '*runlink north', '*rtraffic 100', '*rspawns', '*mtemplate 901', '*rspawn 1 901', '*rperm 1 901 3600', '*rrespawn 1 3600', '*rpermobj 1 912 3600', '*rorespawn 1 3600', '*rlevels 3 10', '*rflagset indoors on', '*xdoor north closable 60', '*xflagset north secret on'):
                    admin.command(command, DENIED)
                admin.command('save', 'Player saved.')
                mod.command('save', 'Player saved.')
                owner.command('hstaff grant Smokehero admin', 'now has the admin role')
                owner.command('hstaff grant Smokefriend mod', 'now has the mod role')
                check_index(owner.command('*dm', 'Total DM commands:'), INSPECT + BUILD + MOD + EDIT + ('*dm', '*cflags'))
                check_index(owner.command('*dm all', 'Commands with help:'), INSPECT + BUILD + MOD + EDIT)
                check_index(admin.command('*dm all', 'Commands with help:'), BUILD + MOD, INSPECT + EDIT)
                check_index(mod.command('*dm all', 'Commands with help:'), MOD, INSPECT + BUILD + EDIT)
                owner.command('*dmhelp rcheck', help_pattern('DM WORLD INSPECTION', 'Read-only, native DM class required'), paginate=True)
                mod.command('*dmhelp rcheck', 'No matching DM help available')
                admin.command('*dmhelp link', help_pattern('HBUILD - World building and range assignments', 'Implementors do not gain the starred room editing aliases'), paginate=True, empty_page_eof=True)
                owner.command('*mtemplate 901', ('MONSTER TEMPLATE #901', 'Replay shore crab', 'XP 40 | Gold 8'))
                mod.command('*mtemplate 901', DENIED)
                owner.command('*otemplate 901', ('OBJECT TEMPLATE #901', 'Replay amber blade', 'Value 123 gold'))
                mod.command('*otemplate 901', DENIED)
                admin.command('*mset 901 hp 80 apply', DENIED)
                mod.command('*oset 901 value 250 apply', DENIED)
                owner.command('*mset 901 hp 80', 'PREVIEW ONLY')
                owner.command('*mtemplate 901', 'HP 24/24')
                owner.command('*mset 901 hp 80 apply', 'Template stat saved')
                owner.command('*mtemplate 901', 'HP 80/80')
                owner.command('*mset 901 xp 150 apply', 'Template stat saved')
                owner.command('*mtemplate 901', 'XP 150 | Gold 8')
                owner.command('*oset 901 value 250', 'PREVIEW ONLY')
                owner.command('*otemplate 901', 'Value 123 gold')
                owner.command('*oset 901 value 250 apply', 'Template stat saved')
                owner.command('*otemplate 901', 'Value 250 gold')
                admin.command('*mcreate 910 harbor-crab apply', DENIED)
                mod.command('*ocopy 901 911 bronze-cutlass apply', DENIED)
                owner.command('*mcreate 910 harbor-crab', 'PREVIEW ONLY')
                owner.command('*mtemplate 910', 'unavailable or invalid')
                owner.command('*mcreate 910 harbor-crab apply', 'Template 910 created and saved')
                owner.command('*mcreate 910 overwritten apply', 'not a verified empty')
                owner.command('*mtemplate 910', ('harbor crab', 'HP 12/12'))
                owner.command('*mcopy 901 911 harbor-crawler apply', 'Template 911 created and saved')
                owner.command('*mtemplate 911', ('harbor crawler', 'HP 80/80', 'XP 150 | Gold 8'))
                owner.command('*ocreate 910 armor bronze-mail', 'PREVIEW ONLY')
                owner.command('*otemplate 910', 'unavailable or invalid')
                owner.command('*ocreate 910 armor bronze-mail apply', 'Template 910 created and saved')
                owner.command('*ocreate 912 weapon bronze-sabre apply', 'Template 912 created and saved')
                owner.command('*ocopy 901 911 bronze-cutlass apply', 'Template 911 created and saved')
                owner.command('*otemplate 911', ('bronze cutlass', 'Value 250 gold'))
                owner.command('*mtemplate 901', ('Replay shore crab', 'HP 80/80'))
                owner.command('*otemplate 901', ('Replay amber blade', 'Value 250 gold'))
                print('PASS: template creation and basic copies without overwriting the source', flush=True)
                admin.command('*mloot 910 2 912 apply', DENIED)
                mod.command('*odescribe 912 apply Forbidden.', DENIED)
                owner.command('*mdescribe 910 preview A small Crab scuttles on wet rocks.', 'PREVIEW ONLY')
                owner.command('*mdescribe 910', '(empty)')
                owner.command('*mdescribe 910 apply A small Crab scuttles on wet rocks.', 'Template detail saved')
                owner.command('*mdescribe 910', 'A small Crab scuttles on wet rocks.')
                owner.command('*odescribe 912 apply A Bronze Sabre.', 'Template detail saved')
                owner.command('*odescribe 912', 'A Bronze Sabre.')
                owner.command('*mloot 910 1 912 apply', 'Use *mloot')
                owner.command('*mloot 910 2 911 apply', 'marked or special loot')
                owner.command('*mloot 910 2 912', 'PREVIEW ONLY')
                owner.command('*mloot 910', 'Slot 2: 0')
                owner.command('*mloot 910 2 912 apply', 'Template detail saved')
                owner.command('*mloot 910 3 912 apply', 'Duplicate loot IDs')
                owner.command('*mloot 910', 'Slot 2: 912 bronze sabre')
                owner.command('*mset 910 strength 14', 'PREVIEW ONLY')
                owner.command('*mset 910 strength 19 apply', 'Use *mset')
                owner.command('*mset 910 strength 14 apply', 'Template stat saved')
                owner.command('*mtemplate 910', 'STR 14')
                owner.command('*oset 912 durability 100', 'PREVIEW ONLY')
                owner.command('*oset 911 durability 100 apply', 'verified ordinary equipment')
                owner.command('*oset 912 durability 100 apply', 'Template stat saved')
                owner.command('*otemplate 912', 'Durability/uses 100/100')
                admin.command('*mbehavior 910 aggression on apply', DENIED)
                mod.command('*owearslot 910 head apply', DENIED)
                owner.command('*mbehavior 910', 'aggression off')
                owner.command('*mbehavior 910 aggression on', 'PREVIEW ONLY')
                owner.command('*mbehavior 910', 'aggression off')
                owner.command('*mbehavior 910 roaming on apply', 'Movement enabling is deferred')
                owner.command('*mbehavior 910 aggression on apply', 'Template detail saved')
                owner.command('*mbehavior 910', 'aggression on')
                owner.command('*mbehavior 910 aggression off apply', 'Template detail saved')
                owner.command('*mbehavior 910', 'aggression off')
                owner.command('*mbehavior 910 aggression on apply', 'Template detail saved')
                owner.command('*owearslot 910', 'wear slot body')
                owner.command('*owearslot 910 head', 'PREVIEW ONLY')
                owner.command('*owearslot 910', 'wear slot body')
                owner.command('*owearslot 912 head apply', 'ordinary single-slot armor')
                owner.command('*owearslot 910 ring apply', 'Use *owearslot')
                owner.command('*owearslot 910 head apply', 'Template detail saved')
                owner.command('*owearslot 910', 'wear slot head')
                print('PASS: literal descriptions, carry-table, attributes, durability, behavior and wear-slot edits', flush=True)
                owner.command('*cflags monster', 'Matching flags:')
                owner.command('*cflags player', re.compile(r'Active flags:|No matching flags\.'))
                mod.command('*cflags monster nobody', 'Native DM required')
                admin.command('*mrefs 901 8950', DENIED)
                mod.command('*orefs 912 carry 900', DENIED)
                print('PASS: registered socket commands and role-filtered DM help', flush=True)

                admin.command('hstaff grant Smokefriend implementor', 'now has the implementor role')
                mod.command('log 10', 'GAME LOG (UTC, newest first)')
                mod.command('hstaff audit', 'RECENT STAFF ACTIONS')
                mod.command('hbuild assign Smokehero 8950 50', '8950-8999')
                mod.command('hbuild ranges', 'Smokehero: 8950-8999')
                mod.command('hbuild unassign Smokehero', 'revoked immediately')
                mod.command('hbuild create 8998', 'Admin permission')
                mod.command('hdm goto 8998', 'Admin permission')
                mod.command('hstaff grant Smokehero mod', 'permission required')
                admin.command('hstaff grant Smokefriend mod', 'now has the mod role')
                mod.command('hstaff audit', 'Admin permission')
                mod.command('hbuild ranges', 'Admin permission')
                admin.command('hbuild assign Smokehero 8950', '8950-8999')
                admin.command('*blist mine', '8950-8999')
                admin.command('*blist all', 'Smokehero: 8950-8999')
                owner.command('*blist all', 'Smokehero: 8950-8999')
                admin.command('*rbuild create 8998', 'Created room 8998')
                admin.command('*rbuild create 8999', 'Created room 8999')
                admin.command('*rbuild create 8998', 'already exists')
                admin.command('hdm goto 8998', 'Teleported Smokehero to room 8998')
                admin.command('*rset name Hall of DM Parity', 'name saved')
                admin.command('*rname Hall of DM Parity', 'name saved')
                admin.command('*rtraffic 100', 'traffic 100% saved')
                admin.command('*rtraffic 0', 'traffic 0% saved')
                admin.command('*rtraffic 65', 'traffic 65% saved')
                admin.command('*rtraffic 101', 'whole percentage')
                admin.command('*rtraffic -1', 'whole percentage')
                admin.command('*rtraffic', 'traffic 65%')
                mod.command('*rtraffic 15', DENIED)
                admin.command('*rdescribe A quiet hall for testing command aliases.', 'describe saved')
                admin.command('*link north 8999', 'one-way')
                admin.command('*link north 8999', 'already exists')
                admin.command('*xdoor north', 'plain passage')
                admin.command('*xdoor north closable 29', 'Use *xdoor')
                mod.command('*xdoor north closable 60', DENIED)
                admin.command('*xdoor north closable 120', 'closable door 120 seconds saved')
                admin.command('*xdoor north', ('closable door', 'Door closed', 'auto-close 120 seconds'))
                admin.command('open north', 'You open the north.')
                admin.command('*xdoor north', 'Door open')
                admin.command('close north', 'You close the north.')
                admin.command('*xdoor north', 'Door closed')
                admin.command('*xflagset north secret on', 'secret on saved')
                admin.command('*xflagset north', 'secret on')
                admin.command('*xflagset north secret off', 'secret off saved')
                admin.command('*xdoor north plain', 'plain passage saved')
                admin.command('*runlink north', 'removed and saved')
                admin.command('*link north 8999', 'one-way')
                admin.command('*link south 2', 'one-way')
                admin.command('*runlink south', 'removed and saved')
                mod.command('*rset name Unauthorized', DENIED)
                admin.command('*rcheck', DENIED)
                owner.command('hdm goto 8998', 'Teleported Realmkeeper to room 8998')
                owner.command('*rcheck here', ('ROOM CHECK #8998: Hall of DM Parity', 'Exit north -> 8999', 'Traffic 65%'))
                owner.command('*rspawns here', ('SPAWN CHECK #8998', 'Traffic 65%', 'Random monster slots:', 'Permanent templates:'))
                admin.command('*rtraffic 0', 'traffic 0% saved')
                admin.command('*rspawn 10 901', 'slot 10 template 901 saved')
                admin.command('*rspawn', 'slot 10: 901')
                admin.command('*rspawn 10 0', 'slot 10 template 0 saved')
                admin.command('*rspawn 10 901', 'slot 10 template 901 saved')
                admin.command('*rspawn 11 901', 'Use *rspawn')
                mod.command('*rspawn 10 0', DENIED)
                owner.command('*rspawns', ('Traffic 0%', 'Random monster slots: 901'))
                admin.command('*rspawns', DENIED)
                owner.command('*activec', 'No local entries.')
                owner.command('*activeo', re.compile(r'No local entries\.|GROUND AND OWN OBJECTS'))
                owner.command('*mcheck nosuchmonster', 'No matching local keyword/selection')
                owner.command('*ocheck nosuchobject', 'No matching local keyword/selection')
                owner.command('*rcheck 8999', 'Use *rcheck')
                owner.command('look', ('Hall of DM Parity', 'A quiet hall for testing command aliases.'))
                owner.command('hdm goto 8999', 'Teleported Realmkeeper to room 8999')
                owner.command('*rlevels 3 10', 'entry levels 3-10 saved')
                admin.command('north', 'You must be at least level 3')
                owner.command('*rlevels 0 0', 'entry levels 0-0 saved')
                admin.command('north', 'New room 8999')
                admin.command('hdm goto 8998', 'Teleported Smokehero to room 8998')
                owner.command('*rlevels 3 10', 'entry levels 3-10 saved')
                owner.command('*rflagset indoors on', 'indoors on saved')
                owner.command('*rflagset dark-night on', 'dark-night on saved')
                owner.command('*rflagset dark-always on', 'other darkness flag')
                owner.command('*rflagset dark-night off', 'dark-night off saved')
                owner.command('*rperm 1 901 3600', 'slot 1 template 901 saved')
                owner.command('*rperm 2 901 3600', 'conflicts by name')
                owner.command('*rspawn 1 901', 'conflicts by name')
                owner.command('*rperm 1 clear', 'slot 1 cleared and saved')
                owner.command('*rperm 1 901 3600', 'slot 1 template 901 saved')
                initial = owner.command('*rperm', 'slot 1: template 901 | interval 3600 seconds')
                timer = re.search(r'slot 1: template 901 \| interval 3600 seconds \| last timer (\d+)', initial).group(1)
                owner.command('*rrespawn 1 7200', re.compile(r'last timer\s+preserved'))
                owner.command('*rperm', f'slot 1: template 901 | interval 7200 seconds | last timer {timer}')
                mod.command('*rpermobj 1 912 3600', DENIED)
                owner.command('*rpermobj 1 911 3600', 'protected')
                owner.command('*rpermobj 1 912 299', 'Use *rpermobj')
                owner.command('*rpermobj 1 912 3600', 'Object slot 1 template 912 saved')
                owner.command('*rpermobj 2 912 3600', 'conflicts by name')
                owner.command('*rpermobj 1 clear', 'Object slot 1 cleared and saved')
                owner.command('*rpermobj 1 912 3600', 'Object slot 1 template 912 saved')
                obj_initial = owner.command('*rpermobj', 'slot 1: template 912 | interval 3600 seconds')
                obj_timer = re.search(r'slot 1: template 912 \| interval 3600 seconds \| last timer (\d+)', obj_initial).group(1)
                owner.command('*rorespawn 1 7200', re.compile(r'last timer\s+preserved'))
                owner.command('*rpermobj', f'slot 1: template 912 | interval 7200 seconds | last timer {obj_timer}')
                owner.command('*rspawns', ('Permanent object templates:', 'object slot 1: template 912'))
                owner.command('*link south 8998', 'one-way')
                owner.command('*xdoor south closable 900', 'closable door 900 seconds saved')
                owner.command('*xflagset south secret on', 'secret on saved')
                owner.command('hdm goto 8998', 'Teleported Realmkeeper to room 8998')
                print('PASS: actual room aliases, assigned ranges and read-only native inspection', flush=True)

                mod.command('save', 'Player saved.')
                mod.command('*mute Smokehero 1', 'below your own staff role')
                admin.command('*mute Smokefriend 1441', '1-1440')
                admin.command('*mute Smokefriend 1', 'muted for 1')
                mod.command('say muted test', 'You are muted')
                admin.command('*unmute Smokefriend', 'may chat again')
                mod.command('say restored chat', 'You say, "restored chat"')
                admin.command('*boot Realmkeeper', 'below your own staff role')
                owner.command('*boot Smokefriend', 'disconnected through the engine')
                mod.close()
                wait_for_completed_quit(port, process, passwords)
                mod = join(1, 'Smokefriend', existing=True)
                mod.command('hstaff whoami', 'role: mod')
                admin.command('hdm restore Smokefriend', 'Restored Smokefriend')
                admin.command('hdm bring Realmkeeper', 'protected')
                owner.command('hstaff revoke Smokehero', 'now has the player role')
                admin.command('*rdescribe Revoked edit', DENIED)
                admin.command('*mute Smokefriend 1', DENIED)
                print('PASS: moderation hierarchy, mute/unmute, safe boot, reconnect and immediate revocation', flush=True)

                admin.quit()
                mod.quit()
                owner.quit()
                wait_for_completed_quit(port, process, passwords)
                stop(process)
                process = launch()
                owner = join(2, 'Realmkeeper', owner=True, existing=True)
                owner.command('hdm goto 8998', 'Teleported Realmkeeper to room 8998')
                owner.command('*rcheck', ('Hall of DM Parity', 'Exit north -> 8999', 'Traffic 0%'))
                owner.command('*rspawns', ('SPAWN CHECK #8998', 'Traffic 0%', 'Random monster slots: 901'))
                owner.command('*rspawn', 'slot 10: 901')
                owner.command('*mrefs 901 8950', ('Room 8998: wandering=1; permanent=0', 'Room 8999: wandering=0; permanent=1'))
                owner.command('*orefs 912 rooms 8950', 'Room 8999: wandering=0; permanent=1')
                owner.command('*orefs 912 carry 900', 'Monster 910: carry slots 2-10=1; slot 1 raw match=0')
                owner.command('*mrefs 901 0', 'Use *mrefs')
                owner.command('look', 'A quiet hall for testing command aliases.')
                owner.command('hdm goto 8999', 'Teleported Realmkeeper to room 8999')
                owner.command('*rperm', f'slot 1: template 901 | interval 7200 seconds | last timer {timer}')
                owner.command('*rpermobj', f'slot 1: template 912 | interval 7200 seconds | last timer {obj_timer}')
                owner.command('*rspawns', ('Permanent object templates:', 'object slot 1: template 912'))
                owner.command('*mtemplate 901', ('HP 80/80', 'XP 150 | Gold 8'))
                owner.command('*otemplate 901', 'Value 250 gold')
                owner.command('*xdoor south', ('closable door', 'secret on', 'Door closed', 'auto-close 900 seconds'))
                owner.command('*rlevels', 'entry levels 3-10')
                owner.command('*rflagset', ('indoors on', 'dark-night off'))
                owner.command('*mtemplate 910', ('harbor crab', 'HP 12/12', 'STR 14'))
                owner.command('*mtemplate 911', ('harbor crawler', 'HP 80/80', 'XP 150 | Gold 8'))
                owner.command('*otemplate 910', 'bronze mail')
                owner.command('*mbehavior 910', 'aggression on')
                owner.command('*owearslot 910', 'wear slot head')
                owner.command('*otemplate 911', ('bronze cutlass', 'Value 250 gold'))
                owner.command('*otemplate 912', ('bronze sabre', 'Durability/uses 100/100'))
                owner.command('*mdescribe 910', 'A small Crab scuttles on wet rocks.')
                owner.command('*odescribe 912', 'A Bronze Sabre.')
                owner.command('*mloot 910', 'Slot 2: 912 bronze sabre')
                owner.command('hstaff list', 'Smokefriend: mod')
                admin = join(0, 'Smokehero', existing=True)
                admin.command('*rbuild info', DENIED)
                print('PASS: room/exit persistence and revoked permissions after restart', flush=True)
            finally:
                for client in clients:
                    client.close()
                stop(process)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--cc', required=True)
    replay(parser.parse_args())

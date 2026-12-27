#!/usr/bin/env python3
"""Build and smoke-test original Mordor in a new, disposable localhost world.

Requires Linux and a working 32-bit compiler/runtime. This never connects to an
existing game or accepts a world path. All players, credentials and saves are
temporary. Example:
  python3 tests/test_runtime.py --archive Mordor_3.00.tar.gz --cc gcc
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
PROMPT = re.compile(r'\(-?\d+ H -?\d+ M\): ')
PLAIN_PROMPT = re.compile(r'^: ', re.MULTILINE)
PAGER_PROMPT = '[Hit Return, Q to Quit]: '
MAX_PAGER_ADVANCES = 8
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
TIMEOUT = 12
QUIT_TIMEOUT = 45
QUIT_RESPONSE = re.compile(r'Goodbye!|Please wait ([1-9][0-9]*) more seconds?\.\n')


def help_pattern(*phrases):
    """Require ordered literal phrases, allowing native whitespace wrapping."""
    patterns = [r'(?<!\S)' + r'\s+'.join(re.escape(word) for word in phrase.split()) + r'(?!\S)'
                for phrase in phrases]
    return re.compile(r'.*?'.join(patterns), re.DOTALL)


class SmokeFailure(Exception):
    pass


class Client:
    """Small incremental Telnet reader; sends only ordinary test input lines."""
    def __init__(self, connection, process, passwords, *, prompt_pattern=PROMPT):
        self.connection = connection
        self.process = process
        self.passwords = passwords
        self.prompt_pattern = prompt_pattern
        self.pending = ''
        self.telnet = 'text'
        self.telnet_command = 0
        self.echo = True
        self.connection.settimeout(0.2)

    def close(self):
        self.connection.close()

    def clean(self, data):
        output = bytearray()
        for byte in data:
            if self.telnet == 'text':
                if byte == 255:
                    self.telnet = 'iac'
                else:
                    output.append(byte)
            elif self.telnet == 'iac':
                if byte == 255:
                    output.append(byte)
                    self.telnet = 'text'
                elif byte in (251, 252, 253, 254):
                    self.telnet_command = byte
                    self.telnet = 'option'
                elif byte == 250:
                    self.telnet = 'subnegotiation'
                else:
                    self.telnet = 'text'
            elif self.telnet == 'option':
                if byte == 1 and self.telnet_command in (251, 252):
                    self.echo = self.telnet_command == 252
                    reply = 254 if self.echo else 253
                    self.connection.sendall(bytes([255, reply, 1]))
                self.telnet = 'text'
            elif self.telnet == 'subnegotiation' and byte == 255:
                self.telnet = 'subnegotiation-iac'
            elif self.telnet == 'subnegotiation-iac':
                self.telnet = 'text' if byte == 240 else 'subnegotiation'
        return output.decode('latin-1').replace('\r', '')

    def read_until(self, expected, *, prompt=False, paginate=False, empty_page_eof=False,
                   label='server response', timeout=TIMEOUT):
        deadline = time.monotonic() + timeout
        pager_end, pager_advances = 0, 0
        pattern = expected if isinstance(expected, re.Pattern) else None
        if pattern is None:
            expected = (expected,) if isinstance(expected, str) else tuple(expected)
        while True:
            visible = ANSI.sub('', self.pending)
            if pattern is not None:
                response = pattern.search(visible)
                ends = [response.end()] if response is not None else []
                complete = response is not None
            else:
                ends = [visible.find(token) + len(token) for token in expected
                        if token in visible]
                complete = len(ends) == len(expected)
            if complete:
                end = max(ends, default=0)
                match = self.prompt_pattern.search(visible, end) if prompt else None
                if not prompt or match:
                    end = match.end() if match else end
                    result, self.pending = visible[:end], visible[end:]
                    return result
            if self.process.poll() is not None:
                raise SmokeFailure(f'{label}: engine exited with {self.process.returncode}')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                excerpt = visible[-700:]
                for password in self.passwords:
                    excerpt = excerpt.replace(password, '[redacted]')
                raise SmokeFailure(f'{label}: timed out waiting for {expected!r}; received {excerpt!r}')
            if paginate:
                pager = visible.find(PAGER_PROMPT, pager_end)
                if pager >= 0:
                    if pager_advances >= MAX_PAGER_ADVANCES:
                        raise SmokeFailure(f'{label}: excessive help pagination')
                    pager_end = pager + len(PAGER_PROMPT)
                    pager_advances += 1
                    self.send('')
                    if empty_page_eof and complete:
                        # view_file prints nothing when the last page ended
                        # exactly at its 21-line boundary. RETURN only changes
                        # handlers, and output_buf skips the empty buffer.
                        # After EOF, one empty command emits the real prompt.
                        self.send('')
                        empty_page_eof = False
            try:
                self.connection.settimeout(min(0.2, remaining))
                data = self.connection.recv(8192)
            except socket.timeout:
                continue
            if not data:
                raise SmokeFailure(f'{label}: connection closed unexpectedly')
            self.pending += self.clean(data)
            if len(self.pending) > 128 * 1024:
                raise SmokeFailure(f'{label}: excessive server output')

    def send(self, line):
        self.connection.sendall(line.encode('ascii') + b'\r\n')

    def command(self, line, expected, *, paginate=False, empty_page_eof=False):
        self.send(line)
        return self.read_until(expected, prompt=True, paginate=paginate,
                               empty_page_eof=empty_page_eof, label=line)

    def create(self, name, password):
        greeting = self.read_until('Please enter name: ', label='new connection')
        if 'Gates of the Realm' not in greeting or 'New here?' not in greeting:
            raise SmokeFailure('native HollowDeep welcome screen is missing')
        # Printable option IDs and TTYPE payloads must never prefix a name.
        self.connection.sendall(bytes([255, 253, 86, 255, 250, 24, 0]) +
                                b'MUDLET' + bytes([255, 240]))
        steps = [
            (name, 'Did I get that right? '),
            ('y', 'Hit return: '),
            ('', 'Male or Female: '),
            ('m', 'Choose one: '),
            ('fighter', 'Use the following format: ## ## ## ## ##\n: '),
            ('14 10 12 10 8', 'Sharp, Thrusting, Blunt, Pole, Missile.\n: '),
            ('sharp', 'Chaotic or Lawful: '),
            ('lawful', 'Choose one: '),
            ('human', 'Choose a password (up to 14 chars): '),
        ]
        for number, (line, expected) in enumerate(steps, 1):
            self.send(line)
            self.read_until(expected, label=f'create {name}, step {number}')
        if self.echo:
            raise SmokeFailure('new character password prompt did not disable client echo')
        self.send(password)
        self.read_until("Type 'welcome'", prompt=True, label=f'finish creating {name}')
        if not self.echo:
            raise SmokeFailure('client echo was not restored after character creation')

    def login(self, name, password, *, welcome='Hollowdeep: original Mordor 3.00'):
        self.read_until('Please enter name: ', label='reconnect')
        self.connection.sendall(name.encode('ascii') + b'\r')
        self.read_until('Please enter password: ', label='existing character login')
        if self.echo:
            raise SmokeFailure('existing character password prompt did not disable client echo')
        # The password prompt proves the first CR was processed by read(). The
        # following LF must be consumed, not submitted as an empty password.
        self.connection.sendall(b'\n')
        self.send(password)
        self.read_until(welcome, prompt=True,
                        label='finish existing character login')
        if not self.echo:
            raise SmokeFailure('client echo was not restored after successful login')

    def quit(self):
        # Original Mordor also applies its attack/spell cooldown on a new
        # character's first login. A refused quit must be retried explicitly;
        # waiting longer for Goodbye alone can never complete that command.
        deadline = time.monotonic() + QUIT_TIMEOUT
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SmokeFailure('save and quit: cooldown retry deadline exceeded')
            self.send('quit')
            response = self.read_until(QUIT_RESPONSE, label='save and quit',
                                       timeout=min(TIMEOUT, remaining))
            match = QUIT_RESPONSE.search(response)
            if match.group(1) is None:
                self.close()
                return
            delay = int(match.group(1)) + 0.1
            if delay >= deadline - time.monotonic():
                raise SmokeFailure('save and quit: cooldown exceeds the 45-second retry limit')
            time.sleep(delay)


def stop(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def available_port(requested):
    # Refuse an occupied explicit port before starting or connecting to anything.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(('127.0.0.1', requested or 0))
        return probe.getsockname()[1]


def connect(port, process, passwords, *, prompt_pattern=PROMPT):
    deadline = time.monotonic() + TIMEOUT
    while process.poll() is None and time.monotonic() < deadline:
        try:
            connection = socket.create_connection(('127.0.0.1', port), timeout=0.2)
            return Client(connection, process, passwords, prompt_pattern=prompt_pattern)
        except (ConnectionRefusedError, TimeoutError):
            time.sleep(0.05)
    raise SmokeFailure(f'engine did not open its localhost listener (exit={process.poll()})')


def wait_for_completed_quit(port, process, passwords):
    # disconnect() sends Goodbye and closes the socket before writing the
    # character save. Accepting a fresh connection on the same single-threaded
    # event loop proves that the previous disconnect handler has completed.
    checkpoint = connect(port, process, passwords)
    try:
        checkpoint.read_until('Please enter name: ', label='quit save completion')
    finally:
        checkpoint.close()


def run(args):
    spec = importlib.util.spec_from_file_location('hollowdeep_manage', ROOT / 'manage.py')
    manage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(manage)
    passwords = [secrets.token_hex(6), secrets.token_hex(6), secrets.token_hex(6)]
    clients, process = [], None
    with tempfile.TemporaryDirectory(prefix='hollowdeep-runtime-') as temporary:
        base = Path(temporary)
        world = manage.prepare_archive(args.archive.resolve(), base / 'world', 'Realmkeeper')
        build_command = [sys.executable, str(ROOT / 'manage.py'), 'build', '--work', str(world), '--cc', args.cc]
        if args.runner:
            build_command.extend(['--runner', args.runner])
        build = subprocess.run(
            build_command,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=240)
        if build.returncode:
            raise SmokeFailure('32-bit engine build failed:\n' + build.stdout[-8000:])
        executable = world / manage.SOURCE_DIR / 'frp.new'
        if executable.read_bytes()[:5] != b'\x7fELF\x01':
            raise SmokeFailure('engine is not a 32-bit ELF executable')
        print('PASS: prepared and linked original engine as ELF32', flush=True)
        port = available_port(args.port)
        log_path = base / 'engine.log'
        try:
            with log_path.open('ab') as log:
                def launch():
                    environment = os.environ.copy()
                    environment['HOLLOWDEEP_BIND'] = '127.0.0.1'
                    command = ([args.runner] if args.runner else []) + [str(executable), str(port), '-r']
                    return subprocess.Popen(command, cwd=world,
                                            env=environment, stdin=subprocess.DEVNULL,
                                            stdout=log, stderr=subprocess.STDOUT)

                process = launch()
                hero = connect(port, process, passwords)
                clients.append(hero)
                hero.create('Smokehero', passwords[0])
                hero.command('look', 'The Tree of Life')
                hero.command('score', ('Smokehero', '(level 1)'))
                report_line = re.compile(r'Status: \d+/\d+ HP \| \d+/\d+ MP \| AC -?\d+ \| XP to level: 512')
                hero.command('report', report_line)
                hero.command('repo', report_line)
                hero.command('help report', 'Usage: report (or repo)')
                hero.command('hcommands', 'HOLLOWDEEP COMMANDS')
                hero.command('hclass', 'Fighter:')
                hero.command('hclass mage', 'Mage:')
                hero.command('hprofile status', ('HP ', 'MP ', 'XP '))
                hero.command('hclass progress', '512')
                hero.command('hcommands mobile', 'MOBILE')
                hero.command('spells', ('YOUR KNOWN SPELLS', 'Spells known:', 'Mana:'))
                hero.command('spell', 'YOUR KNOWN SPELLS')
                hero.command('spells fireball', 'Usage: spells')
                hero.command('help spell', help_pattern('SPELLS - Your spellbook and carried scrolls',
                                                       'spells scrolls', 'saved lesson consumes exactly that one scroll.',
                                                       'invalid scrolls are preserved.',
                                                       'help spells retains the full magic catalog.'), paginate=True)
                hero.command('help study', help_pattern('STUDY / LEARN - Learn a spell from a scroll',
                                                       'consumes exactly one scroll.',
                                                       'inventory after reconnecting before retrying.',
                                                       'spellcasting requirements.'), paginate=True)
                hero.command('help train', help_pattern('TRAIN - Advance one character level',
                                                       'Your accumulated XP is retained.',
                                                       'after reconnecting before attempting another train.'),
                             paginate=True, empty_page_eof=True)
                hero.command('help hclass', help_pattern('HCLASS - Class guidance and training',
                                                        'hclass trainers', 'entry-level',
                                                        'they do not train, spend gold, or change flags.'), paginate=True)
                hero.command('hstance', 'Combat stance: balanced.')
                hero.command('hstaff whoami', 'role: player')
                hero.command('log', 'Staff permission required for game log review.')
                hero.command('id notarealitem', "You aren't carrying or wearing")
                hero.command('inv', 'You have:')
                hero.command('eq', "You aren't wearing anything.")
                hero.command('help', 'HOLLOWDEEP HELP')
                hero.command('help commands 2', 'Page 2/')
                hero.command('help search staff', 'hstaffclan')
                hero.command('help wave', 'SOCIAL')
                hero.command('skills', ('bash -', 'circle -'))
                hero.command('skills all', ('18 skills listed', 'touch [monk, level 10]'))
                hero.command('dmcommands', 'No staff or DM powers assigned')
                hero.command('staffclan', 'staff role is required')
                hero.command('*memory', 'Native caretaker/DM permission required')
                print('PASS: character creation, world loading, class and command guides', flush=True)

                friend = connect(port, process, passwords)
                clients.append(friend)
                friend.create('Smokefriend', passwords[1])
                who_view = hero.command('who', ('Smokehero', 'Smokefriend', 'Level/Remort'))
                for name in ('Smokehero', 'Smokefriend'):
                    if not re.search(re.escape(name) + r'[^\n]*Lv:1\s+R:\?', who_view):
                        raise SmokeFailure('WHO omitted level or unverified remort marker for ' + name)
                scout = connect(port, process, passwords)
                clients.append(scout)
                scout.create('Smokescout', passwords[2])
                named_report = re.compile(r'Smokehero reports: Status: \d+/\d+ HP \| \d+/\d+ MP \| AC -?\d+ \| XP to level: 512')
                hero.command('report', report_line)
                friend.read_until(named_report, prompt=True, label='same-room report delivery')
                scout.read_until(named_report, prompt=True, label='second same-room report delivery')
                hero.command('help say', 'You always see the message you sent')
                hero.command('clear echo', 'Communications echo disabled.')
                for command, message in (
                    ('say hello companion', 'hello companion'),
                    ("' ready to explore?", 'ready to explore?'),
                    ('" meet by the fountain!', 'meet by the fountain!'),
                ):
                    own = f'You say, "{message}"'
                    peer = f'Smokehero says, "{message}"'
                    if hero.command(command, own).count(own) != 1:
                        raise SmokeFailure('missing or repeated sender SAY echo')
                    for recipient in (friend, scout):
                        if recipient.read_until(peer, prompt=True, label='room SAY').count(peer) != 1:
                            raise SmokeFailure('missing or repeated same-room SAY')
                hero.command('set echo', 'Communications echo enabled.')
                own = 'You say, "echo enabled"'
                peer = 'Smokehero says, "echo enabled"'
                if hero.command('say echo enabled', own).count(own) != 1:
                    raise SmokeFailure('SAY repeats with communications echo enabled')
                for recipient in (friend, scout):
                    if recipient.read_until(peer, prompt=True, label='room SAY with echo enabled').count(peer) != 1:
                        raise SmokeFailure('SAY repeats with communications echo enabled')
                hero.command('clear echo', 'Communications echo disabled.')
                # Two separate rooms share the same title. The scout moves
                # down to room 1784; a room-name check would leak the report.
                # New characters can still be in the native movement cooldown.
                # Wait only for the server-reported cooldown, then really retry
                # the move; never treat a blocked move as room isolation proof.
                move_result = re.compile(r'The Tree of Life|Please wait ([1-9][0-9]*) more seconds?\.')
                deadline = time.monotonic() + 15
                while True:
                    moved = move_result.search(scout.command('down', move_result))
                    if moved.group(1) is None:
                        break
                    delay = int(moved.group(1)) + 0.1
                    if delay >= deadline - time.monotonic():
                        raise SmokeFailure('scout movement cooldown exceeds retry deadline')
                    time.sleep(delay)
                hero.command('repo', report_line)
                friend.read_until(named_report, prompt=True, label='report alias room delivery')
                if named_report.search(scout.command('who', ('Smokehero', 'Smokefriend', 'Smokescout'))):
                    raise SmokeFailure('report leaked to a different room')
                hero.command('say room only message', 'You say, "room only message"')
                friend.read_until('Smokehero says, "room only message"', prompt=True,
                                  label='room chat delivery')
                if 'room only message' in scout.command('who', ('Smokehero', 'Smokefriend', 'Smokescout')):
                    raise SmokeFailure('SAY leaked to a separate room with the same name')
                hero.command('say', 'Say what?')
                scout.quit()
                hero.command('tell Smokefriend private greeting', 'Message sent to Smokefriend.')
                friend.read_until('private greeting', prompt=True, label='private message delivery')
                hero.command('group', 'Party: Solo (not grouped).')
                friend.command('party', 'Party: Solo (not grouped).')
                friend.command('follow Smokehero', 'You start following Smokehero.')
                leader_view = hero.command('group', ('Party: Leader', 'PARTY LEADER: Smokehero',
                                                      'Smokehero (Leader) (You) - here', 'Smokefriend - here'))
                member_view = friend.command('party', ('Party: Member', 'PARTY LEADER: Smokehero',
                                                       'Smokehero (Leader) - here', 'Smokefriend (You) - here'))
                party_prompt = re.compile(r'\[Party\] \(-?\d+ H -?\d+ M\): $')
                if not party_prompt.search(leader_view) or not party_prompt.search(member_view):
                    raise SmokeFailure('grouped player prompt is missing the party indicator')
                hero.command('hparty', ('PARTY LEADER: Smokehero', 'Monster XP bonus'))
                friend.command('hparty', ('PARTY LEADER: Smokehero', 'Smokefriend (You)'))
                friend.command('hprofile status', 'Party: Member | Leader: Smokehero | 2 members')
                hero.command('hclan rankings', 'No clan has scored this month')
                hero.command('hclan found beacon', 'Founding requires level 5')
                hero.command('gtalk party greeting', 'party greeting')
                friend.read_until('party greeting', prompt=True, label='group message delivery')
                friend.command('follow Smokefriend', 'You stop following Smokehero.')
                for member in (hero, friend):
                    if party_prompt.search(member.command('group', 'Party: Solo (not grouped).')):
                        raise SmokeFailure('party indicator remains after leaving group')
                friend.command('save', 'Player saved.')
                hero.command('save', 'Player saved.')
                # The configured founder becomes a native DM during creation.
                # Mordor leaves its HP/MP prompt flag off for that class.
                owner = connect(port, process, passwords, prompt_pattern=PLAIN_PROMPT)
                clients.append(owner)
                owner.create('Realmkeeper', passwords[0])
                owner.command('hstaff whoami', 'role: owner')
                owner.command('hstaff grant Smokehero admin', 'now has the admin role')
                hero.command('hstaff grant Smokefriend mod', 'now has the mod role')
                hero.command('log sessions 10', 'Smokehero joined')
                friend.command('log sessions 10', 'Smokefriend joined')
                friend.command('hstaff grant Smokehero owner', 'permission required')
                hero.command('who', ('[ADMIN]', '[MOD]'))
                hero.command('dmcommands', 'x1-x20, 1-1440')
                friend.command('dmhelp', 'x1-x5, 1-60')
                owner.command('dmcommands native', 'NATIVE DM COMMANDS')
                friend.command('staffclan', ('HOLLOWDEEP STAFF CLAN', '[MOD]'))
                friend.command('staffclan say Keep the lantern burning', 'Keep the lantern burning')
                hero.read_until('[MOD] Smokefriend: Keep the lantern burning', prompt=True, label='staff clan delivery')
                owner.read_until('[MOD] Smokefriend: Keep the lantern burning', prompt=True, label='staff clan owner delivery')
                friend.command('hbuild info', 'Admin permission required')
                friend.command('hbuild name Unauthorized edit', 'Admin permission required')
                friend.command('hdm goto 8998', 'Admin permission required')
                owner.command('hbuild assign Smokehero 8950', '8950-8999 (50 rooms)')
                hero.command('hbuild mine', '8950-8999')
                owner.command('hbuild assign Smokefriend 8990', 'count 1-500')
                owner.command('hbuild assign Smokefriend 8975 20', 'overlaps Smokehero')
                owner.command('hbuild assign Smokefriend 8900', '8900-8949 (50 rooms)')
                friend.command('hbuild mine', 'Admin permission required')
                friend.command('hbuild create 8901', 'Admin permission required')
                friend.command('hdm goto 8901', 'Admin permission required')
                friend.command('help hbuild', 'No matching command or spell')
                home_room = int(re.search(r'Room (\d+):', hero.command('hbuild info', 'Room ')).group(1))
                # Verify the public academy from the original fountain.
                hero.command('hdm goto 1000', 'Teleported Smokehero to room 1000')
                hero.command('go academy', 'Oceancrest Training Academy')
                for core_class in ('assassin','barbarian','cleric','fighter','mage','paladin','ranger','thief','bard','monk'):
                    hero.command('go '+core_class, 'Oceancrest '+core_class.title()+' Training Hall')
                    hero.command('hclass progress', 'matches your class' if core_class=='fighter' else 'find your class')
                    hero.command('go out', 'Oceancrest Training Academy')
                hero.command('go fighter', 'Oceancrest Fighter Training Hall')
                hero.command('hclass trainer', 'Oceancrest Fighter Training Hall - you are here')
                hero.command('go out', 'Oceancrest Training Academy')
                hero.command('go out', 'Oceancrest Memorial Fountain')
                hero.command(f'hdm goto {home_room}', f'Teleported Smokehero to room {home_room}')
                print('PASS: public academy routes and native class matching', flush=True)
                hero.command('hbuild create 8998', 'Created room 8998')
                hero.command('hbuild create 8998', 'already exists')
                hero.command('hdm goto 8998', 'Teleported Smokehero to room 8998')
                hero.command('hbuild name Hall of the Seven Lanterns', 'name saved')
                hero.command('hbuild describe Seven lanterns light the quiet hall of the builders.', 'describe saved')
                hero.command(f'hbuild link down {home_room}', 'one-way')
                owner.command('hdm goto 8998', 'Teleported Realmkeeper to room 8998')
                owner.command(f'hbuild link down {home_room}', 'already exists')
                owner.command(f'hdm goto {home_room}', f'to room {home_room}')
                hero.command('hbuild info', ('Hall of the Seven Lanterns', f'down -> {home_room}'))
                hero.command('hdm restore', 'Restored Smokehero')
                hero.command('hdm restore Smokefriend', 'Restored Smokefriend')
                hero.command('hclass', 'Fighter:')
                owner.command('hdm bring Smokehero', f'Teleported Smokehero to room {home_room}')
                owner.command('hdm restore Smokehero', 'Restored Smokehero')
                friend.command('hbonus start both 5 60', 'Bonus event started')
                owner.command('hbonus stop', 'Bonus event stopped')
                hero.command('hstaff grant Smokefriend implementor', 'now has the implementor role')
                friend.command('hstaff whoami', 'role: implementor')
                hero.command('who', '[IMPLEMENTOR]')
                friend.command('staffclan who', '[IMPLEMENTOR] Smokefriend')
                friend.command('hstaff audit', 'RECENT STAFF ACTIONS')
                friend.command('log sessions 10', 'Smokefriend joined')
                friend.command('hbuild ranges', 'Smokehero: 8950-8999')
                friend.command('hbonus start both 6 60', 'Moderators/Implementors: x1-x5')
                friend.command('hbonus start both 5 61', 'Moderators/Implementors: x1-x5')
                friend.command('hbonus start both 5 60', 'Bonus event started')
                hero.command('hbonus stop', 'Bonus event stopped')
                hero.command('hbonus start both 10 1440', 'Bonus event started')
                friend.command('hbonus', ('monster XP x10', 'monster gold x10'))
                owner.command('hbonus stop', 'Bonus event stopped')
                owner.command('hbonus start gold 20 1440', 'Bonus event started')
                friend.command('hbonus stop', "creator's rank or higher")
                hero.command('hbonus stop', 'Bonus event stopped')
                owner.command('hbonus start gold 20 1440', 'Bonus event started')
                hero.command('hmoderate mute Smokefriend 1', 'muted for 1')
                friend.command('say muted test', 'You are muted')
                friend.command('staffclan say muted clan test', 'You are muted')
                hero.command('hmoderate unmute Smokefriend', 'may chat again')
                friend.command('say speaking again', 'You say, "speaking again"')
                owner.command('hstaff revoke Smokehero', 'now has the player role')
                owner.command('hbuild unassign Smokehero', 'revoked immediately')
                hero.command('staffclan', 'staff role is required')
                hero.command('hbuild name Revoked edit', 'Admin permission required')
                hero.command('hdm restore', 'Admin permission required')
                owner.command('hstaff revoke Smokefriend', 'now has the player role')
                friend.command('hbonus stop', 'permission required')
                owner.command('hstaff grant Smokefriend implementor', 'now has the implementor role')
                owner.quit()
                friend.quit()
                hero.command('hstance aggressive', 'Combat stance: aggressive.')
                print('PASS: two simultaneous players, who, say, tell, follow, group and gtalk', flush=True)

                hero.command('hquest', 'THE HOLLOWDEEP CHRONICLES')
                hero.command('hquest next', 'first-steps')
                hero.command('hquest accept first-steps', 'Accepted: Beyond the threshold.')
                hero.command('hquest survey', 'Unique places: 1.')
                hero.command('hquest survey', 'This place is already in your chronicle.')
                hero.command('hquest claim first-steps', 'Not complete: 1/3 places; level 1/1.')
                map_origin = hero.command('look', 'Obvious exits:')
                map_down = hero.command('down', 'The Tree of Life')
                hero.command('hquest survey', 'Unique places: 2.')
                # Room 1784 has an unrestricted north exit to room 1724.
                hero.send('north')
                map_north = hero.read_until((), prompt=True, label='move north')
                subprocess.run(
                    ['node', str(ROOT.parent / 'tests' / 'native-exploration-replay.mjs')],
                    input=json.dumps([map_origin, map_down, map_north]),
                    text=True, check=True, timeout=10,
                )
                hero.command('hquest survey', 'Unique places: 3.')
                hero.command('hquest claim first-steps', 'You earned the Wayfarer badge!')
                hero.command('hquest claim first-steps', 'You already earned that badge.')
                hero.command('hprofile', ('Recorded places: 3.', 'Badge: Wayfarer'))
                hero.command('save', 'Player saved.')
                hero.quit()
                print('PASS: movement, unique surveys, early/repeated claim guards and earned badge', flush=True)

                # A process restart ensures persistence is not just in-memory state.
                wait_for_completed_quit(port, process, passwords)
                stop(process)
                process = launch()
                hero = connect(port, process, passwords)
                clients.append(hero)
                hero.login('Smokehero', passwords[0])
                hero.command('score', ('Smokehero', '(level 1)'))
                hero.command('hclass', 'Fighter:')
                hero.command('hstance', 'Combat stance: aggressive.')
                hero.command('hprofile', ('Recorded places: 3.', 'Badge: Wayfarer'))
                hero.command('hquest', 'first-steps')
                hero.command('hquest claim first-steps', 'You already earned that badge.')
                hero.quit()
                print('PASS: saved character and chronicle survive engine restart and login', flush=True)
                owner = connect(port, process, passwords, prompt_pattern=PLAIN_PROMPT)
                clients.append(owner)
                owner.login('Realmkeeper', passwords[0], welcome='Realmkeeper the ')
                owner.command('hbuild ranges', 'Smokefriend: 8900-8949')
                owner.command('hstaff list', 'Smokefriend: implementor')
                owner.command('staffclan who', '[IMPLEMENTOR] Smokefriend')
                owner.command('hbonus', ('monster XP x1', 'monster gold x20'))
                owner.command('hbonus stop', 'Bonus event stopped')
                owner.command('hdm goto 8998', 'Teleported Realmkeeper to room 8998')
                owner.command('look', ('Hall of the Seven Lanterns', 'Seven lanterns light'))
                owner.command('hbuild info', f'down -> {home_room}')
                owner.command('hbuild unlink down', 'removed and saved')
                owner.command(f'hbuild link down {home_room}', 'one-way')
                owner.command(f'hdm goto {home_room}', f'to room {home_room}')
                owner.command('hbuild create 8946', 'Created room 8946')
                owner.command('hdm goto 2002', 'Teleported Realmkeeper to room 2002')
                hero = connect(port, process, passwords)
                clients.append(hero)
                hero.login('Smokehero', passwords[0])
                owner.command('hdm bring Smokehero', 'Teleported Smokehero to room 2002')
                hero.command('hquest accept kista-pennant', 'Accepted: Kista Expedition')
                hero.command('hquest claim kista-pennant', 'Take the ridge or stream route')
                owner.command('hdm goto 8946', 'Teleported Realmkeeper to room 8946')
                owner.command('hdm bring Smokehero', 'Teleported Smokehero to room 8946')
                hero.command('hquest recover kista-pennant', 'You free your survey pennant')
                hero.quit()
                wait_for_completed_quit(port, process, passwords)
                hero = connect(port, process, passwords)
                clients.append(hero)
                hero.login('Smokehero', passwords[0])
                hero.command('hquest next', 'Pennant recovered')
                owner.command('hdm goto 2002', 'Teleported Realmkeeper to room 2002')
                owner.command('hdm bring Smokehero', 'Teleported Smokehero to room 2002')
                hero.command('hquest claim kista-pennant', 'You return the pennant and earn')
                result = hero.command('hquest claim kista-pennant', 'Kista Expedition complete')
                if 'You return the pennant' in result:
                    raise SmokeFailure('The expedition reward was granted again')
                hero.command('hprofile', ('Badge: Wayfarer', 'Badge: Kista Trailfinder'))
                hero.quit()
                owner.quit()
                print('PASS: Kista quest locations, reconnect, and single reward', flush=True)
                print('PASS: role-scoped building, DM powers, immediate revocation and room persistence', flush=True)
        except (SmokeFailure, OSError) as error:
            log_tail = log_path.read_text(errors='replace')[-4000:] if log_path.exists() else ''
            detail = str(error) + ('\nEngine log:\n' + log_tail if log_tail else '')
            for password in passwords:
                detail = detail.replace(password, '[redacted]')
            raise SmokeFailure(detail) from None
        finally:
            for client in clients:
                client.close()
            stop(process)
    print('Native runtime smoke test passed; disposable world removed.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True,
                        help='Unmodified checksum-pinned Mordor_3.00.tar.gz')
    parser.add_argument('--cc', default=os.environ.get('CC', 'cc'),
                        help='Compiler executable or wrapper path (default: CC or cc)')
    parser.add_argument('--runner', help='Single executable such as qemu-i386 for running ELF32')
    parser.add_argument('--port', type=int, help='Unused localhost TCP port; default: select one')
    args = parser.parse_args()
    if args.port is not None and not 1024 <= args.port <= 65535:
        parser.error('--port must be between 1024 and 65535')
    try:
        run(args)
    except (SmokeFailure, ValueError, OSError, subprocess.SubprocessError) as error:
        print(f'FAIL: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())

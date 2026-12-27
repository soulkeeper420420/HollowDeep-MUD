#!/usr/bin/env python3
"""Read-only observations for a future restricted native lifecycle adapter.

Pin the real native and browser service processes (including Linux process
birth time) and check the stopped native unit, empty native cgroup and drained
port. No stop/start, firewall change, credential, permit, writer proof or
public API. An independently commissioned controller must bind these checks to
the protected transaction and repeat them under its verified ingress fence.
"""
from dataclasses import dataclass
from pathlib import Path
import os
import re
import stat

import native_catalog as nc
import world_publish_host_readiness as h

CGROUP_ROOT = Path('/sys/fs/cgroup')
PORT = 4040
UNIT_FIELDS = h.FIELDS
TERMINAL_STATES = {'TIME-WAIT', 'CLOSE'}


@dataclass(frozen=True)
class UnitPin:
    name: str
    process: h.Process
    birth: int
    user: str
    group: str


def process_birth(pid):
    """Read only the kernel's stat start-time (clock ticks), not args or env."""
    h.require(type(pid) is int and pid > 1, 'Invalid process identity')
    data = (Path('/proc') / str(pid) / 'stat').read_text()
    return parse_birth(data, pid)


def parse_birth(data, pid):
    prefix, sep, suffix = data.rpartition(')')
    fields = suffix.split()
    h.require(bool(sep) and prefix.startswith(str(pid) + ' (') and len(fields) > 19
              and re.fullmatch(r'[1-9][0-9]*', fields[19]),
              'Unrecognized process start time')
    return int(fields[19])


def _show(name, runner):
    h.require(name in (h.NATIVE, h.BRIDGE), 'Unexpected unit')
    return runner('systemctl', 'show', name, '--property=' + ','.join(UNIT_FIELDS))


def pin_running(name, *, runner=h.command, proc=h.process_identity, birth=process_birth):
    text = _show(name, runner)
    unit = h.parse_unit(text, name)
    pid = int(unit['MainPID'])
    first_birth = birth(pid)
    p = proc(pid)
    h.require(type(first_birth) is int and first_birth > 0 and p.pid == pid
              and p.uid > 0 and p.gid >= 0 and p.cgroup == unit['ControlGroup'],
              'Unverified service process identity')
    h.require(bool(unit['User']) and bool(unit['Group']), 'Service account not explicitly set')
    h.require(_show(name, runner) == text and proc(pid) == p and birth(pid) == first_birth,
              'Service process changed during pinning')
    return UnitPin(name, p, first_birth, unit['User'], unit['Group'])


def _drained_socket_rows(text):
    rows = [line.split() for line in text.splitlines()]
    h.require(len(rows) <= 10000
              and all(len(row) >= 5 and row[0] in h.STATES for row in rows),
              'Unexpected native socket state')
    return all(row[0] in TERMINAL_STATES for row in rows)


def _inactive(text, native_pin):
    rows = {}
    for line in text.splitlines():
        name, sep, value = line.partition('=')
        h.require(bool(sep) and name in UNIT_FIELDS and name not in rows,
                  'Invalid inactive service metadata')
        rows[name] = value
    h.require(set(rows) == set(UNIT_FIELDS) and rows['Id'] == h.NATIVE
              and rows['LoadState'] == 'loaded' and rows['ActiveState'] == 'inactive'
              and rows['SubState'] == 'dead' and rows['MainPID'] == '0'
              and rows['ControlGroup'] in ('', native_pin.process.cgroup)
              and rows['User'] == native_pin.user and rows['Group'] == native_pin.group,
              'Native unit is not verified inactive and dead')


def cgroup_unpopulated(cgroup, root=CGROUP_ROOT):
    """A missing unit cgroup or populated=0 means no tasks in its descendants.

    A missing file inside an existing cgroup, unknown format, or linked path
    is not evidence of an empty cgroup. Only the pinned unit leaf is accepted.
    """
    h.require(isinstance(cgroup, str) and cgroup.startswith('/')
              and cgroup.endswith('/' + h.NATIVE)
              and all(part not in ('', '.', '..') for part in cgroup[1:].split('/')),
              'Unexpected native cgroup path')
    path = Path(root).joinpath(*cgroup[1:].split('/'))
    parent = nc.open_dir(path.parent)
    fd = None
    try:
        try:
            fd = os.open(path.name, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW |
                         os.O_CLOEXEC, dir_fd=parent)
        except FileNotFoundError:
            return True
        original = os.fstat(fd)
        e = os.open('cgroup.events', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK |
                    os.O_CLOEXEC, dir_fd=fd)
        try:
            meta = os.fstat(e)
            # cgroupfs pseudo-file size is not its content size.
            h.require(stat.S_ISREG(meta.st_mode), 'Unexpected cgroup events')
            raw = os.read(e, 4097)
            h.require(0 < len(raw) <= 4096, 'Invalid cgroup event size')
        finally:
            os.close(e)
        by_name = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        h.require((original.st_dev, original.st_ino) == (by_name.st_dev, by_name.st_ino),
                  'Native cgroup changed during observation')
        rows = {}
        for line in raw.decode('ascii').splitlines():
            m = re.fullmatch(r'([a-z_]+) ([01])', line)
            h.require(m is not None and m[1] not in rows, 'Unexpected cgroup event format')
            rows[m[1]] = int(m[2])
        h.require('populated' in rows, 'Missing cgroup population evidence')
        return rows['populated'] == 0
    finally:
        if fd is not None:
            os.close(fd)
        os.close(parent)


class LifecycleObserver:
    """Read-only process continuity checks; not a commissioned gate."""
    def __init__(self, *, expected_sha, runner=h.command, proc=h.process_identity,
                 birth=process_birth, hasher=h.exe_sha, running_hasher=h.running_image_sha,
                 cgroup_check=cgroup_unpopulated):
        h.require(re.fullmatch(r'[a-f0-9]{64}', expected_sha or ''), 'Reviewed hash required')
        self.expected_sha = expected_sha
        self.runner, self.proc, self.birth = runner, proc, birth
        self.hasher, self.running_hasher, self.cgroup_check = hasher, running_hasher, cgroup_check
        self.initial = None
        self.current_native = None
        self.bridge = None
        self.initial_listeners = None
        self.stopped_observed = False

    def _pin(self, name):
        return pin_running(name, runner=self.runner, proc=self.proc, birth=self.birth)

    def _native(self):
        p = self._pin(h.NATIVE)
        h.require(p.process.executable == h.BINARY and self.hasher(h.BINARY) == self.expected_sha
                  and self.running_hasher(p.process.pid) == self.expected_sha
                  and self._pin(h.NATIVE) == p, 'Reviewed native process differs')
        return p

    def _rows(self, processes):
        return self.runner('ss', '-Htanp' if processes else '-Htan', 'sport = :4040')

    @staticmethod
    def _listener_bindings(text):
        return tuple(sorted(line.split()[3] for line in text.splitlines()
                            if line.split()[0] == 'LISTEN'))

    def capture(self):
        """Pin both running services and listener identity before maintenance."""
        h.require(self.initial is None and self.bridge is None, 'Lifecycle already pinned')
        native, bridge = self._native(), self._pin(h.BRIDGE)
        h.require(native.process.uid != bridge.process.uid, 'Native and bridge accounts must differ')
        sockets = self._rows(True)
        count = h.socket_inventory(sockets, native.process.pid)
        h.require(self._native() == native and self._pin(h.BRIDGE) == bridge,
                  'Service changed while checking listeners')
        self.initial, self.bridge = native, bridge
        self.current_native = native
        self.initial_listeners = self._listener_bindings(sockets)
        return count

    def observe_current(self):
        """Recheck the current pinned running service and unchanged bridge."""
        h.require(self.current_native is not None and self.bridge is not None,
                  'Lifecycle not pinned')
        native = self._native()
        h.require(native == self.current_native and self._pin(h.BRIDGE) == self.bridge,
                  'Pinned native or browser service changed')
        sockets = self._rows(True)
        count = h.socket_inventory(sockets, native.process.pid)
        h.require(self._listener_bindings(sockets) == self.initial_listeners,
                  'Native listener bindings changed')
        h.require(self._native() == native and self._pin(h.BRIDGE) == self.bridge,
                  'Service changed during running observation')
        return count

    def observe_stopped(self):
        """Require native unit dead, empty cgroup and drained port; bridge unchanged."""
        h.require(self.initial is not None and self.bridge is not None, 'Lifecycle not pinned')
        self.stopped_observed = False
        first = _show(h.NATIVE, self.runner)
        _inactive(first, self.current_native)
        h.require(self._pin(h.BRIDGE) == self.bridge, 'Browser bridge identity changed')
        h.require(self.cgroup_check(self.current_native.process.cgroup) is True,
                  'Native cgroup is still populated')
        h.require(_drained_socket_rows(self._rows(False)), 'Native port is not drained')
        h.require(_show(h.NATIVE, self.runner) == first
                  and self._pin(h.BRIDGE) == self.bridge
                  and self.cgroup_check(self.current_native.process.cgroup) is True
                  and _drained_socket_rows(self._rows(False)),
                  'Stopped service state changed during observation')
        self.stopped_observed = True
        # Unit quiescence is not proof that no other process can write world data.
        return {'native_unit_stopped': True, 'native_cgroup_empty': True,
                'native_port_drained': True, 'bridge_unchanged': True,
                'writer_quiescence_verified': False, 'publication_authorized': False}

    def observe_restarted(self):
        """Require a newly born verified native process and original bridge."""
        h.require(self.initial is not None and self.bridge is not None, 'Lifecycle not pinned')
        h.require(self.stopped_observed, 'Native stop has not been observed')
        native = self._native()
        old = self.current_native
        h.require((native.process.pid, native.birth) != (old.process.pid, old.birth)
                  and (native.process.uid, native.process.gid, native.process.cgroup,
                       native.user, native.group) ==
                      (old.process.uid, old.process.gid, old.process.cgroup, old.user, old.group),
                  'Native restart identity differs or old process persists')
        h.require(self._pin(h.BRIDGE) == self.bridge, 'Browser bridge identity changed')
        sockets = self._rows(True)
        count = h.socket_inventory(sockets, native.process.pid)
        h.require(self._listener_bindings(sockets) == self.initial_listeners,
                  'Native listener bindings changed after restart')
        h.require(self._native() == native and self._pin(h.BRIDGE) == self.bridge,
                  'Service identity changed after restart')
        self.current_native = native
        self.stopped_observed = False
        return {'native_restarted': True, 'bridge_unchanged': True,
                'native_nonterminal': count['nonterminal'],
                'native_established': count['established'],
                'runtime_content_verified': False, 'publication_authorized': False}

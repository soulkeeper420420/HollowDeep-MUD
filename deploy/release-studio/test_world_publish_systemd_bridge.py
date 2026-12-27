#!/usr/bin/env python3
"""CI-only actual systemd + browser bridge transaction proof.

Runs exclusively on a disposable GitHub-hosted Linux runner. It creates
uniquely named transient units in one fresh loopback-only network namespace.
No production paths, credentials, service names, world bytes, or ports in
the host network are used. The native service is a synthetic record loader;
the WebSocket bridge is the pinned repository's actual server/index.mjs.
This is not a production publisher or installer.
"""
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shutil
import socket
import stat
import subprocess as sp
import sys
import tempfile
import time

import test_native_validator as fixtures
import test_world_publish_linux as linux
import world_publish_operator as op
import world_publish_transaction as tx
import world_recovery as recovery

PORT = 4040
BRIDGE_PORT = 8788
ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LANG': 'C'}
TARGET = 'rooms/r00002'
PRODUCTION = (Path('/srv/hollowdeep'), Path('/var/www/hollowdeep'), Path('/etc/hollowdeep'))
NATIVE_PROBE = r'''
import socket,sys
with socket.create_connection((sys.argv[1],4040),timeout=3) as s:
    with s.makefile('rb') as f:
        assert f.readline().strip()==sys.argv[2].encode()
'''
BRIDGE_PROBE = r'''
import WebSocket from 'ws';
import readline from 'node:readline';
const [mode, expected] = process.argv.slice(2);
const ws = new WebSocket('ws://127.0.0.1:8788/socket');
let connected = false, received = '', sent = false, ready = false, blocked = false, done = false;
const timeout = setTimeout(() => fail('WebSocket proof timed out'), 6000);
const close = () => { clearTimeout(timeout); ws.terminate(); };
function fail(msg) { if (done) return; done = true; console.error(msg); close(); process.exit(1); }
function pass(msg) { if (done) return; done = true; console.log(msg); close(); process.exit(0); }
function ping() { if (sent) return; sent = true; received = ''; ws.send(JSON.stringify({type:'input',data:'ping'})); }
ws.on('message', raw => {
  let m; try { m = JSON.parse(raw); } catch { return fail('Invalid bridge frame'); }
  if (m.type === 'status' && m.state === 'connected') {
    connected = true;
    if (mode === 'blocked') return fail('Fenced bridge connected to native service');
  }
  if (mode === 'blocked') {
    if (m.type === 'error' || (m.type === 'status' && m.state === 'disconnected')) blocked = true;
    return;
  }
  if (m.type === 'error') return fail('Unexpected bridge error');
  if (m.type === 'output') received += m.data;
  if (!ready && connected && received.includes(expected)) {
    ready = true;
    if (mode === 'hold') {
      clearTimeout(timeout);
      console.log('READY');
      const input = readline.createInterface({input:process.stdin,terminal:false});
      input.once('line', line => { input.close(); if (line !== 'ping') return fail('Bad test input'); ping(); });
      setTimeout(() => fail('Held bridge proof timed out'), 60000).unref();
    } else ping();
  }
  if (sent && received.includes('ping')) pass(mode === 'hold' ? 'STILL_CONNECTED' : 'BRIDGE_OK');
});
ws.on('error', () => fail('Bridge socket itself unavailable'));
ws.on('close', () => {
  if (mode === 'blocked' && !connected && blocked) pass('BLOCKED');
  else if (!done) fail('Unexpected WebSocket close');
});
'''

def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def run(*args, input=None, timeout=20):
    result=sp.run(args, input=input, text=True, stdout=sp.PIPE, stderr=sp.PIPE,
                  env=ENV, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'Disposable command failed ({args[0]}): {result.stderr.strip()[:1000]}')
    return result.stdout

def wait_for(fn, message, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if fn():
            return
        time.sleep(.1)
    raise RuntimeError(message)

def require_disposable_runner():
    need(os.geteuid() == 0, 'Root required only on disposable CI runner')
    need(os.environ.get('GITHUB_ACTIONS') == 'true' and
         os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted',
         'Refusing non-GitHub-hosted environment')
    need(Path('/run/systemd/system').is_dir(), 'Real systemd manager unavailable')
    need(all(not os.path.lexists(p) for p in PRODUCTION),
         'Refusing a host with HollowDeep production trees')

class Namespace:
    def __init__(self, tag):
        self.name = 'hd-world-proof-' + tag
        self.path = Path('/run/netns') / self.name
        self.created = False
        self.identity = None
    def create(self):
        need(not os.path.lexists(self.path), 'Namespace already exists')
        run('ip', 'netns', 'add', self.name)
        self.created = True
        s = self.path.stat()
        self.identity = (s.st_dev, s.st_ino)
        h = Path('/proc/self/ns/net').stat()
        need(self.identity != (h.st_dev, h.st_ino), 'Namespace is not isolated')
        self.run('ip', 'link', 'set', 'lo', 'up')
        need([x['ifname'] for x in json.loads(self.run('ip','-j','link','show'))] == ['lo'],
             'Disposable namespace is not loopback-only')
        for args in (('ip','-j','route','show','default'), ('ip','-6','-j','route','show','default')):
            need(not json.loads(self.run(*args)), 'Unexpected external route')
        need(not any('table' in row for row in json.loads(self.run('nft','-j','list','tables'))['nftables']),
             'Unexpected existing firewall table')
    def check(self):
        need(self.created and not self.path.is_symlink(), 'Unowned namespace')
        s = self.path.stat()
        need((s.st_dev, s.st_ino) == self.identity, 'Namespace identity changed')
    def args(self, *args):
        self.check()
        return ('ip', 'netns', 'exec', self.name, *args)
    def run(self, *args, input=None, timeout=20):
        return run(*self.args(*args), input=input, timeout=timeout)
    def close(self):
        if self.created:
            self.check()
            run('ip','netns','delete',self.name)
            self.created = False

class TransientUnits:
    """Only two unique disposable unit names; no arbitrary unit API."""
    def __init__(self, namespace, root, node, tag):
        self.ns, self.root, self.node = namespace, root, node
        self.names = {role: f'hd-world-proof-{tag}-{role}.service' for role in ('native','bridge')}
        self.owned = set()
        self.pids = {}
        self.account = pwd.getpwnam('nobody')
    def show(self, role):
        unit = self.names[role]
        result=sp.run(['systemctl','show',unit,'--property=Id,LoadState,ActiveState,SubState,MainPID,ControlGroup'],
                      text=True,stdout=sp.PIPE,stderr=sp.PIPE,env=ENV,timeout=15)
        row=dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
        need(row.get('Id')==unit and (result.returncode==0 or row.get('LoadState')=='not-found'),
             'Unable to verify exact transient unit state')
        return row
    def pid(self, role):
        row = self.show(role)
        need(row.get('Id') == self.names[role], 'Unexpected systemd unit identity')
        if row.get('ActiveState') != 'active' or row.get('SubState') != 'running':
            return 0
        pid = int(row['MainPID'])
        need(pid > 1 and row.get('ControlGroup','').endswith('/'+self.names[role]), 'Unexpected systemd process identity')
        s = Path(f'/proc/{pid}/ns/net').stat()
        need((s.st_dev,s.st_ino) == self.ns.identity, 'Unit escaped test network namespace')
        status=Path(f'/proc/{pid}/status').read_text()
        uids=re.search(r'^Uid:\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)$',status,re.M)
        need(uids is not None and all(int(x)==self.account.pw_uid for x in uids.groups()), 'Unexpected unit user')
        return pid
    def start(self, role):
        self.ns.check()
        need(self.show(role).get('LoadState') == 'not-found', 'Transient unit already exists')
        self.owned.add(role)
        props = [
            'Type=exec', f'NetworkNamespacePath={self.ns.path}', 'User=nobody',
            f'Group={self.account.pw_gid}', 'NoNewPrivileges=yes',
            'CapabilityBoundingSet=', 'ProtectSystem=strict', 'ProtectHome=yes',
            'PrivateTmp=yes','PrivateDevices=yes',
            'RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6',
            'InaccessiblePaths=-/srv/hollowdeep -/var/www/hollowdeep -/etc/hollowdeep',
            'RuntimeMaxSec=240', 'TimeoutStopSec=5', 'KillMode=control-group',
            f'WorkingDirectory={self.root}',
        ]
        cmd = ['systemd-run', '--quiet', '--collect', '--unit='+self.names[role],
               *['--property='+p for p in props]]
        if role == 'native':
            cmd += [sys.executable, '-I', '-B', str(self.root/'native.py'), str(self.root/'world'/TARGET)]
        else:
            cmd += ['--setenv=HOST=127.0.0.1','--setenv=PORT=8788','--setenv=MORDOR_HOST=127.0.0.1',
                    '--setenv=MORDOR_PORT=4040','--setenv=MORDOR_ALLOW_LOCAL=1',
                    self.node, str(self.root/'bridge/index.mjs')]
        run(*cmd)
        wait_for(lambda: self.pid(role) > 0, 'Transient unit failed to start')
        self.pids[role] = self.pid(role)
        return self.pids[role]
    def stop(self, role):
        need(role in self.owned, 'Refusing unowned service')
        run('systemctl','stop',self.names[role])
        wait_for(lambda: self.show(role).get('LoadState') == 'not-found',
                 'Transient unit failed to unload')
        self.pids.pop(role,None)
    def cleanup(self):
        errors=[]
        for role in ('bridge','native'):
            if role in self.owned:
                try:
                    if self.show(role).get('LoadState') != 'not-found':
                        self.stop(role)
                except Exception as e: errors.append(str(e))
        need(not errors,'Disposable unit cleanup failed: '+'; '.join(errors))

class SystemdTestGate:
    """Transaction contract backed by real isolated systemd units and nftables."""
    TABLE = 'hd_world_systemd_proof'
    RULES = linux.RULES.replace(linux.TABLE, TABLE)
    def __init__(self, namespace, units, target):
        self.ns,self.units,self.target = namespace,units,target
        self.snapshot=None
        self.reject=set()
        self.transitions=[]
        self.bridge_pid=None
        self.native_pid=None
    def rows(self, port=PORT, process=False):
        options='-Htanp' if process else '-Htan'
        rows=[x.split() for x in self.ns.run('ss',options,'sport = :'+str(port)).splitlines()]
        states={'LISTEN','ESTAB','SYN-SENT','SYN-RECV','FIN-WAIT-1','FIN-WAIT-2',
            'TIME-WAIT','CLOSE','CLOSE-WAIT','LAST-ACK','CLOSING','NEW-SYN-RECV'}
        need(all(len(x)>=5 and x[0] in states for x in rows),'Unrecognized socket state')
        return rows
    def listeners(self, port,pid,count):
        rows=[x for x in self.rows(port,True) if x[0]=='LISTEN']
        return len(rows)==count and all(f'pid={pid},' in ' '.join(x[5:]) for x in rows)
    def bridge_alive(self):
        return self.bridge_pid is not None and self.units.pid('bridge')==self.bridge_pid and self.listeners(BRIDGE_PORT,self.bridge_pid,1)
    def start_initial(self):
        self.native_pid=self.units.start('native')
        wait_for(lambda:self.listeners(PORT,self.native_pid,2),'Native fixture failed to bind')
        self.bridge_pid=self.units.start('bridge')
        wait_for(self.bridge_alive,'Actual WebSocket bridge failed to bind')
    def table_exists(self):
        return any(x.get('table',{}).get('name')==self.TABLE and x['table']['family']=='inet'
                   for x in json.loads(self.ns.run('nft','-j','list','tables'))['nftables'])
    def table(self):
        return json.loads(self.ns.run('nft','-j','list','table','inet',self.TABLE))
    def fenced(self):
        if not self.table_exists(): return False
        need(self.snapshot is not None and self.table()==self.snapshot,'Unexpected or changed fence')
        return True
    def fence(self):
        if self.fenced():return
        self.ns.run('nft','-c','-f','-',input=self.RULES)
        self.ns.run('nft','-f','-',input=self.RULES)
        self.snapshot=self.table()
        need(len([x for x in self.snapshot['nftables'] if 'rule' in x])==3 and self.fenced(),'Fence readback differs')
        self.transitions.append('fence')
    def connections(self):
        return sum(x[0] not in ('LISTEN','TIME-WAIT','CLOSE') for x in self.rows())
    def is_serving(self):
        return self.native_pid is not None and self.units.pid('native')==self.native_pid and self.listeners(PORT,self.native_pid,2) and self.bridge_alive()
    def stopped(self):
        return self.units.show('native').get('LoadState')=='not-found' and not any(x[0]=='LISTEN' for x in self.rows())
    def no_other_writers(self):
        return self.stopped() and self.target.stat().st_uid==0 and not self.target.stat().st_mode&0o022 and not self.target.parent.stat().st_mode&0o022
    def stop(self):
        need(self.fenced() and self.connections()==0 and self.is_serving(),'Refusing occupied or uncertain service stop')
        self.transitions.append('stop')
        self.units.stop('native')
        need(self.stopped() and self.bridge_alive(),'Native stop or bridge continuity failed')
    def start_private(self):
        need(self.fenced() and self.stopped() and self.connections()==0 and self.bridge_alive(),'Private restart gate missing')
        self.transitions.append('start')
        self.native_pid=self.units.start('native')
        wait_for(self.is_serving,'Private systemd restart failed')
    def verify_runtime(self,target,sha):
        need(self.fenced() and self.is_serving() and target==TARGET,'Unexpected proof target or lifecycle')
        for host in ('127.0.0.1','::1'):
            self.ns.run(sys.executable,'-I','-B','-c',NATIVE_PROBE,host,sha)
        wait_for(lambda:self.connections()==0,'Private native probes did not drain')
        return sha not in self.reject
    def reopen(self):
        need(self.fenced() and self.is_serving(),'Unexpected reopen state')
        self.ns.run('nft','delete','table','inet',self.TABLE)
        need(not self.table_exists(),'Fence removal not confirmed')
        self.snapshot=None
        self.transitions.append('reopen')
    def cleanup(self):
        if self.snapshot is not None and self.fenced():
            self.ns.run('nft','delete','table','inet',self.TABLE)

def fixture_tree(root, node):
    repository=Path(__file__).resolve().parents[2]
    source=repository/'server'
    # Explicit public bridge files plus the pinned installed ws dependency only.
    bridge=root/'bridge'
    bridge.mkdir(mode=0o755)
    for name in ('index.mjs','protocol.mjs'):
        shutil.copyfile(source/name,bridge/name)
    (bridge/'node_modules').mkdir(mode=0o755)
    shutil.copytree(source/'node_modules/ws',bridge/'node_modules/ws',symlinks=False)
    (bridge/'proof.mjs').write_text(BRIDGE_PROBE)
    (root/'native.py').write_text(linux.SERVICE)
    for p in bridge.rglob('*'):
        need(not p.is_symlink(),'Unexpected bridge dependency link')
        p.chmod(0o755 if p.is_dir() else 0o644)
    bridge.chmod(0o755);(root/'native.py').chmod(0o644)
    for d in (root/'world',root/'world/rooms',root/'world/objmon'):
        d.mkdir(mode=0o755);d.chmod(0o755)
    old,new=fixtures.room(2),fixtures.room(2,destination=4)
    target=root/'world'/TARGET
    target.write_bytes(old);target.chmod(0o644)
    sentinel=root/'world/rooms/r00004'
    sentinel.write_bytes(fixtures.room(4));sentinel.chmod(0o644)
    for name in ('permits','state','shared','status'):
        mode=0o750 if name=='status' else 0o700
        (root/name).mkdir(mode=mode);(root/name).chmod(mode)
    return target,sentinel,old,new

def main():
    require_disposable_runner()
    tag=secrets.token_hex(6)
    node=shutil.which('node')
    # sudo's secure_path may exclude setup-node; CI passes the exact runner's node directory via PATH.
    need(node is not None and Path(node).is_file(),'Node 22 must be available')
    ns=Namespace(tag)
    with tempfile.TemporaryDirectory(prefix='hd-world-systemd-proof-',dir='/run') as temp:
        root=Path(temp);root.chmod(0o755)
        target,sentinel,old,new=fixture_tree(root,node)
        units=TransientUnits(ns,root,node,tag)
        gate=SystemdTestGate(ns,units,target)
        held=None
        try:
            ns.create()
            gate.start_initial()
            def bridge(mode,expected):
                args=ns.args('runuser','-u','nobody','--',node,str(root/'bridge/proof.mjs'),mode,expected)
                if mode=='hold':
                    p=sp.Popen(args,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,env=ENV,text=True)
                    linux.ready(p,'READY');return p
                result=run(*args,timeout=12).strip()
                need(result==('BLOCKED' if mode=='blocked' else 'BRIDGE_OK'),'Unexpected bridge proof result')
            now=int(time.time())
            binding={'review_sha256':'1'*64,'backup_id':'2'*32,'plan_sha256':'3'*64,'artifact_sha256':'4'*64,
                'target':TARGET,'record_id':2,'live_sha256':recovery.digest(old),'candidate_sha256':recovery.digest(new),'expires_at':now+220}
            def transaction(job,action='publish',original=None):
                before,after=binding['live_sha256'],binding['candidate_sha256']
                if action=='rollback':before,after=after,before
                op.issue_permit(operator_dir=root/'permits',operator_uid=0,job=job,action=action,
                    expected_binding=binding,original_job=original,confirmation=f'{action.upper()} {TARGET} {before} {after}',
                    allowlist={TARGET},clock=lambda:int(time.time()),recollect=lambda:(binding,old,new))
                result=tx.execute(job=job,action=action,evidence=(binding,old,new),original_job=original,
                    operator_dir=root/'permits',state_dir=root/'state',native_lock_path=root/'shared/native-update.lock',
                    world=root/'world',operator_uid=0,target_uid=0,target_gid=os.getegid(),target_mode=0o644,
                    allowlist={TARGET},gate=gate,clock=lambda:int(time.time()),revalidate=lambda:binding)
                need(op.project_status(state_dir=root/'state',status_dir=root/'status',job=job,
                    operator_uid=0,reader_gid=os.getegid())==tx.maintenance_projection(result),'Protected status differs')
                return result['status']
            bridge('probe',binding['live_sha256'])
            wait_for(lambda:gate.connections()==0,'Initial bridge connection did not drain')
            held=bridge('hold',binding['live_sha256'])
            original_pid=gate.native_pid
            # Existing real WebSocket remains connected; new non-root bridge connection is denied.
            gate.fence()
            bridge('blocked',binding['live_sha256'])
            need(gate.connections()>=1,'Existing bridge/native session lost')
            gate.reopen()
            need(transaction('a'*32)=='deferred-active','Occupied transaction was not deferred')
            need(gate.native_pid==original_pid and gate.bridge_alive() and 'stop' not in gate.transitions and target.read_bytes()==old,'Occupied service or bytes changed')
            held.stdin.write('ping\n');held.stdin.flush()
            linux.ready(held,'STILL_CONNECTED');need(held.wait(timeout=5)==0,'Held bridge disconnected')
            wait_for(lambda:gate.connections()==0,'Bridge socket did not drain')
            gate.reject.add(binding['candidate_sha256'])
            need(transaction('b'*32)=='compensated' and target.read_bytes()==old and not gate.fenced() and gate.bridge_alive(),'Systemd compensation failed')
            bridge('probe',binding['live_sha256'])
            wait_for(lambda:gate.connections()==0,'Compensation probe did not drain')
            gate.reject.clear()
            need(transaction('c'*32)=='complete' and target.read_bytes()==new and gate.bridge_alive(),'Systemd publication failed')
            bridge('probe',binding['candidate_sha256'])
            wait_for(lambda:gate.connections()==0,'Publication probe did not drain')
            need(transaction('d'*32,'rollback','c'*32)=='complete' and target.read_bytes()==old and gate.bridge_alive(),'Systemd rollback failed')
            bridge('probe',binding['live_sha256'])
            wait_for(lambda:gate.connections()==0,'Rollback probe did not drain')
            need(sentinel.read_bytes()==fixtures.room(4) and gate.is_serving() and not gate.fenced(),'Unrelated bytes or service changed')
            print('HD_WORLD_SYSTEMD_BRIDGE_OK real systemd native-shaped fixture real WebSocket bridge active-deferral fenced-bridge compensation publish rollback bridge-pid-continuity',flush=True)
        finally:
            if held:linux.terminate(held)
            try:
                if ns.created:gate.cleanup()
            finally:
                try:units.cleanup()
                finally:ns.close()
    print('HD_WORLD_SYSTEMD_BRIDGE_CLEANUP_OK transient-units-and-network-namespace-removed',flush=True)

if __name__=='__main__':main()

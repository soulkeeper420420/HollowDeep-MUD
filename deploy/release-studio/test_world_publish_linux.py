#!/usr/bin/env python3
"""Actual nftables/socket/process transaction proof, *isolated namespace only*.

Run as root only inside a fresh private mount + network namespace with the
production MUD and web trees masked by empty tmpfs mounts. It cannot operate
on the host network, start/stop system services or accept arbitrary paths.
Uses non-root synthetic fixture processes, never the live engine.
"""
import json
import os
from pathlib import Path
import pwd
import select
import socket
import subprocess as sp
import sys
import tempfile
import time

import test_native_validator as fixtures
import world_publish_operator as op
import world_publish_transaction as tx
import world_recovery as r

PORT = 4040
TABLE = 'hd_world_publish_test'
RULES = f'''table inet {TABLE} {{
 chain input {{
  type filter hook input priority -100; policy accept;
  iifname != "lo" tcp dport {PORT} tcp flags & (fin | syn | rst | ack) == syn reject with tcp reset
 }}
 chain output {{
  type filter hook output priority -100; policy accept;
  oifname "lo" tcp dport {PORT} tcp flags & (fin | syn | rst | ack) == syn meta skuid 0 return
  oifname "lo" tcp dport {PORT} tcp flags & (fin | syn | rst | ack) == syn reject with tcp reset
 }}
}}
'''
ENV = {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LANG':'C'}
SERVICE = r'''
import hashlib, socket, socketserver, threading, sys
from pathlib import Path
sha=hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest().encode()
class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.sendall(sha+b"\n")
        while True:
            b=self.request.recv(4096)
            if not b: return
            self.request.sendall(b)
class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address=True
    daemon_threads=True
class Server6(Server):
    address_family=socket.AF_INET6
    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,1)
        super().server_bind()
servers=[Server(("0.0.0.0",4040),Handler),Server6(("::",4040),Handler)]
for s in servers:threading.Thread(target=s.serve_forever,daemon=True).start()
print("READY",flush=True)
threading.Event().wait()
'''
CLIENT = r'''
import socket, sys
s=socket.create_connection((sys.argv[1],int(sys.argv[2])),timeout=2)
if sys.argv[3]=="hold":
    f=s.makefile("rb")
    assert len(f.readline().strip())==64
    print("READY",flush=True)
    assert sys.stdin.readline().strip()=="ping"
    s.sendall(b"ping");assert f.read(4)==b"ping"
    print("STILL_CONNECTED",flush=True)
s.close()
'''


def need(ok,msg):
    if not ok: raise RuntimeError(msg)


def run(*argv, input=None):
    return sp.run(argv,input=input,stdout=sp.PIPE,stderr=sp.PIPE,check=True,
                  timeout=10,env=ENV,text=True).stdout


def isolated():
    need(os.geteuid()==0, 'Root only for disposable namespace test')
    for ns in ('net','mnt'):
        need(os.readlink('/proc/self/ns/'+ns)!=os.readlink('/proc/1/ns/'+ns),
             'Refusing the host namespace')
    mountinfo=Path('/proc/self/mountinfo').read_text().splitlines()
    for path in ('/srv/hollowdeep','/var/www/hollowdeep'):
        need(any(line.split(' - ')[0].split()[4]==path and
                 line.split(' - ')[1].split()[0]=='tmpfs' for line in mountinfo)
             and not any(Path(path).iterdir()),'Required empty production mask missing')
    interfaces=json.loads(run('ip','-j','link','show'))
    need([x['ifname'] for x in interfaces]==['lo'],'Test namespace must begin with loopback only')
    need(not json.loads(run('ip','-j','route','show','default')),'Unexpected namespace route')
    need(not json.loads(run('ip','-6','-j','route','show','default')),'Unexpected IPv6 route')
    need(not json.loads(run('nft','-j','list','tables'))['nftables'][1:],
         'Test namespace must begin with no firewall tables')


def ready(proc,expected):
    need(select.select([proc.stdout],[],[],8)[0], 'Synthetic process readiness timed out')
    line=proc.stdout.readline().strip()
    if line!=expected:
        diagnostic=proc.stderr.read(4096) if proc.poll() is not None else ''
        raise RuntimeError('Synthetic process readiness failed: '+diagnostic)


def wait_for(fn, message):
    for _ in range(100):
        if fn():return
        time.sleep(.05)
    raise RuntimeError(message)


def terminate(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:proc.wait(timeout=5)
        except sp.TimeoutExpired:proc.kill();proc.wait(timeout=5)


class LinuxTestGate:
    """Uses real nftables, ss and owned subprocesses in the test namespace."""
    def __init__(self,target,uid,gid):
        self.target=target;self.uid=uid;self.gid=gid
        self.proc=None;self.snapshot=None;self.reject=set();self.transitions=[]
    def start(self):
        need(self.proc is None or self.proc.poll() is not None,'Synthetic service already running')
        self.proc=sp.Popen([sys.executable,'-I','-B','-c',SERVICE,str(self.target)],
                            stdout=sp.PIPE,stderr=sp.PIPE,text=True,env=ENV,cwd=self.target.parent,
                            user=self.uid,group=self.gid,extra_groups=[])
        ready(self.proc,'READY')
        need(self.is_serving(),'Synthetic service did not bind both address families')
    def table_exists(self):
        rows=json.loads(run('nft','-j','list','tables'))['nftables']
        return any(x.get('table',{}).get('name')==TABLE and x['table']['family']=='inet' for x in rows)
    def table(self):
        return json.loads(run('nft','-j','list','table','inet',TABLE))
    def fenced(self):
        if not self.table_exists():return False
        need(self.snapshot is not None and self.table()==self.snapshot,'Unexpected or changed fence table')
        return True
    def fence(self):
        if self.fenced():return
        run('nft','-c','-f','-',input=RULES)
        run('nft','-f','-',input=RULES)
        self.snapshot=self.table()
        rules=[x['rule'] for x in self.snapshot['nftables'] if 'rule' in x]
        chains=[x['chain'] for x in self.snapshot['nftables'] if 'chain' in x]
        need(len(rules)==3 and len(chains)==2 and self.fenced(),'Fence readback mismatch')
        self.transitions.append('fence')
    def rows(self):
        rows=[x.split() for x in run('ss','-Htan','sport = :'+str(PORT)).splitlines()]
        states={'LISTEN','ESTAB','SYN-SENT','SYN-RECV','FIN-WAIT-1','FIN-WAIT-2',
                'TIME-WAIT','CLOSE','CLOSE-WAIT','LAST-ACK','CLOSING','NEW-SYN-RECV'}
        need(all(len(x)>=5 and x[0] in states for x in rows),'Unrecognized socket state')
        return rows
    def connections(self):
        return sum(x[0] not in ('LISTEN','TIME-WAIT','CLOSE') for x in self.rows())
    def is_serving(self):
        return self.proc is not None and self.proc.poll() is None and sum(x[0]=='LISTEN' for x in self.rows())==2
    def stopped(self):
        return self.proc is not None and self.proc.poll() is not None and not any(x[0]=='LISTEN' for x in self.rows())
    def no_other_writers(self):
        # Synthetic process is non-root with read-only access to this root-owned
        # fixture; no game or builder processes exist in the synthetic tree.
        return self.stopped() and self.target.stat().st_uid==0 and not self.target.stat().st_mode&0o022
    def stop(self):
        need(self.fenced() and self.connections()==0,'Refusing to stop occupied fixture')
        self.transitions.append('stop')
        terminate(self.proc)
        need(self.stopped(),'Synthetic process stop not confirmed')
    def start_private(self):
        need(self.fenced() and self.connections()==0,'Private start gate missing')
        self.transitions.append('start')
        self.start()
    def verify_runtime(self,target,sha):
        need(self.fenced() and self.is_serving() and target=='rooms/r00002','Unexpected synthetic runtime')
        for host in ('127.0.0.1','::1'):
            with socket.create_connection((host,PORT),timeout=2) as client:
                client.settimeout(2)
                with client.makefile('rb') as f:
                    need(f.readline().strip()==sha.encode(),'Synthetic runtime did not load exact bytes')
                client.shutdown(socket.SHUT_RDWR)
        wait_for(lambda:self.connections()==0,'Private probe did not drain')
        return sha not in self.reject
    def reopen(self):
        need(self.fenced() and self.is_serving(),'Unexpected reopen state')
        run('nft','delete','table','inet',TABLE)
        need(not self.table_exists(),'Fence removal not confirmed')
        self.snapshot=None;self.transitions.append('reopen')
    def cleanup(self):
        terminate(self.proc)
        # Never delete unexpected tables; the namespace disappears automatically.
        if self.snapshot is not None and self.fenced():
            run('nft','delete','table','inet',TABLE)


def main():
    isolated()
    run('ip','link','set','lo','up')
    nobody=pwd.getpwnam('nobody')
    peer=sp.Popen(['unshare','--net','sleep','180'],env=ENV)
    held=[];gate=None;unrelated=None
    try:
        wait_for(lambda:os.readlink(f'/proc/{peer.pid}/ns/net')!=os.readlink('/proc/self/ns/net'),'Peer namespace not created')
        prefix=['nsenter','--net=/proc/%d/ns/net'%peer.pid]
        run('ip','link','add','hdt0','type','veth','peer','name','hdt1')
        run('ip','link','set','hdt1','netns',str(peer.pid))
        run('ip','addr','add','192.0.2.1/30','dev','hdt0')
        run('ip','-6','addr','add','2001:db8:4040::1/64','dev','hdt0','nodad')
        run('ip','link','set','hdt0','up')
        run(*prefix,'ip','link','set','lo','up')
        run(*prefix,'ip','addr','add','192.0.2.2/30','dev','hdt1')
        run(*prefix,'ip','-6','addr','add','2001:db8:4040::2/64','dev','hdt1','nodad')
        run(*prefix,'ip','link','set','hdt1','up')
        def client(host,port=PORT,mode='probe',external=True):
            command=([*prefix] if external else ['runuser','-u','nobody','--'])+[sys.executable,'-I','-B','-c',CLIENT,host,str(port),mode]
            if mode=='hold':
                p=sp.Popen(command,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,text=True,env=ENV)
                held.append(p);ready(p,'READY');return p
            return sp.run(command,stdout=sp.PIPE,stderr=sp.PIPE,timeout=5,env=ENV).returncode
        with tempfile.TemporaryDirectory(prefix='hd-world-gate-') as temp:
            root=Path(temp);root.chmod(0o755)
            world=root/'world'
            for d in (world,world/'rooms',world/'objmon'):
                d.mkdir(mode=0o755);d.chmod(0o755)
            target=world/'rooms/r00002';old=fixtures.room(2);new=fixtures.room(2,destination=4)
            target.write_bytes(old);target.chmod(0o644)
            sentinel=world/'rooms/r00004';sentinel.write_bytes(fixtures.room(4))
            for name in ('permits','state','shared','status'):
                mode=0o750 if name=='status' else 0o700
                (root/name).mkdir(mode=mode);(root/name).chmod(mode)
            gate=LinuxTestGate(target,nobody.pw_uid,nobody.pw_gid);gate.start()
            unrelated=socket.socket();unrelated.bind(('0.0.0.0',4041));unrelated.listen(5)
            now=int(time.time())
            binding={'review_sha256':'1'*64,'backup_id':'2'*32,'plan_sha256':'3'*64,'artifact_sha256':'4'*64,
                     'target':'rooms/r00002','record_id':2,'live_sha256':r.digest(old),
                     'candidate_sha256':r.digest(new),'expires_at':now+300}
            def transaction(job,action='publish',original=None):
                before,after=binding['live_sha256'],binding['candidate_sha256']
                if action=='rollback':before,after=after,before
                op.issue_permit(operator_dir=root/'permits',operator_uid=0,job=job,action=action,
                    expected_binding=binding,original_job=original,confirmation=f"{action.upper()} {binding['target']} {before} {after}",
                    allowlist={binding['target']},clock=lambda:int(time.time()),recollect=lambda:(binding,old,new))
                result=tx.execute(job=job,action=action,evidence=(binding,old,new),original_job=original,
                    operator_dir=root/'permits',state_dir=root/'state',native_lock_path=root/'shared/native-update.lock',
                    world=world,operator_uid=0,target_uid=0,target_gid=os.getegid(),target_mode=0o644,
                    allowlist={binding['target']},gate=gate,clock=lambda:int(time.time()),revalidate=lambda:binding)
                need(op.project_status(state_dir=root/'state',status_dir=root/'status',job=job,operator_uid=0,
                    reader_gid=os.getegid())==tx.maintenance_projection(result),'Protected status mismatch')
                return result['status']
            # Real external and browser-like non-root loopback connections.
            a=client('192.0.2.1',mode='hold');b=client('2001:db8:4040::1',mode='hold')
            c=client('127.0.0.1',mode='hold',external=False)
            gate.fence()
            for host,external in [('192.0.2.1',True),('2001:db8:4040::1',True),('127.0.0.1',False),('::1',False)]:
                need(client(host,external=external)!=0,'New connection leaked through fence')
            need(client('192.0.2.1',4041)==0,'Unrelated port blocked')
            need(gate.connections()>=3,'Established clients missing')
            gate.reopen()
            need(transaction('a'*32)=='deferred-active','Occupied transaction was not deferred')
            need('stop' not in gate.transitions and target.read_bytes()==old,'Occupied realm was changed')
            for p in (a,b,c):
                p.stdin.write('ping\n');p.stdin.flush();ready(p,'STILL_CONNECTED');need(p.wait(timeout=5)==0,'Existing connection failed')
            wait_for(lambda:gate.connections()==0,'Established clients did not drain')
            gate.reject.add(r.digest(new))
            need(transaction('b'*32)=='compensated' and target.read_bytes()==old and not gate.fenced(),'Compensation failed')
            gate.reject.clear()
            need(transaction('c'*32)=='complete' and target.read_bytes()==new,'Publish failed')
            need(transaction('d'*32,'rollback','c'*32)=='complete' and target.read_bytes()==old,'Rollback failed')
            need(sentinel.read_bytes()==fixtures.room(4) and not gate.fenced() and gate.is_serving(),'Unrelated data or ingress changed')
            need(client('192.0.2.1')==0 and client('::1',external=False)==0,'Ingress failed to reopen')
            print('HD_WORLD_LINUX_ISOLATION_OK ipv4 ipv6 loopback active-deferral publish compensation rollback projection unrelated-port reopen')
    finally:
        for p in held:terminate(p)
        if unrelated:unrelated.close()
        if gate:gate.cleanup()
        terminate(peer)

if __name__=='__main__':main()

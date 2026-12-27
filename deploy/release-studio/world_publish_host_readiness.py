#!/usr/bin/env python3
"""Read-only operator commissioning checks. Not a publisher or service installer.

Checks the fixed existing HollowDeep service, browser bridge, native executable,
native file directory metadata and shared release lock. No command accepts a
target or unit from the web. This report does not authorize a transaction or
replace the empty-realm/writer checks that must run again under a live fence.
No player saves or record contents are read. Exact target evidence is separate.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time

import native_catalog as nc

NATIVE = 'hollowdeep.service'
BRIDGE = 'hollowdeep-browser.service'
WORLD = Path('/srv/hollowdeep/world')
BINARY = WORLD/'src_3.00/frp.new'
LOCK = Path('/etc/hollowdeep/native-update.lock')
FIELDS = ('Id','LoadState','ActiveState','SubState','MainPID','ControlGroup','User','Group')
STATES = {'LISTEN','ESTAB','SYN-SENT','SYN-RECV','FIN-WAIT-1','FIN-WAIT-2','TIME-WAIT','CLOSE',
          'CLOSE-WAIT','LAST-ACK','CLOSING','NEW-SYN-RECV'}
ENV = {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LANG':'C'}

def require(ok,message):
    if not ok:raise ValueError(message)

def parse_unit(text, expected):
    require(expected in (NATIVE,BRIDGE),'Unexpected service identity')
    rows={}
    for line in text.splitlines():
        key,sep,value=line.partition('=')
        require(sep and key in FIELDS and key not in rows,'Invalid unit property output')
        rows[key]=value
    require(set(rows)==set(FIELDS) and rows['Id']==expected,'Incomplete systemd identity')
    require(rows['LoadState']=='loaded' and rows['ActiveState']=='active' and rows['SubState']=='running',
            'Service not verified running')
    require(re.fullmatch(r'[1-9][0-9]*',rows['MainPID']) and int(rows['MainPID'])>1,
            'Invalid service MainPID')
    require(rows['ControlGroup'].startswith('/') and rows['ControlGroup'].endswith('/'+expected),'Unexpected service cgroup')
    return rows

def socket_inventory(text, pid):
    rows=[line.split() for line in text.splitlines()]
    require(len(rows)<=10000 and all(len(x)>=5 and x[0] in STATES for x in rows),'Unexpected native socket state')
    listeners=[x for x in rows if x[0]=='LISTEN']
    require(bool(listeners) and all(re.findall(r'pid=(\d+)', ' '.join(x[5:]))==[str(pid)] for x in listeners),
            'Native listener owner differs or is unknown')
    return {'listeners':len(listeners),'established':sum(x[0]=='ESTAB' for x in rows),
            'nonterminal':sum(x[0] not in ('LISTEN','TIME-WAIT','CLOSE') for x in rows)}

@dataclass(frozen=True)
class Process:
    pid: int
    uid: int
    gid: int
    cgroup: str
    executable: Path

def process_identity(pid):
    root=Path('/proc')/str(pid)
    # No /proc/*/environ, command line, socket peers or player data.
    status=(root/'status').read_text()
    ids=[]
    for key in ('Uid','Gid'):
        match=re.search(r'^'+key+r':\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)$',status,re.M)
        require(match is not None and len(set(match.groups()))==1,'Mixed real/effective process identity')
        ids.append(int(match.group(1)))
    groups=(root/'cgroup').read_text().splitlines()
    unified=[x[3:] for x in groups if x.startswith('0::')]
    require(len(unified)==1,'Unified service cgroup not verified')
    return Process(pid,*ids,unified[0],Path(os.readlink(root/'exe')))

def exe_sha(path, maximum=20*1024*1024):
    parent=nc.open_dir(path.parent)
    try:
        def read(fd):
            s=os.fstat(fd)
            require(stat.S_ISREG(s.st_mode) and s.st_nlink==1,'Unexpected executable type')
            return nc.pread(fd,s.st_size,0)
        data,_=nc.read_record(parent,path.name,read,1,maximum)
        require(data is not None,'Invalid executable size')
        return hashlib.sha256(data).hexdigest()
    finally:os.close(parent)

def running_image_sha(pid, maximum=20*1024*1024):
    # /proc/<verified main PID>/exe is a deliberate kernel-owned magic link
    # to the running executable, not a path supplied by a web request.
    fd=os.open(Path('/proc')/str(pid)/'exe',os.O_RDONLY|os.O_CLOEXEC)
    try:
        a=os.fstat(fd)
        require(stat.S_ISREG(a.st_mode) and 0<a.st_size<=maximum,'Unexpected running executable size')
        data=nc.pread(fd,a.st_size,0);b=os.fstat(fd)
        require(len(data)==a.st_size and (a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns,a.st_ctime_ns)
                ==(b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns,b.st_ctime_ns),'Running executable changed')
        return hashlib.sha256(data).hexdigest()
    finally:os.close(fd)

def protected_metadata(path,uid,mode=None,directory=False):
    if directory:
        fd=nc.open_dir(path)
    else:
        parent=nc.open_dir(path.parent)
        try:fd=os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=parent)
        finally:os.close(parent)
    try:
        s=os.fstat(fd)
        require((stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and s.st_nlink==1)
                and s.st_uid==uid and (stat.S_IMODE(s.st_mode)==mode if mode is not None else not s.st_mode&0o002),
                'Unexpected directory or lock permissions')
        return (s.st_dev,s.st_ino,stat.S_IMODE(s.st_mode))
    finally:os.close(fd)

def command(*args):
    return subprocess.check_output(args,text=True,env=ENV,timeout=8,stderr=subprocess.STDOUT)

def collect(expected_binary_sha256, runner=command, proc=process_identity, hasher=exe_sha, metadata=protected_metadata, running_hasher=running_image_sha):
    require(re.fullmatch(r'[a-f0-9]{64}',expected_binary_sha256 or ''),'Full reviewed engine checksum required')
    before={name:parse_unit(runner('systemctl','show',name,'--property='+','.join(FIELDS)),name) for name in (NATIVE,BRIDGE)}
    p={name:proc(int(row['MainPID'])) for name,row in before.items()}
    for name,row in before.items():
        require(p[name].pid==int(row['MainPID']) and p[name].cgroup==row['ControlGroup'] and p[name].uid>0,
                'Service account or PID/cgroup mismatch')
    require(p[NATIVE].executable==BINARY and p[BRIDGE].uid>0,'Native binary or non-root bridge boundary not verified')
    require(hasher(BINARY)==expected_binary_sha256,'Reviewed executable no longer installed')
    # Bind the exact live process image to the reviewed bytes, not just the path.
    require(running_hasher(p[NATIVE].pid)==expected_binary_sha256,'Running executable differs')
    dirs=[metadata(d,p[NATIVE].uid,directory=True) for d in (WORLD,WORLD/'rooms',WORLD/'objmon')]
    metadata(LOCK,0,mode=0o600)
    sockets=socket_inventory(runner('ss','-Htanp','sport = :4040'),p[NATIVE].pid)
    after={name:parse_unit(runner('systemctl','show',name,'--property='+','.join(FIELDS)),name) for name in (NATIVE,BRIDGE)}
    require(before==after and all(proc(p[name].pid)==p[name] for name in p),'Service identity changed during inspection')
    require(dirs==[metadata(d,p[NATIVE].uid,directory=True) for d in (WORLD,WORLD/'rooms',WORLD/'objmon')],
            'Native directory identity changed during inspection')
    return {'schema':'hollowdeep-world-commissioning-readiness-v1','observed_at':int(time.time()),
            'native_service_verified':True,'non_root_bridge_verified':True,'native_executable_verified':True,
            'shared_native_lock_verified':True,'native_directory_identity_verified':True,
            'native_listeners':sockets['listeners'],'native_established':sockets['established'],
            'native_nonterminal':sockets['nonterminal'],'empty_at_observation':sockets['nonterminal']==0,
            'writer_quiescence_verified':False,'exact_target_approved':False,'publication_authorized':False}

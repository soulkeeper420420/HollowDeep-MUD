#!/usr/bin/env python3
"""Restricted single-record transaction coordinator, not a commissioned service.

No CLI, production host adapter, shell command, web endpoint, or installer.
An operator-controlled adapter must supply the exact reviewed host and gate.
"""
import fcntl
import json
import os
import secrets
import stat
from pathlib import Path

import native_catalog as nc
import native_validator as nv
import world_recovery as r
import world_sandbox as ws

PERMIT = 'hollowdeep-operator-world-permit-v1'
JOURNAL = 'hollowdeep-operator-world-journal-v1'
TERMINAL = {'complete','deferred-active','compensated'}
STATUSES = TERMINAL | {'intent','backup-verified','fenced','deferred-ready','quiescent','candidate-written',
                       'candidate-verified','compensating','original-verified','ready-to-reopen','needs-operator'}
LIMIT = 2*1024*1024

def require(ok, message):
    if not ok:
        raise ValueError(message)

def binding_ok(b):
    return (isinstance(b,dict) and set(b)=={'review_sha256','backup_id','plan_sha256','artifact_sha256',
            'target','record_id','live_sha256','candidate_sha256','expires_at'}
            and ws.ident(b['backup_id'],32)
            and all(ws.ident(b[k],64) for k in ('review_sha256','plan_sha256','artifact_sha256','live_sha256','candidate_sha256'))
            and b['live_sha256']!=b['candidate_sha256']
            and isinstance(b['target'],str) and nv.PATH_RE.fullmatch(b['target'])
            and b['target']!='world-review.json' and type(b['record_id']) is int and b['record_id']>0
            and type(b['expires_at']) is int)

def _private_dir(path,uid):
    fd=nc.open_dir(path)
    try:
        s=os.fstat(fd)
        require(s.st_uid==uid and stat.S_IMODE(s.st_mode)==0o700,'Operator directory must be private')
        return fd
    except BaseException:
        os.close(fd);raise

def _private_read(fd,name,uid,limit=65536):
    def read(q):
        s=os.fstat(q)
        require(s.st_uid==uid and stat.S_IMODE(s.st_mode)==0o600,'Operator file must be private')
        return nc.pread(q,s.st_size,0)
    data,_=nc.read_record(fd,name,read,1,limit)
    require(data is not None,'Invalid protected file size')
    return data

def _document(fd,name,uid):
    return json.loads(_private_read(fd,name,uid),object_pairs_hook=nv.unique)

def _write(fd,name,data,exclusive=True):
    tmp='.pending-'+secrets.token_hex(16)
    t=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
    try:
        with os.fdopen(t,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        if exclusive:
            # link is exclusive; unlink temporary name before reading the target.
            os.link(tmp,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
            os.unlink(tmp,dir_fd=fd)
        else:
            os.replace(tmp,name,src_dir_fd=fd,dst_dir_fd=fd)
        os.fsync(fd)
    finally:
        try:os.unlink(tmp,dir_fd=fd)
        except FileNotFoundError:pass

def _write_document(fd,name,doc,exclusive=True):
    _write(fd,name,r.canonical(doc),exclusive)

class Journal:
    def __init__(self,fd,base,clock):
        self.fd=fd;self.clock=clock;self.doc={'schema':JOURNAL,**base,'history':[]}
    def set(self,status,reason=None):
        require(status in STATUSES,'Unknown journal state')
        self.doc['status']=status
        self.doc['updated_at']=self.clock()
        self.doc['history'].append(status)
        if reason is not None:self.doc['reason']=reason
        _write_document(self.fd,'journal.json',self.doc,exclusive=len(self.doc['history'])==1)

def maintenance_projection(doc):
    # Root adapter may publish only this minimal status to a web-readable,
    # non-web-writable directory. Never copy a journal, permit or backup there.
    require(doc.get('schema')==JOURNAL and ws.ident(doc.get('id'),32)
            and doc.get('action') in ('publish','rollback') and doc.get('status') in STATUSES
            and binding_ok(doc.get('binding')) and type(doc.get('updated_at')) is int
            and doc['updated_at']>0,'Invalid journal projection')
    return {'schema':'hollowdeep-world-maintenance-status-v1','id':doc['id'],'action':doc['action'],
            'target':doc['binding']['target'],'status':doc['status'],'updated_at':doc['updated_at']}

class Target:
    """An fd-relative, owner/mode-checked single native file. Never follows links."""
    def __init__(self,world,target,uid,gid,mode):
        require(nv.PATH_RE.fullmatch(target) and target!='world-review.json','Unexpected native target')
        require(type(uid) is int and uid>=0 and type(gid) is int and gid>=0
                and type(mode) is int and mode in (0o600,0o640,0o644,0o660,0o664),'Unexpected native file metadata')
        self.name=target.split('/')[1];folder=target.split('/')[0];self.uid=uid;self.gid=gid;self.mode=mode
        self.world=Path(world);self.folder=folder
        w=nc.open_dir(self.world)
        try:
            self.fd=os.open(folder,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=w)
            try:
                for d in (w,self.fd):
                    s=os.fstat(d)
                    require(s.st_uid==uid and not s.st_mode&0o002,'Unexpected native directory ownership')
            except BaseException:
                os.close(self.fd);raise
        except BaseException:
            os.close(w);raise
        self.worldfd=w
    def close(self):
        os.close(self.fd);os.close(self.worldfd)
    def _anchored(self):
        for by_name,descriptor in ((os.stat(self.world,follow_symlinks=False),os.fstat(self.worldfd)),
                                   (os.stat(self.folder,dir_fd=self.worldfd,follow_symlinks=False),os.fstat(self.fd))):
            require(stat.S_ISDIR(by_name.st_mode) and (by_name.st_dev,by_name.st_ino)==(descriptor.st_dev,descriptor.st_ino),
                    'Native directory identity changed')
    def read(self):
        self._anchored()
        def record(f):
            s=os.fstat(f)
            require(s.st_uid==self.uid and s.st_gid==self.gid and stat.S_IMODE(s.st_mode)==self.mode,
                    'Unexpected native target ownership or mode')
            return nc.pread(f,s.st_size,0)
        raw,key=nc.read_record(self.fd,self.name,record,1,LIMIT)
        require(raw is not None,'Invalid native target size')
        return raw,key
    def swap(self,expected,change,guard):
        raw,key=self.read()
        require(r.digest(raw)==expected,'Native target baseline changed')
        require(isinstance(change,bytes) and 1<=len(change)<=LIMIT,'Invalid replacement length')
        tmp='.hd-publish-'+secrets.token_hex(16)
        f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=self.fd)
        try:
            with os.fdopen(f,'wb') as stream:
                s=os.fstat(stream.fileno())
                if (s.st_uid,s.st_gid)!=(self.uid,self.gid):
                    os.fchown(stream.fileno(),self.uid,self.gid)
                os.fchmod(stream.fileno(),self.mode)
                stream.write(change);stream.flush();os.fsync(stream.fileno())
            def verify_temp(t):
                s=os.fstat(t)
                require((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(self.uid,self.gid,self.mode),'Candidate metadata differs')
                return nc.pread(t,s.st_size,0)
            staged,_=nc.read_record(self.fd,tmp,verify_temp,1,LIMIT)
            require(staged==change,'Candidate readback differs')
            guard()
            require(self.read()[1]==key,'Native target identity changed before swap')
            os.replace(tmp,self.name,src_dir_fd=self.fd,dst_dir_fd=self.fd)
            os.fsync(self.fd)
            require(self.read()[0]==change,'Native target readback differs after swap')
        finally:
            try:os.unlink(tmp,dir_fd=self.fd)
            except FileNotFoundError:pass

def _permit(fd,job,uid,action,binding,original_job,now):
    p=_document(fd,job+'.json',uid)
    require(set(p)=={'schema','id','action','binding','original_job','issued_at','expires_at','confirmation'}
            and p['schema']==PERMIT and p['id']==job and p['action']==action
            and p['binding']==binding and p['original_job']==original_job
            and p['confirmation']==action.upper()+' '+binding['target']
            and type(p['issued_at']) is int and type(p['expires_at']) is int
            and p['issued_at']<=now<=p['expires_at'] and 0<p['expires_at']-p['issued_at']<=300,
            'Independent operator permit is invalid or expired')
    if action=='publish':
        require(p['expires_at']<=binding['expires_at'],'Permit exceeds review evidence window')
    return p

def _native_lock(path,uid):
    path=Path(path)
    parent=nc.open_dir(path.parent)
    lock=None
    try:
        meta=os.fstat(parent)
        require(meta.st_uid==uid and not meta.st_mode&0o022,'Unprotected native lock directory')
        lock=os.open(path.name,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,0o600,dir_fd=parent)
        meta=os.fstat(lock)
        require(stat.S_ISREG(meta.st_mode) and meta.st_nlink==1 and meta.st_uid==uid
                and stat.S_IMODE(meta.st_mode)==0o600,'Unprotected native update lock')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return lock
    except BaseException:
        if lock is not None:os.close(lock)
        raise
    finally:os.close(parent)

def _job_dir(state,job,uid):
    fd=os.open(job,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=state)
    try:
        s=os.fstat(fd)
        require(s.st_uid==uid and stat.S_IMODE(s.st_mode)==0o700,'Invalid protected journal directory')
        return fd
    except BaseException:
        os.close(fd);raise

def _history(state,uid,job,original_job,action,binding):
    names=os.listdir(state)
    require(len(names)<=128,'Private journal archive limit reached')
    for n in names:
        if n=='lock':continue
        require(ws.ident(n,32),'Unexpected protected journal entry')
        d=_job_dir(state,n,uid)
        try:
            doc=_document(d,'journal.json',uid)
            require(doc.get('schema')==JOURNAL and doc.get('id')==n and doc.get('status') in TERMINAL,
                    'Interrupted release requires operator reconciliation')
            require(n!=job,'Operator permit already used')
            if action=='publish' and doc.get('action')=='publish' and doc.get('status')=='complete':
                require(doc.get('binding',{}).get('backup_id')!=binding['backup_id'],
                        'This protected backup/review already published; create fresh evidence')
            if original_job is not None and doc.get('original_job')==original_job and doc.get('status')=='complete':
                raise ValueError('Original release has already been rolled back')
        finally:os.close(d)

def _prior(state,uid,original,binding):
    d=_job_dir(state,original,uid)
    try:
        doc=_document(d,'journal.json',uid)
        require(doc.get('schema')==JOURNAL and doc.get('id')==original and doc.get('action')=='publish'
                and doc.get('status')=='complete' and doc.get('binding')==binding,'Original successful publication is missing')
        old=_private_read(d,'before.bin',uid,LIMIT)
        require(r.digest(old)==binding['live_sha256']==doc.get('before_sha256')
                and doc.get('after_sha256')==binding['candidate_sha256'],'Original release recovery bytes differ')
        return old
    finally:os.close(d)

def execute(*, job, action, evidence, original_job, operator_dir, state_dir, native_lock_path, world, operator_uid,
            target_uid,target_gid,target_mode, allowlist, gate, clock, revalidate):
    """Execute one transaction using an independently configured maintenance adapter.

    Adapter contract (implementation must be host-reviewed):
    is_serving(), fence(), fenced(), connections() [all native sockets], stop(),
    stopped(), no_other_writers(), start_private(), verify_runtime(target,sha),
    reopen(). fence must block *all* native ingress without disconnecting sessions;
    start_private must leave the fence closed. Any ambiguous failure retains fence.
    revalidate() must independently re-read protected evidence and cancellation
    (publish) or successful receipt/restore approval (rollback) at execution time.
    clock is UTC epoch seconds; the production adapter must supply a real clock.
    The trusted adapter must pin native_lock_path to the existing shared native
    release lock. The coordinator holds it and its internal journal lock throughout.
    """
    require(action in ('publish','rollback') and ws.ident(job,32),'Invalid transaction request')
    require((action=='publish' and original_job is None) or
            (action=='rollback' and ws.ident(original_job,32) and original_job!=job),'Invalid rollback relationship')
    binding,old,new=evidence
    require(binding_ok(binding) and allowlist=={binding['target']},'One independently allowlisted target required')
    require(isinstance(old,bytes) and isinstance(new,bytes) and 1<=len(old)<=LIMIT and 1<=len(new)<=LIMIT
            and r.digest(old)==binding['live_sha256'] and r.digest(new)==binding['candidate_sha256'],'Evidence bytes differ')
    perm=_private_dir(operator_dir,operator_uid);state=None;lock=None;native_lock=None;d=None;t=None
    try:
        native_lock=_native_lock(native_lock_path,operator_uid)
        state=_private_dir(state_dir,operator_uid)
        lock=os.open('lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,0o600,dir_fd=state)
        s=os.fstat(lock)
        require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==operator_uid and stat.S_IMODE(s.st_mode)==0o600,
                'Unexpected operator journal lock')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        _history(state,operator_uid,job,original_job,action,binding)
        permit=_permit(perm,job,operator_uid,action,binding,original_job,clock())
        require(revalidate()==binding,'Review or rollback evidence changed')
        if action=='rollback':
            require(_prior(state,operator_uid,original_job,binding)==old,'Original backup differs')
            before,after=new,old
        else:before,after=old,new
        before_sha,after_sha=r.digest(before),r.digest(after)
        t=Target(world,binding['target'],target_uid,target_gid,target_mode)
        require(t.read()[0]==before,'Current native baseline differs')
        require(gate.is_serving() is True and gate.fenced() is False,'Unexpected initial maintenance state')
        os.mkdir(job,mode=0o700,dir_fd=state);os.fsync(state)
        d=_job_dir(state,job,operator_uid)
        j=Journal(d,{'id':job,'action':action,'original_job':original_job,'binding':binding,
                     'permit_sha256':r.digest(r.canonical(permit)),'before_sha256':before_sha,'after_sha256':after_sha},clock)
        j.set('intent')
        _write(d,'before.bin',before)
        require(_private_read(d,'before.bin',operator_uid,LIMIT)==before,'Recovery copy verification failed')
        j.set('backup-verified')
        def fence_guard():
            require(gate.fenced() is True,'Native connection fence not confirmed')
            count=gate.connections()
            require(type(count) is int and count==0,'Native realm is not empty')
        def stopped_guard():
            fence_guard()
            require(gate.stopped() is True and gate.no_other_writers() is True,'Native realm is not quiescent')
        def recheck():
            require(_permit(perm,job,operator_uid,action,binding,original_job,clock())==permit,'Operator permit changed')
            require(revalidate()==binding,'Review or rollback evidence changed')
        opening_attempted=False
        def reopen(status):
            nonlocal opening_attempted
            # Persist a blocked-ready marker before allowing connections. A crash
            # between reopening and the terminal receipt requires operator review.
            fence_guard()
            require(gate.is_serving() is True,'Native service not ready')
            j.set('ready-to-reopen')
            opening_attempted=True
            gate.reopen()
            require(gate.fenced() is False and gate.is_serving() is True,'Ingress reopen not confirmed')
            j.set(status)
            return dict(j.doc)
        try:
            gate.fence()
            require(gate.fenced() is True,'Native connection fence not confirmed')
            count=gate.connections()
            require(type(count) is int and count>=0,'Native connection count unavailable')
            j.set('fenced')
            if count:
                # Do not stop or disconnect any existing client. No native bytes changed.
                require(gate.is_serving() is True,'Native service changed while deferring')
                j.set('deferred-ready')
                opening_attempted=True
                gate.reopen()
                require(gate.fenced() is False and gate.is_serving() is True,'Ingress reopen not confirmed')
                j.set('deferred-active');return dict(j.doc)
            fence_guard()
            gate.stop()
            stopped_guard()
            j.set('quiescent')
            recheck()
            stopped_guard()
            require(t.read()[0]==before,'Native baseline changed after fence')
            t.swap(before_sha,after,stopped_guard)
            j.set('candidate-written')
            gate.start_private()
            fence_guard()
            require(gate.is_serving() is True and gate.verify_runtime(binding['target'],after_sha) is True
                    and t.read()[0]==after,'Native runtime verification failed')
            j.set('candidate-verified')
            return reopen('complete')
        except Exception:
            # Once ingress might have reopened, clients may have observed the
            # candidate. Re-fence without disconnecting anyone and never compensate.
            if opening_attempted:
                try:gate.fence()
                except Exception:pass
                j.set('needs-operator','Ingress reopen or terminal journal uncertain; no automatic rollback')
                return dict(j.doc)
            # Never compensate when ingress/zero connections cannot be verified.
            try:
                fence_guard()
                observed=t.read()[0]
                require(observed in (before,after),'Unrelated native change; do not overwrite')
                if gate.stopped() is not True:
                    require(gate.is_serving() is True,'Native service state is unknown')
                    gate.stop()
                stopped_guard()
                j.set('compensating')
                if observed==after:
                    require(_private_read(d,'before.bin',operator_uid,LIMIT)==before,'Recovery copy differs')
                    t.swap(after_sha,before,stopped_guard)
                require(t.read()[0]==before,'Original bytes not restored')
                gate.start_private()
                fence_guard()
                require(gate.is_serving() is True and gate.verify_runtime(binding['target'],before_sha) is True
                        and t.read()[0]==before,'Original runtime verification failed')
                j.set('original-verified')
                return reopen('compensated')
            except Exception:
                if opening_attempted:
                    try:gate.fence()
                    except Exception:pass
                j.set('needs-operator','Transaction ambiguous; no retry or unrelated-file overwrite')
                return dict(j.doc)
    finally:
        if t is not None:t.close()
        for fd in (d,lock,state,native_lock,perm):
            if fd is not None:os.close(fd)

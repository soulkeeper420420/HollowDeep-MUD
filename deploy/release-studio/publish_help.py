#!/usr/bin/env python3
"""Capability-limited publisher for existing help text only. No shell, source, binary, or world writes."""
import argparse, hashlib, json, os, re, stat, tempfile, time
from pathlib import Path
from validator import validate, HELP_TARGET

ID=re.compile(r'[a-f0-9]{32}\Z')
DIGEST=re.compile(r'[a-f0-9]{64}\Z')

def digest(data): return hashlib.sha256(data).hexdigest()

def regular_bytes(directory,name,limit):
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
    try:
        s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_size>limit:raise ValueError('Unexpected file type or size')
        with os.fdopen(os.dup(fd),'rb') as f:
            data=f.read(limit+1)
            if len(data)>limit:raise ValueError('File exceeds limit')
        return data,s
    finally:os.close(fd)

def dirfd(path):
    # Walk and pin every component; never follow a symlink in a privileged path.
    if isinstance(path,int):return os.dup(path)
    p=Path(path)
    if not p.is_absolute() or '..' in p.parts:raise ValueError('Absolute directory required')
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    fd=os.open('/',flags)
    try:
        for part in p.parts[1:]:
            child=os.open(part,flags,dir_fd=fd);os.close(fd);fd=child
        return fd
    except BaseException:
        os.close(fd);raise

def atomic_write(directory,name,data,mode,uid,gid):
    temp='.release-'+os.urandom(16).hex()
    fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=directory)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fchown(f.fileno(),uid,gid);os.fchmod(f.fileno(),mode);os.fsync(f.fileno())
        os.replace(temp,name,src_dir_fd=directory,dst_dir_fd=directory);os.fsync(directory)
    finally:
        try:os.unlink(temp,dir_fd=directory)
        except FileNotFoundError:pass

def check_binding(ident,target,sha,expected,allowlist):
    if not all(isinstance(x,str) for x in (ident,target,sha,expected)) or not ID.fullmatch(ident) or not HELP_TARGET.fullmatch(target) or target not in allowlist or not DIGEST.fullmatch(sha) or not DIGEST.fullmatch(expected):
        raise ValueError('Unapproved target or invalid checksum')

def trusted_backup(bf,name,expected):
    data,s=regular_bytes(bf,name,65536)
    if s.st_uid!=os.fstat(bf).st_uid or stat.S_IMODE(s.st_mode)!=0o600 or s.st_nlink!=1 or digest(data)!=expected:
        raise RuntimeError('Backup identity, permissions or checksum mismatch')
    return data

def replace_verified(hf,bf,ident,target,data,sha,expected,status,owner=None):
    before,s=regular_bytes(hf,target,65536)
    if s.st_mode&0o7022 or s.st_nlink!=1 or (owner is not None and (s.st_uid,s.st_gid)!=owner):raise ValueError('Unsafe live file permissions, owner or links')
    if digest(before)!=expected:raise ValueError('Live baseline changed; review again')
    if digest(data)!=sha:raise ValueError('Replacement checksum mismatch')
    if data==before:return {'status':'unchanged','target':target,'sha256':sha}
    backup=ident+'-'+target+'.bak'
    # Never reuse a backup or overwrite an earlier receipt's recovery bytes.
    backupfd=os.open(backup,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=bf)
    with os.fdopen(backupfd,'wb') as f:
        f.write(before);f.flush();os.fchmod(f.fileno(),0o600);os.fsync(f.fileno())
    os.fsync(bf)
    trusted_backup(bf,backup,expected)
    try:
        latest,t=regular_bytes(hf,target,65536)
        if digest(latest)!=expected or (t.st_dev,t.st_ino,t.st_mode,t.st_uid,t.st_gid,t.st_nlink)!=(s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_gid,s.st_nlink):raise ValueError('Live file changed during publication')
        atomic_write(hf,target,data,stat.S_IMODE(s.st_mode),s.st_uid,s.st_gid)
        after,_=regular_bytes(hf,target,65536)
        if digest(after)!=sha:raise RuntimeError('Post-write checksum mismatch')
    except BaseException:
        # Restore only if this transaction's bytes are still installed.
        try:
            after,_=regular_bytes(hf,target,65536)
            if digest(after)==sha:
                atomic_write(hf,target,before,stat.S_IMODE(s.st_mode),s.st_uid,s.st_gid)
                if digest(regular_bytes(hf,target,65536)[0])!=expected:raise RuntimeError('Automatic recovery requires operator review')
        except OSError:raise RuntimeError('Automatic recovery requires operator review')
        raise
    return {'status':status,'target':target,'sha256':sha,'previous_sha256':expected,'backup':backup,'backup_verified':True}

def publish_one(help_dir,staging_dir,backup_dir,request,allowlist,owner=None):
    """Every argument other than request comes from root-owned installation configuration."""
    if not isinstance(request,dict) or set(request)!={'id','target','sha256','expected_sha256'}:raise ValueError('Invalid request schema')
    ident,target,sha,expected=[request[k] for k in ('id','target','sha256','expected_sha256')]
    check_binding(ident,target,sha,expected,allowlist)
    hf=dirfd(help_dir); sf=dirfd(staging_dir); bf=dirfd(backup_dir)
    try:
        bundle=os.open(ident,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=sf)
        try:data,_=regular_bytes(bundle,'payload',65536)
        finally:os.close(bundle)
        classification=validate(data,'help' if target.startswith('help.') else 'spell-help',target)
        if classification['sha256']!=sha:raise ValueError('Staged artifact checksum mismatch')
        return replace_verified(hf,bf,ident,target,data,sha,expected,'published',owner)
    finally:os.close(hf);os.close(sf);os.close(bf)

def rollback_id(release_id):
    return digest(('rollback:'+release_id).encode())[:32]

def rollback_one(help_dir,backup_dir,request,receipt,allowlist,owner=None):
    """Receipt comes ONLY from the operator-protected results directory."""
    if not isinstance(request,dict) or set(request)!={'id','release_id','target','sha256','expected_sha256'}:raise ValueError('Invalid rollback schema')
    ident,release_id,target,sha,expected=[request[k] for k in ('id','release_id','target','sha256','expected_sha256')]
    check_binding(ident,target,sha,expected,allowlist)
    if not isinstance(release_id,str) or not ID.fullmatch(release_id) or ident!=rollback_id(release_id):raise ValueError('Invalid release reference')
    original_backup=release_id+'-'+target+'.bak'
    if (not isinstance(receipt,dict) or receipt.get('id')!=release_id or receipt.get('status')!='published'
        or receipt.get('target')!=target or receipt.get('sha256')!=expected or receipt.get('previous_sha256')!=sha
        or receipt.get('backup')!=original_backup or receipt.get('backup_verified') is not True):
        raise ValueError('Rollback requires a verified publication receipt')
    hf=dirfd(help_dir);bf=dirfd(backup_dir)
    try:
        # Original bytes are restored exactly; never read backup paths supplied by the browser.
        data=trusted_backup(bf,original_backup,sha)
        result=replace_verified(hf,bf,ident,target,data,sha,expected,'rolled-back',owner)
        return {**result,'release_id':release_id}
    finally:os.close(hf);os.close(bf)

def main():
    p=argparse.ArgumentParser();p.add_argument('--config',required=True,type=Path);p.add_argument('--request',required=True,type=Path);a=p.parse_args()
    cfg=a.config.lstat()
    if cfg.st_uid!=0 or cfg.st_mode&0o022 or not stat.S_ISREG(cfg.st_mode):raise SystemExit('Configuration must be root-owned and not writable by web users.')
    c=json.loads(a.config.read_text())
    if not c.get('enabled'):raise SystemExit('Publishing disabled by operator.')
    # No production path comes from the website request.
    roots=[Path(c[k]) for k in ('help_directory','staging_directory','backup_directory')]
    if any(not r.is_absolute() or r.resolve()!=r or not r.is_dir() for r in roots):raise SystemExit('Invalid configured directories')
    if not isinstance(c.get('allowlist'),list) or not all(isinstance(t,str) and HELP_TARGET.fullmatch(t) for t in c['allowlist']):raise SystemExit('Invalid help allowlist')
    if a.request.is_symlink() or not a.request.is_file() or a.request.stat().st_size>8192:raise SystemExit('Invalid request file')
    print(json.dumps(publish_one(*roots,json.loads(a.request.read_text()),set(c['allowlist']))))
if __name__=='__main__':main()

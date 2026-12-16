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
    return os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)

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

def publish_one(help_dir,staging_dir,backup_dir,request,allowlist):
    """Every argument other than request comes from root-owned installation configuration."""
    if not isinstance(request,dict) or set(request)!={'id','target','sha256','expected_sha256'}:raise ValueError('Invalid request schema')
    ident,target,sha,expected=[request[k] for k in ('id','target','sha256','expected_sha256')]
    if not all(isinstance(x,str) for x in (ident,target,sha,expected)) or not ID.fullmatch(ident) or not HELP_TARGET.fullmatch(target) or target not in allowlist or not DIGEST.fullmatch(sha) or not DIGEST.fullmatch(expected):
        raise ValueError('Unapproved target or invalid checksum')
    hf=dirfd(help_dir); sf=dirfd(staging_dir); bf=dirfd(backup_dir)
    try:
        bundle=os.open(ident,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=sf)
        try: data,_=regular_bytes(bundle,'payload',65536)
        finally:os.close(bundle)
        classification=validate(data,'help' if target.startswith('help.') else 'spell-help',target)
        if classification['sha256']!=sha:raise ValueError('Staged artifact checksum mismatch')
        before,s=regular_bytes(hf,target,65536)
        if s.st_mode&0o022:raise ValueError('Live file is writable by group or others')
        if digest(before)!=expected:raise ValueError('Live baseline changed; review again')
        if data==before:return {'status':'unchanged','target':target,'sha256':sha}
        backup=ident+'-'+target+'.bak'
        # Refuse duplicate backup ID; never overwrite an earlier copy.
        backupfd=os.open(backup,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=bf)
        with os.fdopen(backupfd,'wb') as f:f.write(before);f.flush();os.fsync(f.fileno())
        os.fsync(bf)
        checked_backup,_=regular_bytes(bf,backup,65536)
        if digest(checked_backup)!=expected:raise RuntimeError("Backup checksum mismatch; publication stopped")
        try:
            latest,t=regular_bytes(hf,target,65536)
            if digest(latest)!=expected or (t.st_dev,t.st_ino)!=(s.st_dev,s.st_ino):raise ValueError('Live file changed during publication')
            atomic_write(hf,target,data,stat.S_IMODE(s.st_mode),s.st_uid,s.st_gid)
            after,_=regular_bytes(hf,target,65536)
            if digest(after)!=sha:raise RuntimeError('Post-publication checksum mismatch')
        except BaseException:
            # Restore only if this publisher's bytes are still installed.
            try:
                after,_=regular_bytes(hf,target,65536)
                if digest(after)==sha:atomic_write(hf,target,before,stat.S_IMODE(s.st_mode),s.st_uid,s.st_gid)
            except OSError:pass
            raise
        return {'status':'published','target':target,'sha256':sha,'previous_sha256':expected,'backup':backup,'backup_verified':True}
    finally:os.close(hf);os.close(sf);os.close(bf)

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

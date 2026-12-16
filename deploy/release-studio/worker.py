#!/usr/bin/env python3
"""Process browser-approved numbered-help requests. Disabled until root config enables explicit targets."""
import argparse, fcntl, grp, json, os, stat
from pathlib import Path
from publish_help import publish_one, digest, dirfd, regular_bytes, atomic_write, ID, HELP_TARGET

def read_config(path):
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:raise ValueError('Untrusted config')
    c=json.loads(path.read_text())
    keys=('help_directory','staging_directory','requests_directory','results_directory','backup_directory')
    for key in keys:
        p=Path(c[key])
        if not p.is_absolute() or p.resolve()!=p or not p.is_dir():raise ValueError('Unsafe configured directory')
        c[key]=p
    if not isinstance(c.get('allowlist'),list) or not all(isinstance(t,str) and HELP_TARGET.fullmatch(t) for t in c['allowlist']):raise ValueError('Unsafe target allowlist')
    for key in ('results_directory','backup_directory'):
        s=c[key].lstat()
        if s.st_uid!=0 or s.st_mode&0o022:raise ValueError('Root output directory not protected')
    return c

def run(c):
    gid=grp.getgrnam('www-data').gr_gid
    rf=dirfd(c['results_directory']);qf=dirfd(c['requests_directory']);hf=dirfd(c['help_directory'])
    try:
        # Publish only root-generated hashes, never direct paths.
        catalog={}
        if c.get('enabled') is True:
            for target in c['allowlist']:
                try:
                    data,s=regular_bytes(hf,target,65536)
                    if not s.st_mode&0o022:catalog[target]=digest(data)
                except (OSError,ValueError):continue
        atomic_write(rf,'catalog.json',json.dumps({'enabled':c.get('enabled') is True,'targets':catalog}).encode(),0o640,0,gid)
        if c.get('enabled') is not True:return
        processed=0
        for name in sorted(os.listdir(qf)):
            if processed>=50:break
            ident=name.removesuffix('.json')
            if name!=ident+'.json' or not ID.fullmatch(ident):continue
            try:regular_bytes(rf,ident+'.json',65536);continue
            except FileNotFoundError:pass
            processed+=1
            try:
                raw,_=regular_bytes(qf,name,8192);q=json.loads(raw)
                if q.get('id')!=ident or not isinstance(q.get('note'),str) or not 1<=len(q['note'])<=300:raise ValueError('Invalid request')
                request={k:q[k] for k in ('id','target','sha256','expected_sha256')}
                result=publish_one(c['help_directory'],c['staging_directory'],c['backup_directory'],request,set(c['allowlist']))
                result['note']=q['note']
            except (ValueError,KeyError,OSError,RuntimeError):result={'status':'rejected','message':'Independent validation, baseline check, or publication failed. Review and re-stage.'}
            atomic_write(rf,ident+'.json',json.dumps(result).encode(),0o640,0,gid)
        # Update the expected-live hashes after successful publication.
        for target in list(catalog):
            try:catalog[target]=digest(regular_bytes(hf,target,65536)[0])
            except (ValueError,OSError):catalog.pop(target,None)
        atomic_write(rf,'catalog.json',json.dumps({'enabled':True,'targets':catalog}).encode(),0o640,0,gid)
    finally:os.close(hf);os.close(qf);os.close(rf)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',required=True,type=Path);a=p.parse_args()
    if os.geteuid()!=0:raise SystemExit('Root-controlled worker only')
    c=read_config(a.config)
    with open('/run/lock/hollowdeep-release-studio','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);run(c)

#!/usr/bin/env python3
"""Process narrowly scoped numbered-help requests. No worker is enabled by the website installer."""
import argparse, datetime, fcntl, grp, json, os, stat, time
from pathlib import Path
from publish_help import publish_one, rollback_one, digest, dirfd, regular_bytes, atomic_write, ID, HELP_TARGET

def read_config(path):
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:raise ValueError('Untrusted config')
    c=json.loads(path.read_text())
    keys=('help_directory','staging_directory','requests_directory','results_directory','backup_directory')
    for key in keys:
        p=Path(c[key])
        if not p.is_absolute() or p.resolve()!=p or not p.is_dir():raise ValueError('Unsafe configured directory')
        # Refuse a path that a non-root parent could redirect after validation.
        for parent in p.parents:
            st=parent.lstat()
            if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:raise ValueError('Unprotected directory ancestry')
        c[key]=p
    if any(c[a]==c[b] or c[a] in c[b].parents for a in keys for b in keys if a!=b):raise ValueError('Directories must be distinct and nonoverlapping')
    if not isinstance(c.get('allowlist'),list) or len(c['allowlist'])>100 or not all(isinstance(t,str) and HELP_TARGET.fullmatch(t) for t in c['allowlist']):raise ValueError('Unsafe target allowlist')
    # Privileged output and live-target directories must be protected from web writes.
    for key in ('help_directory','results_directory','backup_directory'):
        s=c[key].lstat()
        if s.st_uid!=0 or s.st_mode&0o022:raise ValueError('Root-controlled directory not protected')
    if stat.S_IMODE(c['backup_directory'].stat().st_mode)!=0o700:raise ValueError('Backup directory must be private')
    return c

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def queue_request(raw,ident):
    q=json.loads(raw)
    if not isinstance(q,dict) or q.get('id')!=ident or not isinstance(q.get('note'),str) or not 1<=len(q['note'].strip())<=300:raise ValueError('Invalid request')
    if not isinstance(q.get('requested'),str) or len(q['requested'])>40:raise ValueError('Invalid approval time')
    when=datetime.datetime.fromisoformat(q['requested'])
    if when.tzinfo is None or not -30<time.time()-when.timestamp()<=900:raise ValueError('Approval expired or clock invalid')
    if q.get('action','publish') not in ('publish','rollback'):raise ValueError('Unknown action')
    action=q.get('action','publish')
    fields={'id','target','sha256','expected_sha256'}
    if action=='rollback':fields.add('release_id')
    if set(q)-fields-{'note','requested','action'} or not fields<=set(q):raise ValueError('Invalid request fields')
    return action,{k:q[k] for k in fields},q

def run(c,receipt_uid=0,receipt_gid=None):
    gid=grp.getgrnam('www-data').gr_gid if receipt_gid is None else receipt_gid
    rf=dirfd(c['results_directory']);qf=dirfd(c['requests_directory']);hf=dirfd(c['help_directory'])
    def write(name,obj):
        atomic_write(rf,name,json.dumps(obj).encode(),0o640,receipt_uid,gid)
    def catalog():
        targets={}
        if c.get('enabled') is True:
            for target in c['allowlist']:
                try:
                    data,s=regular_bytes(hf,target,65536)
                    if not s.st_mode&0o7022 and s.st_nlink==1 and (c.get('live_owner') is None or (s.st_uid,s.st_gid)==c['live_owner']):targets[target]=digest(data)
                except (OSError,ValueError):continue
        write('catalog.json',{'enabled':c.get('enabled') is True,'updated_at':int(time.time()),'targets':targets})
    try:
        catalog()
        if c.get('enabled') is not True:return
        processed=0
        for name in sorted(os.listdir(qf)):
            if processed>=50:break
            ident=name.removesuffix('.json')
            if name!=ident+'.json' or not ID.fullmatch(ident):continue
            try:regular_bytes(rf,name,65536);continue
            except FileNotFoundError:pass
            processed+=1
            context={'id':ident,'completed':now()}
            pending='pending-'+ident+'.json'
            # A persisted marker prevents unsafe automatic retries after process or power loss.
            try:
                marker,_=regular_bytes(rf,pending,8192)
                try:
                    prior=json.loads(marker)
                    if isinstance(prior,dict):context.update({k:prior[k] for k in ('action','target','release_id','note','requested') if k in prior})
                except (ValueError,TypeError):pass
                write(name,{**context,'status':'needs-review','message':'Previous processing was interrupted. Operator must inspect live checksum and backup before retrying.'})
                continue
            except FileNotFoundError:pass
            try:
                raw,_=regular_bytes(qf,name,8192);action,request,q=queue_request(raw,ident)
                context.update({'action':action,'note':q['note'],'requested':q['requested']})
                target=request.get('target')
                if not isinstance(target,str) or not HELP_TARGET.fullmatch(target) or target not in c['allowlist']:raise ValueError('Target not allowlisted')
                context['target']=target
                if action=='rollback':
                    release_id=request.get('release_id')
                    if not isinstance(release_id,str) or not ID.fullmatch(release_id):raise ValueError('Invalid release reference')
                    context['release_id']=release_id
                    raw,st=regular_bytes(rf,release_id+'.json',65536)
                    if st.st_uid!=receipt_uid or st.st_mode&0o022:raise ValueError('Untrusted release receipt')
                    receipt=json.loads(raw)
                write(pending,context)
                if action=='publish':
                    result=publish_one(c['help_directory'],c['staging_directory'],c['backup_directory'],request,set(c['allowlist']),c.get('live_owner'))
                else:
                    result=rollback_one(c['help_directory'],c['backup_directory'],request,receipt,set(c['allowlist']),c.get('live_owner'))
            except (ValueError,KeyError,TypeError,UnicodeError,FileNotFoundError):result={'status':'rejected','message':'Independent validation, approval binding or live baseline check failed.'}
            except (OSError,RuntimeError):result={'status':'needs-review','message':'Protected file operation failed. Operator must inspect live checksum and backup.'}
            write(name,{**context,**result,'completed':now()})
            # Receipt durable first; an abandoned marker is harmless once a result exists.
            try:os.unlink(pending,dir_fd=rf);os.fsync(rf)
            except FileNotFoundError:pass
        catalog()
    finally:os.close(hf);os.close(qf);os.close(rf)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',required=True,type=Path);a=p.parse_args()
    if os.geteuid()!=0:raise SystemExit('Root-controlled worker only')
    c=read_config(a.config)
    with open('/run/lock/hollowdeep-release-studio','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);run(c)

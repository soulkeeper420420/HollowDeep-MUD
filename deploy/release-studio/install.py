#!/usr/bin/env python3
"""Install the staging/validation page only. Does NOT enable the publisher."""
import argparse, fcntl, grp, json, os, pwd, stat, subprocess, tempfile
from pathlib import Path
from native_validator import validate_layout

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
ADMIN=Path('/var/www/hollowdeep/public/admin')
PRIVATE=Path('/var/www/hollowdeep/app/hollowdeep-release-studio')
LINK='<p><a href="/admin/release-studio.php">Release Studio</a></p>'

def run(*args):return subprocess.check_output([str(x) for x in args],text=True).strip()

def safe_dir(p,uid=0):
    s=p.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=uid or s.st_mode&0o022:raise RuntimeError('Unsafe directory: '+str(p))

def setup_dir(p,uid,gid,mode):
    if not p.exists() and not p.is_symlink():
        p.mkdir(mode=mode);os.chown(p,uid,gid)
    safe_dir(p,uid)
    os.chown(p,uid,gid);p.chmod(mode)

def dashboard_update(text):
    if 'require_admin()' not in text:raise RuntimeError('Unexpected dashboard authorization')
    if LINK in text:return text
    if text.count('page_end();')!=1:raise RuntimeError('Unexpected dashboard layout')
    return text.replace('page_end();',f"echo '{LINK}';\npage_end();")

def snapshot(p):
    if not p.exists() and not p.is_symlink():return None
    s=p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=0 or s.st_mode&0o022:raise RuntimeError('Unsafe file: '+str(p))
    return p.read_bytes(),s.st_gid,stat.S_IMODE(s.st_mode)

def atomic(p,data,gid,mode):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
    try:os.chown(tmp,0,gid);tmp.chmod(mode);tmp.replace(p)
    finally:tmp.unlink(missing_ok=True)

def isolated_native_layout(source):
    """Copy only native headers and run the trusted probe as an unprivileged user.
    Mask the production MUD and website trees and isolate networking while compiling.
    Failure is fail-closed: never compile or execute these headers as root.
    """
    source=Path(source)
    if source.is_symlink() or not source.is_dir():raise RuntimeError('Native source directory unavailable')
    account=pwd.getpwnam('nobody')
    headers={}
    for name in ('mstruct.h','mtype.h'):
        path=source/name;s=path.lstat()
        if not stat.S_ISREG(s.st_mode) or s.st_size>1024*1024:raise RuntimeError('Invalid native header')
        headers[name]=path.read_bytes()
    with tempfile.TemporaryDirectory(prefix='hd-native-probe-') as tmp:
        stage=Path(tmp);stage.chmod(0o755)
        for name,data in headers.items():
            (stage/name).write_bytes(data);(stage/name).chmod(0o644)
        for name in ('native_layout.c','native_layout.py'):
            (stage/name).write_bytes((HERE/name).read_bytes());(stage/name).chmod(0o644)
        work=stage/'scratch';work.mkdir(mode=0o700);os.chown(work,account.pw_uid,account.pw_gid)
        script="""set -eu
mount -t tmpfs -o mode=000 tmpfs /srv/hollowdeep
mount -t tmpfs -o mode=000 tmpfs /var/www/hollowdeep
cd "$1"
exec runuser -u nobody -- env -i PATH=/usr/bin:/bin TMPDIR="$1/scratch" python3 -B -c 'import json;from native_layout import probe;print(json.dumps(probe(".")))'
"""
        raw=subprocess.check_output(['unshare','--mount','--net','--fork','--propagation','private','/bin/sh','-c',script,'probe',str(stage)],timeout=60)
        layout=validate_layout(json.loads(raw))
    if any((source/name).read_bytes()!=data for name,data in headers.items()):raise RuntimeError('Native headers changed during ABI probe')
    return layout

def install(commit):
    if os.geteuid()!=0 or '172.233.176.81/' not in run('ip','-o','addr','show'):raise RuntimeError('Authorized HollowDeep host only')
    if run('git','-C',REPO,'rev-parse','HEAD')!=commit or run('git','-C',REPO,'status','--porcelain'):raise RuntimeError('Use clean reviewed checkout')
    safe_dir(ADMIN);safe_dir(PRIVATE.parent)
    uid=pwd.getpwnam('www-data').pw_uid;gid=grp.getgrnam('www-data').gr_gid
    setup_dir(PRIVATE,0,gid,0o750)
    for n in ('staging','requests','world-approvals'):setup_dir(PRIVATE/n,uid,gid,0o700)
    setup_dir(PRIVATE/'results',0,gid,0o750)
    # Root-controlled publisher config and worker are intentionally not installed here.
    files={PRIVATE/n:((HERE/n).read_bytes(),gid,0o640) for n in ('validator.py','studio.css','native_validator.py','native_catalog.py','world_baseline.py','world_preview.py','world-review-template.json')}
    layout=isolated_native_layout('/srv/hollowdeep/world/src_3.00')
    files[PRIVATE/'native-layout.json']=(json.dumps(layout).encode(),gid,0o640)
    files[ADMIN/'release-studio.php']=((HERE/'release-studio.php').read_bytes(),0,0o644)
    dash=snapshot(ADMIN/'dashboard.php')
    if dash is None:raise RuntimeError('Dashboard unavailable')
    files[ADMIN/'dashboard.php']=(dashboard_update(dash[0].decode()).encode(),dash[1],dash[2])
    before={p:snapshot(p) for p in files}
    with tempfile.TemporaryDirectory() as stage:
        for p,v in files.items():
            if p.suffix=='.php':
                check=Path(stage)/p.name;check.write_bytes(v[0]);run('php','-l',check)
    backup=Path(tempfile.mkdtemp(prefix='hd-release-studio-backup-',dir='/root'));backup.chmod(0o700)
    for p,v in before.items():
        if v:(backup/p.name).write_bytes(v[0]);(backup/p.name).chmod(0o600)
    pid=run('systemctl','show','-p','MainPID','--value','hollowdeep.service');changed=[]
    try:
        for p,v in files.items():
            if snapshot(p)!=before[p]:raise RuntimeError('Concurrent website change')
            if before[p] and before[p][0]==v[0]:continue
            atomic(p,*v);changed.append(p)
        for host in ('hollowdeepmud.com','www.hollowdeepmud.com'):
            for suffix in ('','?view=uploads','?view=editor','?view=publishing','?view=native','?view=preview','?view=sandbox','?view=recovery','?view=world-publishing','?view=maintenance','?template=world-review','?asset=css','?download='+'0'*32):
                code=run('curl','-sS','--max-time','8','--resolve',host+':443:127.0.0.1','-o','/dev/null','-w','%{http_code}','https://'+host+'/admin/release-studio.php'+suffix)
                if code!='303':raise RuntimeError('Unauthenticated route not protected')
        if run('systemctl','show','-p','MainPID','--value','hollowdeep.service')!=pid:raise RuntimeError('Native PID changed')
        print('Private Release Studio website installed; publication worker configuration unchanged.')
    except BaseException:
        for p in reversed(changed):
            if before[p]:atomic(p,*before[p])
            else:p.unlink(missing_ok=True)
        raise
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('commit');a=p.parse_args()
    with open('/run/lock/hollowdeep-browser-update','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);install(a.commit)

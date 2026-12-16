#!/usr/bin/env python3
"""Provision the private workbook and admin editor; never write game data."""
import argparse, fcntl, grp, hashlib, json, os, stat, subprocess, tempfile
from pathlib import Path
from prepare import extract

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
ADMIN=Path('/var/www/hollowdeep/public/admin')
PRIVATE=Path('/var/www/hollowdeep/app/hollowdeep-content-workbench')
LINK='<p><a href="/admin/content-workbench.php">Content Workbench</a></p>'
NAME='HollowDeep_Content_Workbench.xlsx'

def run(*a): return subprocess.check_output([str(x) for x in a],text=True).strip()

def dashboard_update(s):
    if 'require_admin()' not in s: raise RuntimeError('Dashboard guard not found')
    if LINK in s: return s
    if s.count('page_end();')!=1: raise RuntimeError('Unexpected dashboard layout')
    return s.replace('page_end();',f"echo '{LINK}';\npage_end();")

def snapshot(p):
    if not p.exists() and not p.is_symlink(): return None
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022: raise RuntimeError('Unexpected file: '+str(p))
    return (p.read_bytes(),st.st_gid,stat.S_IMODE(st.st_mode))

def atomic(p,data,gid,mode):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
    try:
        os.chown(tmp,0,gid);tmp.chmod(mode);tmp.replace(p)
    finally: tmp.unlink(missing_ok=True)

def safe_directory(p):
    s=p.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=0 or s.st_mode&0o022: raise RuntimeError('Unexpected directory: '+str(p))

def smoke():
    for host in ('hollowdeepmud.com','www.hollowdeepmud.com'):
        for suffix in ('','?api=sheets','?api=sheet&name=Items','?api=history','?asset=js','?asset=css','?download=baseline'):
            code=run('curl','-sS','--max-time','8','--resolve',host+':443:127.0.0.1','-o','/dev/null','-w','%{http_code}','https://'+host+'/admin/content-workbench.php'+suffix)
            if code!='303': raise RuntimeError('Unauthenticated workbench route did not redirect: '+suffix)

def install(commit, workbook):
    if os.geteuid()!=0 or '172.233.176.81/' not in run('ip','-o','addr','show'): raise RuntimeError('Authorized HollowDeep website host only')
    if run('git','-C',REPO,'rev-parse','HEAD')!=commit or run('git','-C',REPO,'status','--porcelain'): raise RuntimeError('Use reviewed clean checkout')
    if workbook.is_symlink() or not workbook.is_file() or workbook.stat().st_size>15000000: raise RuntimeError('Provide a private, regular XLSX')
    data=workbook.read_bytes();baseline=json.dumps(extract(workbook),ensure_ascii=False,separators=(',',':')).encode()
    safe_directory(ADMIN);safe_directory(PRIVATE.parent)
    gid=grp.getgrnam('www-data').gr_gid
    PRIVATE.mkdir(mode=0o755,exist_ok=True);safe_directory(PRIVATE)
    revisions=PRIVATE/'revisions'
    import pwd
    uid=pwd.getpwnam('www-data').pw_uid
    if not revisions.exists() and not revisions.is_symlink():
        revisions.mkdir(mode=0o700);os.chown(revisions,uid,gid)
    st=revisions.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=uid or st.st_gid!=gid or stat.S_IMODE(st.st_mode)!=0o700: raise RuntimeError('Unexpected revision directory')
    original=snapshot(PRIVATE/NAME)
    if original and original[0]!=data: raise RuntimeError('Baseline replacement requires a separate reviewed revision migration')
    existing=snapshot(ADMIN/'dashboard.php')
    if existing is None: raise RuntimeError('No admin dashboard')
    files={
        PRIVATE/NAME:(data,gid,0o640),
        PRIVATE/'baseline.json':(baseline,gid,0o640),
        PRIVATE/'editor.js':((HERE/'editor.js').read_bytes(),gid,0o640),
        PRIVATE/'editor.css':((HERE/'editor.css').read_bytes(),gid,0o640),
        ADMIN/'content-workbench.php':((HERE/'content-workbench.php').read_bytes(),0,0o644),
        ADMIN/'dashboard.php':(dashboard_update(existing[0].decode()).encode(),existing[1],existing[2]),
    }
    before={p:snapshot(p) for p in files}
    with tempfile.TemporaryDirectory() as stage:
        for p,(content,_,_) in files.items():
            if p.suffix=='.php':
                test=Path(stage)/p.name;test.write_bytes(content);run('php','-l',test)
    backup=Path(tempfile.mkdtemp(prefix='hd-workbench-backup-',dir='/root'));backup.chmod(0o700)
    for p,v in before.items():
        if v: (backup/p.name).write_bytes(v[0]);(backup/p.name).chmod(0o600)
    pid=run('systemctl','show','-p','MainPID','--value','hollowdeep.service')
    changed=[]
    try:
        for p,(content,g,m) in files.items():
            if snapshot(p)!=before[p]: raise RuntimeError('Concurrent website file change')
            if before[p] and before[p][0]==content: continue
            atomic(p,content,g,m);changed.append(p)
        smoke()
        if run('systemctl','show','-p','MainPID','--value','hollowdeep.service')!=pid: raise RuntimeError('Native game PID changed')
        print('Content Workbench installed; workbook SHA256:',hashlib.sha256(data).hexdigest())
    except BaseException:
        for p in reversed(changed):
            old=before[p]
            if old: atomic(p,*old)
            else: p.unlink(missing_ok=True)
        raise

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('commit');p.add_argument('workbook',type=Path);a=p.parse_args()
    with open('/run/lock/hollowdeep-browser-update','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        install(a.commit,a.workbook)

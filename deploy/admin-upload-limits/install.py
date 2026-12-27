#!/usr/bin/env python3
"""Scoped, reviewed admin upload limit update. No native game changes."""
import argparse,fcntl,os,re,stat,subprocess,tempfile,time
from pathlib import Path
HERE=Path(__file__).resolve().parent;REPO=HERE.parents[1]
VHOST=Path('/etc/nginx/sites-enabled/hollowdeep')
SNIP=Path('/etc/nginx/snippets/hollowdeep-admin-upload-limits.conf')
ANCHOR='include /etc/nginx/snippets/hollowdeep-browser-play.conf;'
INCLUDE='include /etc/nginx/snippets/hollowdeep-admin-upload-limits.conf;'
PATHS=('/admin/content-workbench.php','/admin/release-studio.php')

def run(*args):return subprocess.check_output([str(x) for x in args],text=True).strip()
def patch_config(text):
    if text.count(ANCHOR)!=1 or not re.search(r'\bfastcgi_pass\s+unix:/run/php/php8\.3-fpm\.sock\s*;',text):raise RuntimeError('Unexpected website vhost')
    if INCLUDE in text:
        if text.count(INCLUDE)!=1:raise RuntimeError('Duplicate upload include')
        return text
    if any('location = '+p in text for p in PATHS):raise RuntimeError('Conflicting exact location')
    return text.replace(ANCHOR,ANCHOR+'\n '+INCLUDE)
def snapshot(p):
    if not p.exists() and not p.is_symlink():return None
    s=p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=0 or s.st_mode&0o022:raise RuntimeError('Unsafe config file')
    return p.read_bytes(),s.st_gid,stat.S_IMODE(s.st_mode)
def atomic(p,data,gid,mode):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as stream:
        tmp=Path(stream.name);stream.write(data);stream.flush();os.fsync(stream.fileno())
    try:os.chown(tmp,0,gid);tmp.chmod(mode);tmp.replace(p)
    finally:tmp.unlink(missing_ok=True)
def smoke():
    # No credentials or personal files in the request. A 3 MiB zero body checks that
    # Nginx permits the larger body on the exact route and authentication still denies access.
    with tempfile.NamedTemporaryFile(prefix='hd-upload-smoke-') as f:
        f.write(b'\0'*(3*1024*1024));f.flush()
        for host in ('hollowdeepmud.com','www.hollowdeepmud.com'):
            for path in PATHS:
                for body in ([],['--data-binary','@'+f.name]):
                    code=run('curl','-sS','--max-time','12','--resolve',host+':443:127.0.0.1','-o','/dev/null','-w','%{http_code}',*body,'https://'+host+path)
                    if code!='303':raise RuntimeError('Admin guard/route check failed: '+path+' '+code)
            if run('curl','-sS','--max-time','8','--resolve',host+':443:127.0.0.1','-o','/dev/null','-w','%{http_code} %{redirect_url}','https://'+host+'/')!='302 https://'+host+'/hollowdeep-site/index.php':raise RuntimeError('Homepage redirect health check failed')
            if run('curl','-sS','--max-time','8','--resolve',host+':443:127.0.0.1','-o','/dev/null','-w','%{http_code}','https://'+host+'/hollowdeep-site/index.php')!='200':raise RuntimeError('Homepage health check failed')
def install(commit):
    if os.geteuid()!=0 or '172.233.176.81/' not in run('ip','-o','addr','show'):raise RuntimeError('Authorized HollowDeep host only')
    if run('git','-C',REPO,'rev-parse','HEAD')!=commit or run('git','-C',REPO,'status','--porcelain'):raise RuntimeError('Reviewed clean checkout required')
    p=VHOST.resolve(strict=True)
    if p not in (VHOST,Path('/etc/nginx/sites-available/hollowdeep')):raise RuntimeError('Unexpected website vhost target')
    before={x:snapshot(x) for x in (p,SNIP)}
    if before[p] is None:raise RuntimeError('Website vhost missing')
    expected=(HERE/'admin-upload-limits.conf').read_bytes()
    if before[SNIP] and before[SNIP][0]!=expected:raise RuntimeError('Existing upload snippet differs; review manually')
    files={SNIP:(expected,0,0o644),p:(patch_config(before[p][0].decode()).encode(),before[p][1],before[p][2])}
    pid=run('systemctl','show','-p','MainPID','--value','hollowdeep.service')
    run('nginx','-t')
    backup=Path(tempfile.mkdtemp(prefix='hd-admin-upload-backup-',dir='/root'));backup.chmod(0o700)
    for x,v in before.items():
        if v:(backup/x.name).write_bytes(v[0]);(backup/x.name).chmod(0o600)
    changed=[]
    try:
        for x,v in files.items():
            if snapshot(x)!=before[x]:raise RuntimeError('Config changed during review')
            if before[x] and before[x][0]==v[0]:continue
            atomic(x,*v);changed.append(x)
        run('nginx','-t');run('systemctl','reload','nginx')
        # A graceful reload can briefly leave the old workers accepting requests.
        for attempt in range(6):
            try:smoke();break
            except RuntimeError as exc:
                if attempt==5 or not str(exc).endswith(' 413'):raise
                time.sleep(2)
        if run('systemctl','show','-p','MainPID','--value','hollowdeep.service')!=pid:raise RuntimeError('Native PID changed')
        print('Scoped admin upload routes verified; MUD process unchanged.')
    except BaseException:
        for x in reversed(changed):
            if before[x]:atomic(x,*before[x])
            else:x.unlink(missing_ok=True)
        run('nginx','-t');run('systemctl','reload','nginx');raise
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('commit');a=p.parse_args()
    with open('/run/lock/hollowdeep-browser-update','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);install(a.commit)

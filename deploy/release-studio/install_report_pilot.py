#!/usr/bin/env python3
"""Commission only help.242, after sandbox tests; never edit a live help file during install."""
import grp,json,os,pwd,stat,subprocess,tempfile,time
from pathlib import Path
from report_pilot import TARGET,HELP,WEB,BACKUPS,pin_path
from publish_help import digest,dirfd,regular_bytes,atomic_write
HERE=Path(__file__).resolve().parent;REPO=HERE.parents[1]
CODE=Path('/usr/local/lib/hollowdeep-report-publisher')
SERVICE='hollowdeep-report-publisher.service';TIMER='hollowdeep-report-publisher.timer'
UNIT=Path('/etc/systemd/system')

def run(*args):return subprocess.check_output([str(x) for x in args],text=True,stderr=subprocess.STDOUT).strip()
def native_pid():return run('systemctl','show','-p','MainPID','--value','hollowdeep.service')
def write_new(path,data,mode):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fchmod(f.fileno(),mode);os.fsync(f.fileno())
def install(commit):
    if os.geteuid()!=0 or '172.233.176.81/' not in run('ip','-o','addr','show'):raise RuntimeError('Authorized HollowDeep host only')
    if run('git','-C',REPO,'rev-parse','HEAD')!=commit or run('git','-C',REPO,'status','--porcelain'):raise RuntimeError('Clean exact reviewed checkout required')
    if run('systemctl','show','-p','WorkingDirectory','--value','hollowdeep.service')!=str(HELP.parent) or run('systemctl','show','-p','User','--value','hollowdeep.service')!='hollowdeep':raise RuntimeError('Unexpected native service')
    game=pwd.getpwnam('hollowdeep');gid=grp.getgrnam('www-data').gr_gid;web=pwd.getpwnam('www-data')
    for path in (CODE,BACKUPS.parent,UNIT/SERVICE,UNIT/TIMER):
        if path.exists() or path.is_symlink():raise RuntimeError('Existing pilot installation; operator review required')
    for path in (CODE.parent,BACKUPS.parent.parent,UNIT):
        fd=pin_path(path,{});os.close(fd)
    for name,owners in (('staging',{WEB/'staging':web.pw_uid}),('requests',{WEB/'requests':web.pw_uid}),('results',{})):
        fd=pin_path(WEB/name,owners);os.close(fd)
    # Initial activation is refused if old requests exist; do not execute queued
    # changes that predate this exact operator approval.
    if list((WEB/'requests').glob('*.json')):raise RuntimeError('Existing requests; review before commissioning')
    hf=pin_path(HELP,{HELP.parent:game.pw_uid,HELP:game.pw_uid})
    try:before,s=regular_bytes(hf,TARGET,65536)
    finally:os.close(hf)
    if (s.st_uid,s.st_gid)!=(game.pw_uid,game.pw_gid) or s.st_mode&0o7022 or s.st_nlink!=1:raise RuntimeError('Unsafe live REPORT file')
    pid=native_pid()
    if not pid.isdigit() or int(pid)<1:raise RuntimeError('MUD process is not running')
    # Full disposable native-owner sandbox test is required before installation.
    print(run('/usr/bin/python3','-E','-s','-B',HERE/'test_pilot_systemd.py'),flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name in (SERVICE,TIMER):(Path(tmp)/name).write_bytes((HERE/name).read_bytes())
        print(run('systemd-analyze','verify',Path(tmp)/SERVICE,Path(tmp)/TIMER),flush=True)
    created=[]
    try:
        CODE.mkdir(mode=0o700);BACKUPS.parent.mkdir(mode=0o700);BACKUPS.mkdir(mode=0o700)
        for path in (CODE,BACKUPS.parent,BACKUPS):path.chmod(0o700)
        for name in ('report_pilot.py','worker.py','publish_help.py','validator.py'):
            write_new(CODE/name,(HERE/name).read_bytes(),0o600)
        for name in (SERVICE,TIMER):
            write_new(UNIT/name,(HERE/name).read_bytes(),0o644);created.append(UNIT/name)
        run('systemctl','daemon-reload')
        run('systemctl','start',SERVICE)
        c=json.loads((WEB/'results/catalog.json').read_text())
        if c.get('enabled') is not True or c.get('targets')!={TARGET:digest(before)} or abs(time.time()-c.get('updated_at',0))>60:raise RuntimeError('Pilot catalog missing or scope mismatch')
        if (HELP/TARGET).read_bytes()!=before or native_pid()!=pid or list(BACKUPS.iterdir()):raise RuntimeError('Unexpected live state change during initialization')
        run('systemctl','enable','--now',TIMER)
        if run('systemctl','is-active',TIMER)!='active' or run('systemctl','is-enabled',TIMER)!='enabled':raise RuntimeError('Pilot timer not active')
        print('HD_REPORT_PILOT_ACTIVE: only help.242; original checksum unchanged; native PID unchanged',flush=True)
    except BaseException:
        subprocess.run(['systemctl','disable','--now',TIMER],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(['systemctl','stop',SERVICE],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        rf=dirfd(WEB/'results')
        try:atomic_write(rf,'catalog.json',json.dumps({'enabled':False,'targets':{},'updated_at':int(time.time())}).encode(),0o640,0,gid)
        finally:os.close(rf)
        for p in created:p.unlink(missing_ok=True)
        subprocess.run(['systemctl','daemon-reload'],check=False)
        # Leave private code, backups and receipts for operator inspection.
        raise

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('commit');a=p.parse_args();install(a.commit)

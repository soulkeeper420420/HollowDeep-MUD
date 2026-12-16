#!/usr/bin/env python3
"""Commission backup-only worker after isolated proof; no native release or restore."""
import argparse,fcntl,grp,json,os,pwd,shutil,stat,subprocess
from pathlib import Path
from install import atomic,run,safe_dir
import native_validator as nv
import world_recovery as r
from test_recovery_systemd import proof
HERE=Path(__file__).resolve().parent;REPO=HERE.parents[1]
CODE=Path('/usr/local/lib/hollowdeep-recovery')
UNITS=Path('/etc/systemd/system')
UNIT='hollowdeep-world-recovery.service';TIMER='hollowdeep-world-recovery.timer'
PRIVATE=Path('/var/www/hollowdeep/app/hollowdeep-release-studio')

def install(commit):
    if os.geteuid()!=0 or '172.233.176.81/' not in run('ip','-o','addr','show'):raise RuntimeError('Authorized HollowDeep host only')
    if run('git','-C',REPO,'rev-parse','HEAD')!=commit or run('git','-C',REPO,'status','--porcelain'):raise RuntimeError('Clean reviewed checkout required')
    if run('systemctl','show','-p','User','--value','hollowdeep.service')!='hollowdeep' or run('systemctl','show','-p','WorkingDirectory','--value','hollowdeep.service')!=str(r.WORLD) or run('systemctl','is-active','hollowdeep.service')!='active':raise RuntimeError('Unexpected native service')
    pid=run('systemctl','show','-p','MainPID','--value','hollowdeep.service')
    for p in (CODE.parent,UNITS,PRIVATE):safe_dir(p)
    if any(p.exists() or p.is_symlink() for p in (CODE,r.INBOX,r.STATE,r.VAULT,UNITS/UNIT,UNITS/TIMER)):raise RuntimeError('Existing recovery installation or state requires manual review')
    game=pwd.getpwnam('hollowdeep');web=grp.getgrnam('www-data')
    for p in (r.WORLD/'rooms',r.WORLD/'objmon'):
        s=p.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid!=game.pw_uid or s.st_mode&0o002:raise RuntimeError('Unexpected native directory')
    layout_bytes=(PRIVATE/'native-layout.json').read_bytes();layout=nv.validate_layout(json.loads(layout_bytes))
    r.pin(r.read_json(r.TEST_STATE,'catalog.json'),layout,int(__import__('time').time()))
    proof()
    try:account=pwd.getpwnam('hollowdeep-recovery')
    except KeyError:
        run('useradd','--system','--no-create-home','--shell','/usr/sbin/nologin','--gid','www-data','hollowdeep-recovery')
        account=pwd.getpwnam('hollowdeep-recovery')
    if account.pw_uid==0 or account.pw_gid!=web.gr_gid or account.pw_shell!='/usr/sbin/nologin':raise RuntimeError('Unexpected recovery account')
    made_units=[];made_code=False
    try:
        CODE.mkdir(mode=0o755);made_code=True;CODE.chmod(0o755)
        for n in ('native_validator.py','native_catalog.py','world_sandbox.py','world_recovery.py'):atomic(CODE/n,(HERE/n).read_bytes(),0,0o644)
        atomic(CODE/'native-layout.json',layout_bytes,0,0o644)
        r.INBOX.mkdir(mode=0o770);os.chown(r.INBOX,0,web.gr_gid);r.INBOX.chmod(0o2770)
        r.VAULT.mkdir(mode=0o700);os.chown(r.VAULT,account.pw_uid,web.gr_gid);r.VAULT.chmod(0o700)
        for n in (UNIT,TIMER):atomic(UNITS/n,(HERE/n).read_bytes(),0,0o644);made_units.append(UNITS/n)
        run('systemd-analyze','verify',UNITS/UNIT,UNITS/TIMER)
        run('systemctl','daemon-reload');run('systemctl','start',UNIT)
        cat=r.read_json(r.STATE,'catalog.json')
        if cat.get('schema')!=r.SCHEMA:raise RuntimeError('No recovery worker catalog')
        run('runuser','-u','www-data','--','test','-r',r.STATE/'catalog.json')
        for p in (r.STATE,r.STATE/'catalog.json',CODE,r.VAULT):
            if subprocess.run(['runuser','-u','www-data','--','test','-w',str(p)]).returncode==0:raise RuntimeError('Website can modify protected state or vault')
        if subprocess.run(['runuser','-u','www-data','--','test','-x',str(r.VAULT)]).returncode==0:raise RuntimeError('Website can enter raw backup vault')
        if pid!=run('systemctl','show','-p','MainPID','--value','hollowdeep.service'):raise RuntimeError('MUD PID changed')
        run('systemctl','enable','--now',TIMER)
        if run('systemctl','is-active',TIMER)!='active':raise RuntimeError('Recovery timer did not start')
        print('WORLD_RECOVERY_BACKUP_ONLY_LIVE_OK')
    except BaseException:
        subprocess.run(['systemctl','disable','--now',TIMER],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(['systemctl','stop',UNIT],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for p in made_units:p.unlink(missing_ok=True)
        if made_code:shutil.rmtree(CODE)
        run('systemctl','daemon-reload')
        # No automatic deletion of private state or backup vault.
        raise
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('commit');a=p.parse_args()
    with open('/run/lock/hollowdeep-browser-update','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);install(a.commit)

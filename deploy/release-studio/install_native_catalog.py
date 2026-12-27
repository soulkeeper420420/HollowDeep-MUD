#!/usr/bin/env python3
"""Commission the optional, separately approved read-only catalog service."""
import argparse,fcntl,grp,json,os,pwd,shutil,stat,subprocess,tempfile
from pathlib import Path
from install import run,safe_dir,atomic
from native_catalog import load,LIVE_CATALOG
from native_validator import validate_layout
HERE=Path(__file__).resolve().parent;REPO=HERE.parents[1]
CODE=Path('/usr/local/lib/hollowdeep-native-catalog')
UNITS=Path('/etc/systemd/system')
UNIT='hollowdeep-native-catalog.service';TIMER='hollowdeep-native-catalog.timer'
WORLD=Path('/srv/hollowdeep/world')
PRIVATE=Path('/var/www/hollowdeep/app/hollowdeep-release-studio')
def active(unit):
    return subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0
def install(commit):
    if os.geteuid()!=0:raise RuntimeError('Authorized root installer only')
    if run('git','-C',REPO,'rev-parse','HEAD')!=commit or run('git','-C',REPO,'status','--porcelain'):
        raise RuntimeError('Clean reviewed checkout required')
    if run('systemctl','show','-p','User','--value','hollowdeep.service')!='hollowdeep' or run('systemctl','show','-p','WorkingDirectory','--value','hollowdeep.service')!=str(WORLD) or not active('hollowdeep.service'):
        raise RuntimeError('Unexpected native service')
    safe_dir(CODE.parent);safe_dir(UNITS);safe_dir(PRIVATE)
    game=pwd.getpwnam('hollowdeep');web=grp.getgrnam('www-data')
    for path in (WORLD/'rooms',WORLD/'objmon'):
        s=path.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid!=game.pw_uid or s.st_mode&0o002:raise RuntimeError('Unexpected native data directory')
    if any(p.exists() or p.is_symlink() for p in (CODE,LIVE_CATALOG.parent,UNITS/UNIT,UNITS/TIMER)):
        raise RuntimeError('Existing catalog install or state; manual review required')
    layout_bytes=(PRIVATE/'native-layout.json').read_bytes()
    layout=validate_layout(json.loads(layout_bytes))
    if (PRIVATE/'native_catalog.py').read_bytes()!=(HERE/'native_catalog.py').read_bytes() or (PRIVATE/'native_validator.py').read_bytes()!=(HERE/'native_validator.py').read_bytes():
        raise RuntimeError('Install the matching website validator before catalog commissioning')
    pid=run('systemctl','show','-p','MainPID','--value','hollowdeep.service')
    # The test itself mounts only disposable data at the service input locations.
    subprocess.run(['/usr/bin/python3','-B',str(HERE/'test_catalog_systemd.py')],check=True,timeout=120)
    made_code=False;made_units=[]
    try:
        CODE.mkdir(mode=0o755);made_code=True
        for name in ('native_catalog.py','native_validator.py'):atomic(CODE/name,(HERE/name).read_bytes(),0,0o644)
        atomic(CODE/'native-layout.json',layout_bytes,0,0o644)
        for name in (UNIT,TIMER):
            atomic(UNITS/name,(HERE/name).read_bytes(),0,0o644);made_units.append(UNITS/name)
        run('systemd-analyze','verify',UNITS/UNIT,UNITS/TIMER)
        run('systemctl','daemon-reload');run('systemctl','start',UNIT)
        doc=load(LIVE_CATALOG,layout)
        if doc is None:raise RuntimeError('No fresh private catalog')
        if LIVE_CATALOG.stat().st_uid!=game.pw_uid or LIVE_CATALOG.stat().st_gid!=web.gr_gid or stat.S_IMODE(LIVE_CATALOG.stat().st_mode)!=0o640:
            raise RuntimeError('Snapshot ownership or mode unexpected')
        run('runuser','-u','www-data','--','test','-r',LIVE_CATALOG)
        for path in (LIVE_CATALOG,LIVE_CATALOG.parent,CODE):
            if subprocess.run(['runuser','-u','www-data','--','test','-w',str(path)]).returncode==0:
                raise RuntimeError('Website has write access to catalog or code')
        if pid!=run('systemctl','show','-p','MainPID','--value','hollowdeep.service'):
            raise RuntimeError('Native PID changed')
        run('systemctl','enable','--now',TIMER)
        if not active(TIMER):raise RuntimeError('Timer did not start')
        print('NATIVE_ID_CATALOG_LIVE_OK '+', '.join(k+'='+str(len(v)) for k,v in doc['ids'].items()))
    except BaseException:
        subprocess.run(['systemctl','disable','--now',TIMER],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(['systemctl','stop',UNIT],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for p in made_units:p.unlink(missing_ok=True)
        if made_code:shutil.rmtree(CODE)
        # Preserve private snapshot state for review instead of silently deleting it.
        run('systemctl','daemon-reload')
        raise
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('commit');a=p.parse_args()
    with open('/run/lock/hollowdeep-browser-update','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);install(a.commit)

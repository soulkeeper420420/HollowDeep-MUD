#!/usr/bin/env python3
"""Commission separately approved test-only service; never operate the live game."""
import argparse,fcntl,grp,hashlib,json,os,pwd,shutil,stat,subprocess,tempfile
from pathlib import Path
from install import run,safe_dir,atomic
from native_validator import validate_layout
import native_catalog as nc
HERE=Path(__file__).resolve().parent;REPO=HERE.parents[1]
CODE=Path('/usr/local/lib/hollowdeep-worldtest');INBOX=Path('/var/lib/hollowdeep-worldtest-inbox');STATE=Path('/var/lib/hollowdeep-worldtest')
UNITS=Path('/etc/systemd/system');UNIT='hollowdeep-worldtest.service';TIMER='hollowdeep-worldtest.timer';ACCOUNT='hollowdeep-worldtest'
ARCHIVE_MEMBER='hollowdeep-server-kit/Mordor_3.00.tar.gz'
ARCHIVE_SHA='05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0'
PRIVATE=Path('/var/www/hollowdeep/app/hollowdeep-release-studio')
def digest(data):return hashlib.sha256(data).hexdigest()
def prepare(commit):
    """Build trusted public source with real production paths masked and no credentials."""
    tmp=tempfile.TemporaryDirectory(prefix='hd-worldtest-build-')
    try:
        stage=Path(tmp.name)
        shutil.copytree(REPO/'engine',stage/'engine')
        bundle=REPO/'private/workshop-files/hollowdeep-server-kit.tar.gz'
        raw=subprocess.check_output(['tar','-xOf',str(bundle),ARCHIVE_MEMBER],timeout=30)
        if digest(raw)!=ARCHIVE_SHA:raise RuntimeError('Public original distribution pin differs')
        (stage/'archive.tar.gz').write_bytes(raw)
        for n in ('build_world_probe.py','world_load_probe.c','native_layout.c','native_layout.py','native_catalog.py','native_validator.py','world_sandbox.py','test_world_sandbox.py','test_native_validator.py'):
            shutil.copyfile(HERE/n,stage/n)
        nobody=pwd.getpwnam('nobody')
        for p in [stage,*stage.rglob('*')]:
            if p.is_symlink():raise RuntimeError('Unexpected source symlink')
            os.chown(p,nobody.pw_uid,nobody.pw_gid)
        installed=validate_layout(json.loads((PRIVATE/'native-layout.json').read_text()))
        room_max=installed['room_max']
        if room_max not in (9000,16000):raise RuntimeError('Unreviewed installed room limit')
        # No live data, SSH keys, network, or website session inside the compiler.
        script="""set -eu
mount -t tmpfs -o mode=000 tmpfs /srv/hollowdeep
mount -t tmpfs -o mode=000 tmpfs /var/www/hollowdeep
cd "$1"
runuser -u nobody -- env -i PATH=/usr/bin:/bin TMPDIR="$1" ROOM_MAX="$2" sh -c 'set -eu; python3 -B build_world_probe.py --engine engine --archive archive.tar.gz --build-dir . --room-max "$ROOM_MAX"; gcc -m32 -I world/src_3.00 native_layout.c -o layout-probe; ./layout-probe > native-layout.json; python3 -B test_world_sandbox.py --probe world-load-probe --layout native-layout.json'
"""
        with open(stage/'build.log','wb') as log:
            subprocess.run(['unshare','--mount','--net','--fork','--propagation','private','/bin/sh','-c',script,'build',str(stage),str(room_max)],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=240)
        layout=validate_layout(json.loads((stage/'native-layout.json').read_text()))
        if nc.layout_fingerprint(layout)!=nc.layout_fingerprint(installed):raise RuntimeError('Test engine ABI differs from installed validator')
        probe=stage/'world-load-probe'
        if probe.is_symlink() or not probe.is_file() or probe.read_bytes()[:5]!=b'\x7fELF\x01':raise RuntimeError('Invalid built ELF32 probe')
        subprocess.run(['/usr/bin/python3','-B',str(HERE/'test_worldtest_systemd.py'),'--probe',str(probe),'--layout',str(stage/'native-layout.json')],check=True,timeout=110)
        return probe.read_bytes(),(stage/'native-layout.json').read_bytes(),{'engine_commit':commit,'probe_sha256':digest(probe.read_bytes()),'layout_sha256':nc.layout_fingerprint(layout)}
    finally:tmp.cleanup()
def install(commit):
    if os.geteuid()!=0 or '172.233.176.81/' not in run('ip','-o','addr','show'):raise RuntimeError('Authorized HollowDeep host only')
    if run('git','-C',REPO,'rev-parse','HEAD')!=commit or run('git','-C',REPO,'status','--porcelain'):raise RuntimeError('Use clean reviewed checkout')
    for path in (CODE.parent,INBOX.parent,UNITS,PRIVATE):safe_dir(path)
    if any(p.exists() or p.is_symlink() for p in (CODE,INBOX,STATE,UNITS/UNIT,UNITS/TIMER)):raise RuntimeError('Existing test installation; manual review required')
    try:pwd.getpwnam(ACCOUNT)
    except KeyError:pass
    else:raise RuntimeError('Existing test service account')
    pid=run('systemctl','show','-p','MainPID','--value','hollowdeep.service')
    if pid=='0':raise RuntimeError('Native service unavailable')
    binary,layout,config=prepare(commit)
    gid=grp.getgrnam('www-data').gr_gid
    created_units=[];made_code=False;made_account=False;made_inbox=False
    try:
        run('useradd','--system','--no-create-home','--home-dir','/nonexistent','--shell','/usr/sbin/nologin','--gid','www-data',ACCOUNT);made_account=True
        CODE.mkdir(mode=0o755);made_code=True;CODE.chmod(0o755)
        for n in ('native_catalog.py','native_validator.py','world_sandbox.py'):atomic(CODE/n,(HERE/n).read_bytes(),0,0o644)
        atomic(CODE/'world-load-probe',binary,0,0o755);atomic(CODE/'native-layout.json',layout,0,0o644);atomic(CODE/'probe.json',json.dumps(config).encode(),0,0o644)
        INBOX.mkdir(mode=0o770);made_inbox=True;os.chown(INBOX,0,gid);INBOX.chmod(0o2770)
        for n in (UNIT,TIMER):atomic(UNITS/n,(HERE/n).read_bytes(),0,0o644);created_units.append(UNITS/n)
        run('systemd-analyze','verify',UNITS/UNIT,UNITS/TIMER)
        run('systemctl','daemon-reload');run('systemctl','start',UNIT)
        catalog=STATE/'catalog.json';doc=json.loads(catalog.read_text())
        if doc.get('probe_sha256')!=config['probe_sha256'] or doc.get('layout_sha256')!=config['layout_sha256']:raise RuntimeError('Worker heartbeat mismatch')
        uid=pwd.getpwnam(ACCOUNT).pw_uid
        if catalog.stat().st_uid!=uid or catalog.stat().st_gid!=gid or stat.S_IMODE(catalog.stat().st_mode)!=0o640:raise RuntimeError('Unexpected receipt ownership')
        run('runuser','-u','www-data','--','test','-r',catalog)
        if any(subprocess.run(['runuser','-u','www-data','--','test','-w',str(p)]).returncode==0 for p in (catalog,STATE,CODE)):raise RuntimeError('Web worker can write protected receipts/code')
        if pid!=run('systemctl','show','-p','MainPID','--value','hollowdeep.service'):raise RuntimeError('Native PID changed')
        run('systemctl','enable','--now',TIMER);run('systemctl','is-active',TIMER)
        print('WORLD_TEST_SERVICE_LIVE_OK')
    except BaseException:
        subprocess.run(['systemctl','disable','--now',TIMER],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(['systemctl','stop',UNIT],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for p in created_units:p.unlink(missing_ok=True)
        if made_code:shutil.rmtree(CODE)
        if made_inbox and not list(INBOX.iterdir()):INBOX.rmdir()
        # Preserve any private result data for operator review; never auto-delete queued artifacts.
        if made_account and not STATE.exists():run('userdel',ACCOUNT)
        run('systemctl','daemon-reload')
        raise
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('commit');a=p.parse_args()
    with open('/run/lock/hollowdeep-browser-update','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);install(a.commit)

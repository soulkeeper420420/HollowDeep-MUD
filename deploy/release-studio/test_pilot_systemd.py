#!/usr/bin/env python3
"""Optional on-host sandbox test. Only disposable files under /var/lib are written."""
import errno, json, os, pwd, shutil, stat, subprocess, sys, tempfile, uuid
from pathlib import Path
from publish_help import digest,rollback_id
from worker import now
HERE=Path(__file__).resolve().parent

def run_fixture():
    if os.geteuid()!=0:raise RuntimeError('Requires root and systemd on the authorized test host')
    if '172.233.176.81/' not in subprocess.check_output(['ip','-o','addr','show'],text=True):raise RuntimeError('HollowDeep test host only')
    game=pwd.getpwnam('hollowdeep')
    with tempfile.TemporaryDirectory(prefix='hd-report-pilot-fixture-',dir='/var/lib') as td:
        root=Path(td);root.chmod(0o755)
        for n in ('world','world/help','staging','requests','results','backups'):(root/n).mkdir()
        for p in (root/'world',root/'world/help'):os.chown(p,game.pw_uid,game.pw_gid);p.chmod(0o750)
        (root/'backups').chmod(0o700)
        live=root/'world/help/help.242';other=root/'world/help/help.1';protected=root/'world/unrelated.txt'
        for p,data in ((live,b'Old REPORT help\n'),(other,b'Other help\n'),(protected,b'Unrelated world data\n')):
            p.write_bytes(data);os.chown(p,game.pw_uid,game.pw_gid);p.chmod(0o644)
        for name in ('publish_help.py','worker.py','validator.py','report_pilot.py'):shutil.copyfile(HERE/name,root/name)
        runner=root/'fixture_runner.py'
        runner.write_text("""import errno,os,pwd,socket
from pathlib import Path
from report_pilot import pin_path,TARGET
from worker import run
p=Path(__file__).resolve().parent;g=pwd.getpwnam('hollowdeep')
try:
    fd=os.open(p/'world/unrelated.txt',os.O_WRONLY|os.O_APPEND)
except OSError as e:
    if e.errno not in (errno.EROFS,errno.EACCES,errno.EPERM):raise
else:
    os.close(fd);raise RuntimeError('Sandbox permits unrelated native writes')
try:
    s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
except OSError:pass
else:
    s.close();raise RuntimeError('Sandbox permits network sockets')
fds=[]
def pin(name,owners={},private=False):
    fd=pin_path(p/name,owners,private);fds.append(fd);return fd
try:
    h=pin('world/help',{p/'world':g.pw_uid,p/'world/help':g.pw_uid})
    c={'enabled':True,'allowlist':[TARGET],'help_directory':h,'staging_directory':pin('staging'),'requests_directory':pin('requests'),'results_directory':pin('results'),'backup_directory':pin('backups',private=True),'live_owner':(g.pw_uid,g.pw_gid)}
    run(c)
finally:
    for fd in fds:os.close(fd)
""")
        props=[]
        for line in (HERE/'hollowdeep-report-publisher.service').read_text().splitlines():
            if '=' not in line or line.startswith(('Description=','After=','Condition','ExecStart=','Type=')):continue
            if line.startswith('ReadWritePaths='):line=f'ReadWritePaths={root}/world/help {root}/results {root}/backups'
            if line.startswith('ReadOnlyPaths='):line=f'ReadOnlyPaths={root}/staging {root}/requests'
            props.append('--property='+line)
        def execute():
            subprocess.run(['systemd-run','--unit=hd-report-test-'+uuid.uuid4().hex[:12],'--wait','--pipe','--collect','--property=Type=oneshot',*props,'/usr/bin/python3','-E','-s','-B',str(runner)],check=True,timeout=70)
        def queue(q):
            (root/'requests'/(q['id']+'.json')).write_text(json.dumps({**q,'requested':now(),'note':'isolated service test'}))
        ident='1'*32;bad='2'*32
        for i in (ident,bad):
            (root/'staging'/i).mkdir();(root/'staging'/i/'payload').write_bytes(b'New REPORT help\n')
        q={'id':ident,'action':'publish','target':'help.242','sha256':digest(b'New REPORT help\n'),'expected_sha256':digest(live.read_bytes())}
        queue(q);queue({**q,'id':bad,'target':'help.1','expected_sha256':digest(other.read_bytes())})
        execute()
        result=json.loads((root/'results'/(ident+'.json')).read_text())
        if result['status']!='published' or not result['backup_verified'] or live.read_bytes()!=b'New REPORT help\n' or other.read_bytes()!=b'Other help\n':raise RuntimeError('Sandbox publication failed')
        if json.loads((root/'results'/(bad+'.json')).read_text())['status']!='rejected':raise RuntimeError('Out-of-scope request not rejected')
        catalog=json.loads((root/'results/catalog.json').read_text())
        if catalog['targets']!={'help.242':q['sha256']}:raise RuntimeError('Unexpected target catalog')
        rb=rollback_id(ident)
        queue({'id':rb,'action':'rollback','release_id':ident,'target':'help.242','sha256':q['expected_sha256'],'expected_sha256':q['sha256']})
        execute()
        result=json.loads((root/'results'/(rb+'.json')).read_text())
        if result['status']!='rolled-back' or not result['backup_verified'] or live.read_bytes()!=b'Old REPORT help\n' or protected.read_bytes()!=b'Unrelated world data\n':raise RuntimeError('Sandbox rollback failed')
        if (root/'backups'/result['backup']).read_bytes()!=b'New REPORT help\n' or live.stat().st_uid!=game.pw_uid:raise RuntimeError('Recovery backup or native ownership mismatch')
        print('REPORT_PILOT_SANDBOX_OK: publish, verified backup, rollback, allowlist, read-only sibling, network restriction')
if __name__=='__main__':run_fixture()

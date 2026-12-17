"""Isolated mount proof; production paths are replaced with empty synthetic fixtures."""
import os,pwd,grp,shutil,subprocess,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent

def proof():
    if os.geteuid()!=0:raise RuntimeError('Root-only systemd fixture proof')
    account=pwd.getpwnam('nobody');group=grp.getgrnam('nogroup')
    with tempfile.TemporaryDirectory(prefix='hd-recovery-proof-',dir='/var/lib') as d, tempfile.TemporaryDirectory(prefix='hd-recovery-code-',dir='/usr/local/lib') as c:
        base=Path(d);base.chmod(0o755);code=Path(c);code.chmod(0o755)
        for n in ('rooms','objmon','inbox','test-inbox','test-state','state','vault'):
            p=base/n;p.mkdir();os.chown(p,account.pw_uid,group.gr_gid);p.chmod(0o700)
        for n in ('rooms','objmon','inbox','test-inbox','test-state'):
            p=base/n/'sentinel';p.write_bytes(b'synthetic only');os.chown(p,account.pw_uid,group.gr_gid);p.chmod(0o600)
        for n in ('native_catalog.py','native_layout.py','native_layout.c','native_validator.py','world_sandbox.py','world_recovery.py','test_native_validator.py','test_world_sandbox.py','test_world_recovery.py'):
            shutil.copyfile(HERE/n,code/n);(code/n).chmod(0o644)
        script=code/'proof.py'
        script.write_text("""import os,sys,socket,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
base=Path(sys.argv[1])
for p in ('/srv/hollowdeep/world/rooms','/srv/hollowdeep/world/objmon',str(base/'inbox'),str(base/'test-inbox'),str(base/'test-state')):
    assert (Path(p)/'sentinel').read_bytes()==b'synthetic only'
    try:
        fd=os.open(Path(p)/'sentinel',os.O_WRONLY);os.close(fd);raise AssertionError('Read-only mount writable')
    except OSError:pass
for p in ('/srv/hollowdeep/world/player','/var/www/hollowdeep','/var/lib/hollowdeep-worldtest'):
    assert not os.access(p,os.R_OK),'Unapproved production access'
try:
    s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);s.close();raise AssertionError('Socket creation permitted')
except OSError:pass
for n in ('state','vault'):
    (base/n/'writable').write_bytes(b'synthetic')
import test_world_recovery
result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromModule(test_world_recovery))
assert result.wasSuccessful()
""");script.chmod(0o644)
        skip=('Type=','User=','Group=','SupplementaryGroups=','ExecStart=','StateDirectory=','StateDirectoryMode=','BindReadOnlyPaths=','BindPaths=','ReadWritePaths=')
        props=[]
        for line in (HERE/'hollowdeep-world-recovery.service').read_text().splitlines():
            if not line or line.startswith(('[','#','Description=','Condition')) or line.startswith(skip):continue
            props.extend(['-p',line])
        for n in ('rooms','objmon'):
            props.extend(['-p',f'BindReadOnlyPaths={base/n}:/srv/hollowdeep/world/{n}'])
        for n in ('inbox','test-inbox','test-state'):
            props.extend(['-p',f'BindReadOnlyPaths={base/n}'])
        for n in ('state','vault'):
            props.extend(['-p',f'BindPaths={base/n}','-p',f'ReadWritePaths={base/n}'])
        subprocess.run(['systemd-run','--wait','--pipe','--collect','--unit='+base.name,'-p','User=nobody','-p','Group=nogroup',*props,'/usr/bin/python3','-I','-B',str(script),str(base)],check=True,timeout=110)
        for n in ('rooms','objmon','inbox','test-inbox','test-state'):
            assert (base/n/'sentinel').read_bytes()==b'synthetic only'
        print('WORLD_RECOVERY_SYSTEMD_PROOF_OK')
if __name__=='__main__':proof()

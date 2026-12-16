"""Root-only disposable Linux systemd sandbox proof. No production paths are read or written."""
import grp, json, os, pathlib, pwd, shutil, subprocess, tempfile
import test_native_validator as f
from world_baseline import check
HERE=pathlib.Path(__file__).resolve().parent

def main():
    if os.geteuid()!=0:raise SystemExit('Run only on an approved disposable systemd test host as root.')
    uid=pwd.getpwnam('nobody').pw_uid;gid=grp.getgrnam('nogroup').gr_gid
    # PrivateTmp masks /tmp and /var/tmp, so fixtures live in a unique root-created /var/lib directory.
    with tempfile.TemporaryDirectory(prefix='hd-preview-proof-',dir='/var/lib') as tmp:
        base=pathlib.Path(tmp);base.chmod(0o755)
        for n in ('rooms','objmon','output','code'):
            (base/n).mkdir(mode=0o755);(base/n).chmod(0o755)
        os.chown(base/'output',uid,gid);(base/'output').chmod(0o700)
        (base/'rooms'/'r00003').write_bytes(f.room(3))
        (base/'objmon'/'m00').write_bytes(bytes(1184)+f.entity('monster',type=f.LAYOUT['monster_type'],level=1,hpcur=20,hpmax=20)+bytes(1184*98))
        (base/'objmon'/'o00').write_bytes(bytes(352*100))
        for p in ('native_catalog.py','native_validator.py','world_baseline.py'):shutil.copyfile(HERE/p,base/'code'/p)
        (base/'code'/'native-layout.json').write_text(json.dumps(f.fixture_layout()))
        for p in base.rglob('*'):
            if p.is_file():p.chmod(0o644)
        # Verify the sandbox *before* invoking the scanner. All three paths are synthetic
        # except production path names, which are masked in the service namespace.
        script=base/'code'/'probe.py'
        script.write_text("""import os,sys,subprocess
from pathlib import Path
for p in ('/srv/hollowdeep/world/players','/srv/hollowdeep/world/src_3.00','/var/www/hollowdeep'):
    assert not os.access(p,os.R_OK), 'Unexpected read access'
for p in ('/srv/hollowdeep/world/rooms/r00003','/srv/hollowdeep/world/objmon/m00'):
    try: fd=os.open(p,os.O_WRONLY);os.close(fd);raise AssertionError('Write permitted')
    except OSError:pass
subprocess.run([sys.executable,'-I','-B',str(Path(__file__).with_name('world_baseline.py')),'--rooms','/srv/hollowdeep/world/rooms','--objmon','/srv/hollowdeep/world/objmon','--layout',str(Path(__file__).with_name('native-layout.json')),'--output',sys.argv[1]],check=True)
""");script.chmod(0o644)
        unit=HERE/'hollowdeep-world-preview.service'
        # Mirror the reviewed production properties, substituting only the test input/output identity.
        props=[]
        skip=('Type=','User=','Group=','SupplementaryGroups=','ExecStart=','BindReadOnlyPaths=','StateDirectory=','StateDirectoryMode=')
        for line in unit.read_text().splitlines():
            if line.startswith('[') or not line or line.startswith('#') or line.startswith(('Description=','Condition')) or line.startswith(skip):continue
            props.extend(['-p',line])
        cmd=['systemd-run','--wait','--pipe','--collect','--unit='+base.name,'-p','User=nobody','-p','Group=nogroup','-p',f'ReadWritePaths={base}/output','-p',f'BindReadOnlyPaths={base}/rooms:/srv/hollowdeep/world/rooms','-p',f'BindReadOnlyPaths={base}/objmon:/srv/hollowdeep/world/objmon',*props,'/usr/bin/python3','-I','-B',str(script),str(base/'output'/'baseline.json')]
        subprocess.run(cmd,check=True,timeout=90)
        doc=check(json.loads((base/'output'/'baseline.json').read_text()),f.fixture_layout())
        assert set(doc['records']['rooms'])=={'3'} and set(doc['records']['monsters'])=={'1'} and not doc['records']['items'];assert doc['records']['monsters']['1']['level']==1
        print('WORLD_PREVIEW_SYSTEMD_SANDBOX_OK')
if __name__=='__main__':main()

"""Disposable systemd proof of queue, result permissions, and actual native load."""
import argparse,hashlib,json,os,pwd,grp,shutil,subprocess,tempfile,time
from pathlib import Path
import test_native_validator as f
from test_world_sandbox import fixtures,q,make_job
import native_catalog as nc
from world_sandbox import RECEIPT
HERE=Path(__file__).resolve().parent
def proof(probe,layout_path):
    if os.geteuid()!=0:raise RuntimeError('Root-only systemd fixture test')
    uid=pwd.getpwnam('nobody').pw_uid;gid=grp.getgrnam('nogroup').gr_gid
    layout=json.loads(layout_path.read_text())
    with tempfile.TemporaryDirectory(prefix='hd-worldtest-proof-',dir='/var/lib') as d, tempfile.TemporaryDirectory(prefix='hd-worldtest-code-',dir='/usr/local/lib') as c:
        base=Path(d);base.chmod(0o755);code=Path(c);code.chmod(0o755)
        inbox=base/'inbox';inbox.mkdir();state=base/'state';state.mkdir();os.chown(state,uid,gid);state.chmod(0o700)
        data=f.pack(fixtures(layout));req=q(data);make_job(inbox,req,data)
        for path in (inbox,inbox/req['id']):os.chown(path,0,gid);path.chmod(0o750)
        inbox.chmod(0o770)
        for path in (inbox/req['id']).iterdir():os.chown(path,0,gid);path.chmod(0o640)
        for n in ('native_catalog.py','native_validator.py','world_sandbox.py'):shutil.copyfile(HERE/n,code/n);(code/n).chmod(0o644)
        shutil.copyfile(probe,code/'world-load-probe');(code/'world-load-probe').chmod(0o755)
        shutil.copyfile(layout_path,code/'native-layout.json');(code/'native-layout.json').chmod(0o644)
        config={'engine_commit':'1'*40,'probe_sha256':hashlib.sha256(probe.read_bytes()).hexdigest(),'layout_sha256':nc.layout_fingerprint(layout)}
        (code/'probe.json').write_text(json.dumps(config));(code/'probe.json').chmod(0o644)
        script=code/'proof.py';script.write_text("""import os,sys,ctypes,socket
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import world_sandbox as w
for p in ('/srv/hollowdeep/world','/var/www/hollowdeep','/var/lib/hollowdeep-native-catalog','/var/lib/hollowdeep-world-preview'):
    assert not os.access(p,os.R_OK),'Unexpected production access'
inbox=Path(sys.argv[1]);state=Path(sys.argv[2])
try:
    f=os.open(inbox/'forbidden-write',os.O_CREAT|os.O_WRONLY,0o600);os.close(f);raise AssertionError('Inbox write permitted')
except OSError:pass
try:
    s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);s.close();raise AssertionError('Socket creation permitted')
except OSError:pass
assert ctypes.CDLL(None).prctl(4,0,0,0,0)==0
w.run(inbox,state,Path(__file__).parent)
""");script.chmod(0o644)
        props=[];skip=('Type=','User=','Group=','ExecStart=','StateDirectory=','StateDirectoryMode=','BindReadOnlyPaths=','BindPaths=')
        for line in (HERE/'hollowdeep-worldtest.service').read_text().splitlines():
            if not line or line.startswith(('[','#','Description=','Condition')) or line.startswith(skip):continue
            props.extend(['-p',line])
        cmd=['systemd-run','--wait','--pipe','--collect','--unit='+base.name,'-p','User=nobody','-p','Group=nogroup','-p',f'BindReadOnlyPaths={inbox}','-p',f'BindPaths={state}','-p',f'ReadWritePaths={state}',*props,'/usr/bin/python3','-I','-B',str(script),str(inbox),str(state)]
        subprocess.run(cmd,check=True,timeout=90)
        doc=json.loads((state/(req['id']+'.json')).read_text())
        assert doc['schema']==RECEIPT and doc['status']=='passed' and doc['passed']==doc['required']==3 and doc['sha256']==req['sha256'] and doc['publication_class']=='review-only',doc
        assert (inbox/req['id']/'payload').read_bytes()==data and not (inbox/'forbidden-write').exists()
        print('WORLD_TEST_SYSTEMD_PROOF_OK')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--probe',required=True,type=Path);p.add_argument('--layout',required=True,type=Path);a=p.parse_args();proof(a.probe.resolve(),a.layout.resolve())

#!/usr/bin/env python3
"""Run bounded, advisory native loader checks in a private synthetic record tree."""
import argparse, ctypes, hashlib, io, json, os, re, stat, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_catalog as nc
import native_validator as nv
HERE=Path(__file__).resolve().parent
INBOX=Path('/var/lib/hollowdeep-worldtest-inbox')
STATE=Path('/var/lib/hollowdeep-worldtest')
KINDS=('native-room','native-monsters','native-items','native-bundle')
SCHEMA='hollowdeep-world-test-v1'; RECEIPT='hollowdeep-world-test-receipt-v1'
MAX_JOBS=32; MAX_CHECKS=128; REQUEST_TTL=900; MAX_SECONDS=45
def ident(s,n):return isinstance(s,str) and re.fullmatch('[0-9a-f]{'+str(n)+'}',s) is not None
def read_safe(fd,name,limit):
    def bounded(f):
        size=os.fstat(f).st_size
        if not 1<=size<=limit:raise ValueError('Request file grew outside its limit')
        return nc.pread(f,size,0)
    data,_=nc.read_record(fd,name,bounded,1,limit)
    if data is None:raise ValueError('Invalid request file size')
    return data
def request(inbox,job,now):
    if not ident(job,32):raise ValueError('Invalid job ID')
    parent=nc.open_dir(inbox)
    try:
        d=os.open(job,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=parent)
        try:
            q=json.loads(read_safe(d,'request.json',4096),object_pairs_hook=nv.unique)
            if set(q)!={'schema','id','kind','target','sha256','bytes','submitted'} or q['schema']!=SCHEMA or q['id']!=job or q['kind'] not in KINDS or not ident(q['sha256'],64) or not isinstance(q['target'],str) or len(q['target'])>20 or type(q['bytes']) is not int or not 1<=q['bytes']<=nv.MAX or type(q['submitted']) is not int or not now-REQUEST_TTL<=q['submitted']<=now+30:
                raise ValueError('Invalid or expired test request')
            data=read_safe(d,'payload',nv.MAX)
            if len(data)!=q['bytes'] or hashlib.sha256(data).hexdigest()!=q['sha256']:raise ValueError('Staged test checksum mismatch')
            return q,data
        finally:os.close(d)
    finally:os.close(parent)
def prepare(data,kind,target,layout,world):
    """Validate again; write only permitted native paths in the fresh disposable world."""
    review=nv.validate(data,kind,target,layout)
    if not review['valid']:raise ValueError('Native validation failed before engine load')
    entries=[]
    if kind=='native-bundle':
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for e in z.infolist():
                if e.filename!='world-review.json':entries.append((e.filename,z.read(e)))
    else:entries=[(('rooms/' if kind=='native-room' else 'objmon/')+target,data)]
    if not entries:raise ValueError('Planning JSON is not loadable native content')
    checks=[];empty=0
    for path,raw in entries:
        if not nv.PATH_RE.fullmatch(path) or path=='world-review.json':raise ValueError('Unexpected native path')
        if path.startswith('rooms/'):checks.append(('r',int(path[-5:])))
        else:
            typ=path[-3];record='monster' if typ=='m' else 'item'
            n=int(path[-2:]);width=nv.SIZES[record];offset=layout[record]['name'][0]
            group=[(typ,n*100+i) for i in range(100) if raw[i*width+offset]!=0]
            if not group:empty+=1
            checks.extend(group)
    if not checks:raise ValueError('No occupied native records to load')
    if len(checks)>MAX_CHECKS:raise ValueError('More than 128 loadable records; split the package before testing')
    for d in ('rooms','objmon','log'):(world/d).mkdir(mode=0o700)
    for path,raw in entries:
        with (world/path).open('xb') as f:f.write(raw)
    return sorted(checks),empty,review['warning_count']

def execute(probe,world,kind,number,timeout):
    # Do not retain native stdout/stderr or candidate text in receipts.
    with tempfile.TemporaryFile() as out:
        try:
            p=subprocess.run([str(probe),kind,str(number)],cwd=world,env={'PATH':'/usr/bin:/bin','LANG':'C'},stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.DEVNULL,timeout=timeout,check=False)
            out.seek(0);marker=out.read(256)
            if p.returncode==0 and marker==b'HD_WORLD_LOAD_OK\n':return 'passed'
            if p.returncode==77:return 'confinement unavailable'
            return 'native loader failed'
        except subprocess.TimeoutExpired:return 'native loader timed out'
def check(data,q,layout,probe,runner=execute):
    with tempfile.TemporaryDirectory(prefix='hd-native-test-') as tmp:
        world=Path(tmp)/'world';world.mkdir(mode=0o700)
        required,empty,warnings=prepare(data,q['kind'],q['target'],layout,world)
        end=time.monotonic()+MAX_SECONDS;rows=[]
        for typ,n in required:
            left=end-time.monotonic()
            if left<=0:break
            status=runner(probe,world,typ,n,min(left,2))
            rows.append({'kind':typ,'id':n,'status':status})
            if status=='confinement unavailable':break
        passed=sum(r['status']=='passed' for r in rows)
        return {'status':'passed' if passed==len(required) else 'failed',
                'required':len(required),'attempted':len(rows),'passed':passed,
                'empty_tables':empty,'validation_warnings':warnings,'checks':rows}

def atomic(state,name,doc):
    with tempfile.NamedTemporaryFile(dir=state,delete=False) as f:
        p=Path(f.name);f.write(json.dumps(doc,separators=(',',':')).encode());f.flush();os.fsync(f.fileno())
    try:p.chmod(0o640);p.replace(state/name)
    finally:p.unlink(missing_ok=True)
def fixed_inputs(code):
    layout=nv.validate_layout(json.loads((code/'native-layout.json').read_text()))
    config=json.loads((code/'probe.json').read_text())
    probe=code/'world-load-probe'
    if set(config)!={'engine_commit','probe_sha256','layout_sha256'} or not ident(config['engine_commit'],40) or not ident(config['probe_sha256'],64) or config['layout_sha256']!=nc.layout_fingerprint(layout) or probe.is_symlink() or not probe.is_file() or hashlib.sha256(probe.read_bytes()).hexdigest()!=config['probe_sha256']:
        raise RuntimeError('Native probe or ABI pin differs')
    return layout,probe,config

def run(inbox,state,code,now=None,runner=execute):
    now=int(time.time()) if now is None else now
    layout,probe,config=fixed_inputs(code)
    atomic(state,'catalog.json',{'schema':SCHEMA,'updated_at':now,**config,'max_checks':MAX_CHECKS})
    ids=sorted(p.name for p in inbox.iterdir() if ident(p.name,32))
    if len(ids)>MAX_JOBS:raise RuntimeError('Test history limit exceeded')
    for job in ids:
        result=state/(job+'.json')
        if result.exists():
            # A durable processing receipt is never retried without a fresh upload.
            try:old=json.loads(result.read_text())
            except (OSError,ValueError):continue
            if old.get('status')=='processing':
                atomic(state,result.name,{**old,'status':'interrupted','finished_at':now})
            continue
        base={'schema':RECEIPT,'id':job,'sha256':None,'status':'rejected','started_at':now,'publication_class':'review-only',**config}
        try:
            q,data=request(inbox,job,now)
            base['sha256']=q['sha256']
            atomic(state,result.name,{**base,'status':'processing'})
            # Never return raw native logs or file contents.
            r=check(data,q,layout,probe,runner)
            final={**base,**r}
        except (OSError,ValueError,TypeError,KeyError,RuntimeError,zipfile.BadZipFile,RecursionError) as exc:
            final={**base,'error':str(exc)[:180] if isinstance(exc,ValueError) else 'Test unavailable or invalid request'}
        atomic(state,result.name,{**final,'finished_at':int(time.time())})
        break
def main():
    if os.geteuid()==0:raise SystemExit('Dedicated unprivileged worker only')
    # A child loading untrusted bytes must never ptrace the receipt coordinator.
    if ctypes.CDLL(None,use_errno=True).prctl(4,0,0,0,0):raise SystemExit('Cannot protect coordinator')
    run(INBOX,STATE,HERE)
if __name__=='__main__':main()

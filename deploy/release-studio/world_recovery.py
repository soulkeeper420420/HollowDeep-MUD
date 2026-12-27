#!/usr/bin/env python3
"""Private, exact-file backup plans. This worker never opens production files for writing."""
import hashlib, io, json, os, re, stat, tempfile, time, zipfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import native_catalog as nc
import native_validator as nv
import world_sandbox as ws

SCHEMA = 'hollowdeep-world-recovery-v1'
RECEIPT = 'hollowdeep-world-recovery-receipt-v1'
MAX_JOBS = 64
MAX_FILES = 64
MAX_BYTES = 32 * 1024 * 1024
VAULT_BYTES = 200 * 1024 * 1024
PLAN_TTL = 1800
INBOX = Path('/var/lib/hollowdeep-recovery-inbox')
STATE = Path('/var/lib/hollowdeep-recovery')
VAULT = Path('/var/lib/hollowdeep-recovery-vault')
TEST_INBOX = Path('/var/lib/hollowdeep-worldtest-inbox')
TEST_STATE = Path('/var/lib/hollowdeep-worldtest')
WORLD = Path('/srv/hollowdeep/world')
HERE = Path(__file__).resolve().parent

def digest(data):
    return hashlib.sha256(data).hexdigest()

def canonical(doc):
    return json.dumps(doc, sort_keys=True, separators=(',', ':')).encode()

def read_json(folder, name, limit=65536):
    fd = nc.open_dir(folder)
    try:
        return json.loads(ws.read_safe(fd, name, limit), object_pairs_hook=nv.unique)
    finally:
        os.close(fd)

def pin(config, layout, now):
    if (config.get('schema') != ws.SCHEMA or config.get('layout_sha256') != nc.layout_fingerprint(layout)
            or not ws.ident(config.get('probe_sha256'), 64) or not ws.ident(config.get('engine_commit'), 40)
            or type(config.get('updated_at')) is not int or not now-180 <= config['updated_at'] <= now+30):
        raise ValueError('Native test service pin unavailable or stale')
    return {k: config[k] for k in ('layout_sha256', 'probe_sha256', 'engine_commit')}

def candidate(test_inbox, test_state, artifact, layout, now):
    if not ws.ident(artifact, 32):
        raise ValueError('Invalid artifact ID')
    current = pin(read_json(test_state, 'catalog.json'), layout, now)
    receipt = read_json(test_state, artifact+'.json')
    if (receipt.get('schema') != ws.RECEIPT or receipt.get('id') != artifact
            or receipt.get('status') != 'passed' or receipt.get('publication_class') != 'review-only'
            or type(receipt.get('required')) is not int or not 1 <= receipt['required'] <= ws.MAX_CHECKS
            or receipt['required'] != receipt.get('passed') or receipt['required'] != receipt.get('attempted')
            or type(receipt.get('started_at')) is not int
            or any(receipt.get(k) != v for k, v in current.items())):
        raise ValueError('A passed test receipt for the current native ABI and probe is required')
    # Use the original protected receipt timestamp, not an expired user submission.
    q, data = ws.request(test_inbox, artifact, receipt['started_at'])
    if q['sha256'] != receipt.get('sha256'):
        raise ValueError('Artifact differs from passed test')
    review = nv.validate(data, q['kind'], q['target'], layout)
    if not review['valid']:
        raise ValueError('Native validation failed')
    if q['kind'] == 'native-bundle':
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            entries = {e.filename: z.read(e) for e in z.infolist() if e.filename != 'world-review.json'}
    else:
        entries = {('rooms/' if q['kind']=='native-room' else 'objmon/') + q['target']: data}
    if not 1 <= len(entries) <= MAX_FILES or sum(map(len, entries.values())) > MAX_BYTES:
        raise ValueError('Split package into smaller recovery plans')
    if any(not nv.PATH_RE.fullmatch(p) or p == 'world-review.json' for p in entries):
        raise ValueError('Unexpected native path')
    return entries, q['sha256'], current

def snapshot(world, entries):
    rows, originals, identities = [], {}, {}
    for path, staged in sorted(entries.items()):
        folder, name = path.split('/')
        fd = nc.open_dir(world/folder)
        try:
            try:
                # Exact table sizes; bounded rooms. Do not follow links or read special files.
                low, high = (504, 2*1024*1024) if folder=='rooms' else ((118400,)*2 if name[0]=='m' else (35200,)*2)
                raw, key = nc.read_record(fd, name, lambda f: nc.pread(f, os.fstat(f).st_size, 0), low, high)
                if raw is None:
                    raise ValueError('Live record has unexpected native size')
            except FileNotFoundError:
                raw, key = None, None
            identities[path] = key
            if raw is not None:
                originals[path] = raw
                if sum(map(len, originals.values())) > MAX_BYTES:
                    raise ValueError('Live record byte limit exceeded')
            rows.append({'path':path,'operation':'new' if raw is None else 'unchanged' if raw==staged else 'replace',
                         'live_sha256':None if raw is None else digest(raw),'live_bytes':0 if raw is None else len(raw),
                         'candidate_sha256':digest(staged),'candidate_bytes':len(staged)})
        finally:
            os.close(fd)
    if sum(map(len, originals.values())) > MAX_BYTES:
        raise ValueError('Live record byte limit exceeded')
    verify_identity(world, identities)
    return rows, originals, identities

def verify_identity(world, identities):
    for path, key in identities.items():
        folder, name = path.split('/')
        fd = nc.open_dir(world/folder)
        try:
            try:
                s = os.stat(name, dir_fd=fd, follow_symlinks=False)
                current = nc.identity(s)
                if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
                    raise ValueError('Live path type changed')
            except FileNotFoundError:
                current = None
            if current != key:
                raise ValueError('Live record changed during backup review')
        finally:
            os.close(fd)

def make_plan(artifact, sha, pins, rows, now):
    plan = {'artifact':artifact,'sha256':sha,'pins':pins,'rows':rows,'created_at':now,'expires_at':now+PLAN_TTL}
    return plan, digest(canonical(plan))

def save_file(path, data):
    with path.open('xb') as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if digest(path.read_bytes()) != digest(data):
        raise ValueError('Backup checksum verification failed')

def sync_dir(path):
    fd = nc.open_dir(path)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def vault_check(vault, needed):
    s = vault.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.geteuid() or stat.S_IMODE(s.st_mode) != 0o700:
        raise ValueError('Private backup vault permissions differ')
    jobs = list(vault.iterdir())
    if len(jobs) >= 32:
        raise ValueError('Backup vault history limit; operator archive required')
    used = 0
    for p in vault.rglob('*'):
        s = p.lstat()
        if stat.S_ISREG(s.st_mode) and s.st_nlink == 1:
            used += s.st_size
        elif not stat.S_ISDIR(s.st_mode):
            raise ValueError('Unexpected private vault entry')
    if used+needed+65536 > VAULT_BYTES:
        raise ValueError('Backup vault byte limit; operator archive required')

def rehearse(copy, entries, rows):
    # Never point this routine at a live directory. Only disposable trees are created here.
    with tempfile.TemporaryDirectory(prefix='hd-recovery-rehearsal-') as temp:
        root = Path(temp)
        for folder in ('rooms','objmon'):
            (root/folder).mkdir(mode=0o700)
        for path, raw in entries.items():
            save_file(root/path, raw)
        for row in rows:
            path = row['path']; dest = root/path
            if row['operation'] == 'new':
                dest.unlink()
                if dest.exists(): raise ValueError('Absence rehearsal failed')
            else:
                if row['operation'] == 'replace':
                    raw = (copy/path).read_bytes()
                    if digest(raw) != row['live_sha256']:
                        raise ValueError('Backup checksum mismatch during rehearsal')
                    dest.unlink()
                    save_file(dest, raw)
                if digest(dest.read_bytes()) != row['live_sha256']:
                    raise ValueError('Rehearsal checksum differs')

def create_backup(vault, job, plan, checksum, originals, entries, world, identities):
    rows = plan['rows']
    if all(r['operation']=='unchanged' for r in rows):
        raise ValueError('No changes to back up')
    needed = sum(r['live_bytes'] for r in rows if r['operation']=='replace')
    vault_check(vault, needed)
    dest = vault/job
    if dest.exists() or dest.is_symlink():
        raise ValueError('Backup already exists')
    with tempfile.TemporaryDirectory(prefix='.pending-',dir=vault) as temp:
        copy = Path(temp)
        for folder in ('rooms','objmon'):
            (copy/folder).mkdir(mode=0o700)
        for row in rows:
            if row['operation']=='replace':
                raw=originals[row['path']]
                if digest(raw) != row['live_sha256']:
                    raise ValueError('Live snapshot checksum differs')
                save_file(copy/row['path'],raw)
        rehearse(copy,entries,rows)
        verify_identity(world,identities)
        save_file(copy/'manifest.json',canonical({'schema':SCHEMA,'plan_sha256':checksum,'plan':plan,'backup_verified':True,'rehearsal_verified':True}))
        for folder in ('rooms','objmon'):
            sync_dir(copy/folder)
        sync_dir(copy)
        copy.rename(dest)
        sync_dir(vault)
    return needed

def run(inbox, state, vault, test_inbox, test_state, world, layout, now=None):
    now = int(time.time()) if now is None else now
    cfg = pin(read_json(test_state,'catalog.json'),layout,now)
    ws.atomic(state,'catalog.json',{'schema':SCHEMA,'updated_at':now,**cfg})
    jobs = sorted(p.stem for p in inbox.iterdir() if p.suffix=='.json' and ws.ident(p.stem,32))
    if len(jobs)>MAX_JOBS: raise RuntimeError('Recovery history limit exceeded')
    for job in jobs:
        name=job+'.json'; result=state/name
        if result.exists():
            old=read_json(state,name)
            if old.get('status')=='processing':
                ws.atomic(state,name,{**old,'status':'interrupted'})
            continue
        base={'schema':RECEIPT,'id':job,'publication_class':'review-only','status':'rejected','started_at':now}
        try:
            req=read_json(inbox,name,4096)
            keys={'schema','id','action','artifact','sha256','submitted'}
            if req.get('action')=='backup':keys|={'plan_id','plan_sha256','confirmation'}
            if (set(req)!=keys or req['schema']!=SCHEMA or req['id']!=job or req['action'] not in ('plan','backup')
                or not ws.ident(req['artifact'],32) or not ws.ident(req['sha256'],64)
                or type(req['submitted']) is not int or not now-900<=req['submitted']<=now+30):
                raise ValueError('Invalid or expired recovery request')
            base.update(artifact=req['artifact'],sha256=req['sha256'],action=req['action'])
            ws.atomic(state,name,{**base,'status':'processing'})
            entries,sha,pins=candidate(test_inbox,test_state,req['artifact'],layout,now)
            if sha!=req['sha256']:raise ValueError('Artifact checksum differs')
            rows,originals,identities=snapshot(world,entries)
            if req['action']=='plan':
                plan,checksum=make_plan(req['artifact'],sha,pins,rows,now)
                final={**base,'status':'planned','plan':plan,'plan_sha256':checksum}
            else:
                if (not ws.ident(req['plan_id'],32) or not ws.ident(req['plan_sha256'],64)
                    or req['confirmation']!='BACKUP '+req['plan_id'][:8]):
                    raise ValueError('Explicit backup confirmation required')
                previous=read_json(state,req['plan_id']+'.json')
                plan=previous['plan']; checksum=digest(canonical(plan))
                if (previous.get('status')!='planned' or previous.get('schema')!=RECEIPT or previous.get('id')!=req['plan_id']
                    or previous.get('plan_sha256')!=checksum or req['plan_sha256']!=checksum
                    or plan['artifact']!=req['artifact'] or plan['sha256']!=sha or plan['pins']!=pins
                    or not plan['created_at']<=now<=plan['expires_at'] or plan['rows']!=rows):
                    raise ValueError('Recovery plan stale or changed; create a new plan')
                # One completed backup per plan, even if the queue is replayed.
                for other in state.glob('*.json'):
                    if other.name in (name,'catalog.json'):continue
                    old=read_json(state,other.name)
                    if old.get('plan_id')==req['plan_id'] and old.get('status') in ('backed-up','processing','interrupted'):
                        raise ValueError('Recovery plan already used')
                base['plan_id']=req['plan_id']
                ws.atomic(state,name,{**base,'status':'processing'})
                size=create_backup(vault,job,plan,checksum,originals,entries,world,identities)
                final={**base,'status':'backed-up','plan_sha256':checksum,'backup_bytes':size,
                       'backup_verified':True,'rehearsal_verified':True}
        except (OSError,ValueError,RuntimeError,TypeError,KeyError,AttributeError,zipfile.BadZipFile,RecursionError):
            final={**base,'error':'Recovery request rejected; verify current test, plan, file integrity and storage limits.'}
        ws.atomic(state,name,{**final,'finished_at':int(time.time())})
        break

if __name__=='__main__':
    if os.geteuid()==0:raise SystemExit('Dedicated unprivileged worker only')
    layout=nv.validate_layout(json.loads((HERE/'native-layout.json').read_text()))
    run(INBOX,STATE,VAULT,TEST_INBOX,TEST_STATE,WORLD,layout)

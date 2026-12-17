#!/usr/bin/env python3
"""Disposable single-record publication/compensation proof. No production entrypoint.

The only write target is a fresh TemporaryDirectory created by rehearse().
No service unit, installer, web queue, network or live operator authorization.
"""
import json
import os
import stat
import tempfile
from pathlib import Path

import native_catalog as nc
import native_validator as nv
import world_recovery as r
import world_sandbox as ws

REVIEW = 'hollowdeep-world-release-review-v1'
PERMIT = 'hollowdeep-synthetic-publication-permit-v1'
PROOF = 'hollowdeep-world-publication-proof-v1'

def require(ok, message):
    if not ok:
        raise ValueError(message)

def _read_at(fd, name, limit, uid=None, mode=None):
    """No-follow bounded read, stable inode, optionally protected owner/mode."""
    def read(f):
        s = os.fstat(f)
        if uid is not None:
            require(s.st_uid == uid and not s.st_mode & 0o022, 'Unprotected evidence')
        if mode is not None:
            require(stat.S_IMODE(s.st_mode) == mode, 'Unexpected evidence mode')
        return nc.pread(f, s.st_size, 0)
    data, _ = nc.read_record(fd, name, read, 1, limit)
    require(data is not None, 'Missing or oversized evidence')
    return data

def _protected_json(folder, name, owner):
    fd = nc.open_dir(folder)
    try:
        s = os.fstat(fd)
        require(s.st_uid == owner and not s.st_mode & 0o022, 'Unprotected evidence directory')
        return json.loads(_read_at(fd, name, 65536, owner), object_pairs_hook=nv.unique)
    finally:
        os.close(fd)

def _vault_copy(vault, bid, path, owner):
    """Read the exact verified backup from the private vault, not current world bytes."""
    fd = nc.open_dir(vault)
    fds = [fd]
    try:
        for part in (None, bid, path.split('/')[0]):
            if part is not None:
                fd = os.open(part, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                fds.append(fd)
            s = os.fstat(fd)
            require(s.st_uid == owner and stat.S_IMODE(s.st_mode) == 0o700,
                    'Unexpected private vault directory')
        manifest = json.loads(_read_at(fds[1], 'manifest.json', 65536, owner, 0o600),
                              object_pairs_hook=nv.unique)
        original = _read_at(fd, path.split('/')[1], 2*1024*1024, owner, 0o600)
        return manifest, original
    finally:
        for d in reversed(fds):
            os.close(d)

def _record_id(path, old, new, layout):
    """One existing room or one occupied slot in an existing 100-slot table."""
    require(old != new, 'No change')
    if path.startswith('rooms/'):
        name = path.split('/')[1]
        require(nv.validate(old, 'native-room', name, layout)['valid']
                and nv.validate(new, 'native-room', name, layout)['valid'], 'Invalid room bytes')
        return int(name[1:])
    name = path.split('/')[1]
    record = 'monster' if name[0] == 'm' else 'item'
    kind = 'native-monsters' if record == 'monster' else 'native-items'
    width = nv.SIZES[record]
    require(nv.validate(old, kind, name, layout)['valid']
            and nv.validate(new, kind, name, layout)['valid'], 'Invalid native table')
    require(len(old) == len(new) == 100*width, 'Table length changed')
    changes = [i for i in range(100) if old[i*width:(i+1)*width] != new[i*width:(i+1)*width]]
    require(len(changes) == 1, 'Pilot accepts exactly one changed table slot')
    i = changes[0]
    off = i*width + layout[record]['name'][0]
    require(old[off] != 0 and new[off] != 0, 'Pilot cannot add or remove native records')
    return int(name[1:])*100+i

def collect(review, *, cancelled, test_inbox, test_state, recovery_state, vault, world,
            layout, now, evidence_owner, test_evidence_owner):
    """Independently re-read sources and current baseline; no writes or authority granted.

    Paths are supplied by isolated fixtures. A live adapter would require a separately
    reviewed immutable configuration, actual owner checks, lock and maintenance fence.
    """
    keys = {'schema','status','backup_id','plan_id','artifact','sha256','plan_sha256','pins',
            'evidence_expires_at','requested_at','note','live_publication_authorized',
            'window_start','window_end'}
    require(set(review) == keys and review['schema'] == REVIEW and review['status'] == 'review-only'
            and review['live_publication_authorized'] is False and not cancelled,
            'Missing uncancelled review-only packet')
    bid, pid, aid = (review[k] for k in ('backup_id','plan_id','artifact'))
    require(all(ws.ident(v,32) for v in (bid,pid,aid))
            and all(ws.ident(review[k],64) for k in ('sha256','plan_sha256')), 'Invalid review identifiers')
    require(all(type(review[k]) is int for k in ('evidence_expires_at','requested_at','window_start','window_end'))
            and review['window_start'] <= now < review['window_end']
            and review['window_end']-review['window_start'] in (900,1800,3600,7200)
            and review['requested_at'] <= now <= review['evidence_expires_at'], 'Outside reviewed time or expired evidence')
    require(isinstance(review['note'],str) and 1 <= len(review['note'].strip()) <= 300, 'Invalid review note')
    backup = _protected_json(recovery_state, bid+'.json', evidence_owner)
    planned = _protected_json(recovery_state, pid+'.json', evidence_owner)
    for doc, ident, status, action in ((backup,bid,'backed-up','backup'),(planned,pid,'planned','plan')):
        require(doc.get('schema') == r.RECEIPT and doc.get('id') == ident
                and doc.get('status') == status and doc.get('action') == action
                and doc.get('publication_class') == 'review-only'
                and doc.get('artifact') == aid and doc.get('sha256') == review['sha256']
                and doc.get('plan_sha256') == review['plan_sha256'], 'Protected receipt binding differs')
    require(backup.get('plan_id') == pid and backup.get('backup_verified') is True
            and backup.get('rehearsal_verified') is True, 'No verified backup')
    plan = planned['plan']
    require(r.digest(r.canonical(plan)) == review['plan_sha256']
            and plan['artifact'] == aid and plan['sha256'] == review['sha256']
            and plan['pins'] == review['pins']
            and type(plan['created_at']) is int and type(plan['expires_at']) is int
            and plan['expires_at']-plan['created_at'] == r.PLAN_TTL
            and plan['created_at'] <= now <= plan['expires_at'] == review['evidence_expires_at']
            and type(backup.get('finished_at')) is int
            and plan['created_at'] <= backup['finished_at'] <= review['requested_at'], 'Stale or altered recovery plan')
    test_catalog = _protected_json(test_state,'catalog.json',test_evidence_owner)
    test_receipt = _protected_json(test_state,aid+'.json',test_evidence_owner)
    require(type(test_receipt.get('started_at')) is int and type(test_receipt.get('finished_at')) is int
            and test_receipt['started_at'] <= test_receipt['finished_at'] <= review['requested_at'],
            'Malformed or future test receipt')
    entries, sha, pins = r.candidate(test_inbox,test_state,aid,layout,now)
    require(_protected_json(test_state,'catalog.json',test_evidence_owner) == test_catalog
            and _protected_json(test_state,aid+'.json',test_evidence_owner) == test_receipt,
            'Protected test evidence changed during review')
    require(sha == review['sha256'] and pins == review['pins'], 'Current candidate or native pin differs')
    rows, originals, _ = r.snapshot(world,entries)
    require(rows == plan['rows'], 'Current baseline differs from protected plan')
    require(len(rows) == 1 and rows[0]['operation'] == 'replace',
            'Pilot accepts one existing changed file only')
    row = rows[0]; path = row['path']
    require(nv.PATH_RE.fullmatch(path) and path != 'world-review.json', 'Unexpected native path')
    manifest, original = _vault_copy(vault,bid,path,evidence_owner)
    require(manifest == {'schema':r.SCHEMA,'plan_sha256':review['plan_sha256'],'plan':plan,
                         'backup_verified':True,'rehearsal_verified':True}, 'Vault manifest differs')
    require(original == originals[path] and len(original) == row['live_bytes'] == backup.get('backup_bytes')
            and r.digest(original) == row['live_sha256'], 'Vault backup differs from current baseline')
    candidate = entries[path]
    require(r.digest(candidate) == row['candidate_sha256'], 'Candidate checksum differs')
    number = _record_id(path,original,candidate,layout)
    return {'review_sha256':r.digest(r.canonical(review)), 'backup_id':bid, 'plan_sha256':review['plan_sha256'],
            'artifact_sha256':sha,'target':path,'record_id':number,'live_sha256':row['live_sha256'],
            'candidate_sha256':row['candidate_sha256'],'expires_at':min(plan['expires_at'],review['window_end'])}, original, candidate

def verify_simulated_permit(binding, permit, allowlist, now):
    """Synthetic permit binds every field; deliberately not a production credential."""
    require(set(permit) == {'schema','binding','issued_at','expires_at','confirmation'}
            and permit['schema'] == PERMIT and permit['binding'] == binding
            and permit['confirmation'] == 'REHEARSE '+binding['target']
            and allowlist == {binding['target']}
            and type(permit['issued_at']) is int and type(permit['expires_at']) is int
            and permit['issued_at'] <= now <= permit['expires_at'] <= binding['expires_at']
            and 0 < permit['expires_at']-permit['issued_at'] <= 300,
            'Independent synthetic permit missing, stale or mismatched')

def _replace(fd,name,expected,replacement):
    """Atomic same-directory replacement only inside the self-created proof tree."""
    raw, identity = nc.read_record(fd,name,lambda f:nc.pread(f,os.fstat(f).st_size,0),1,2*1024*1024)
    require(raw is not None and r.digest(raw) == expected, 'Pre-write checksum differs')
    s = os.stat(name,dir_fd=fd,follow_symlinks=False)
    require(nc.identity(s) == identity and s.st_uid == os.geteuid()
            and stat.S_IMODE(s.st_mode) == 0o600, 'Unexpected disposable target metadata')
    tmp = '.publish-candidate'
    q = os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
    try:
        with os.fdopen(q,'wb') as stream:
            stream.write(replacement);stream.flush();os.fsync(stream.fileno())
        require(_read_at(fd,tmp,2*1024*1024,os.geteuid(),0o600) == replacement, 'Staged bytes differ')
        require(nc.identity(os.stat(name,dir_fd=fd,follow_symlinks=False)) == identity, 'Pre-write identity changed')
        os.replace(tmp,name,src_dir_fd=fd,dst_dir_fd=fd);os.fsync(fd)
        require(_read_at(fd,name,2*1024*1024,os.geteuid(),0o600) == replacement, 'Post-write checksum differs')
    finally:
        try:os.unlink(tmp,dir_fd=fd)
        except FileNotFoundError:pass

def _journal(root, state, binding, history):
    # The private intent is durable before replacement; never resume an interrupted publish.
    history.append(state)
    p = root/'journal.json'
    tmp = root/'.journal.pending'
    r.save_file(tmp,r.canonical({'schema':PROOF,'state':state,'binding':binding,'history':history}))
    tmp.replace(p);r.sync_dir(root)

def rehearse(evidence, permit, allowlist, now, fault=None):
    """Perform publish then restore completely inside our own temporary sandbox.

    Faults model interruption before/after atomic replacement and unrelated edits.
    The sandbox is always removed; a live adapter must retain the journal and keep
    the realm fenced on ambiguity. No live path is an argument to this function.
    """
    b, old, new = evidence
    verify_simulated_permit(b,permit,allowlist,now)
    require(nv.PATH_RE.fullmatch(b['target']) and b['target'] != 'world-review.json'
            and r.digest(old) == b['live_sha256'] and r.digest(new) == b['candidate_sha256'], 'Proof input differs')
    require(fault in (None,'before-swap','after-swap','foreign-change'), 'Unknown synthetic fault')
    folder,name = b['target'].split('/')
    history = []
    with tempfile.TemporaryDirectory(prefix='hd-publication-proof-') as temp:
        root = Path(temp)
        (root/folder).mkdir(mode=0o700)
        r.save_file(root/folder/name,old)
        fd = nc.open_dir(root/folder)
        try:
            _journal(root,'intent',b,history)
            if fault == 'before-swap':
                _journal(root,'interrupted-original-intact',b,history)
                return {'schema':PROOF,'status':'interrupted-original-intact','history':history}
            _replace(fd,name,b['live_sha256'],new)
            if fault != 'after-swap':
                _journal(root,'candidate-verified',b,history)
            if fault == 'foreign-change':
                _replace(fd,name,b['candidate_sha256'],b'unrelated synthetic edit')
            observed = r.digest(_read_at(fd,name,2*1024*1024,os.geteuid(),0o600))
            if observed != b['candidate_sha256']:
                _journal(root,'manual-intervention-required',b,history)
                return {'schema':PROOF,'status':'manual-intervention-required','history':history}
            _journal(root,'compensating-restore',b,history)
            _replace(fd,name,b['candidate_sha256'],old)
            _journal(root,'original-restored',b,history)
            return {'schema':PROOF,'status':'passed' if fault is None else 'interrupted-restored',
                    'history':history,'target':b['target'],'record_id':b['record_id'],
                    'candidate_sha256':b['candidate_sha256'],'restored_sha256':b['live_sha256'],
                    'live_publication_authorized':False}
        finally:
            os.close(fd)

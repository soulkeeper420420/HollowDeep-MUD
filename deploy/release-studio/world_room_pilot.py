#!/usr/bin/env python3
"""Room 1005 only: proof binder and independent review/request boundary.

No production paths, CLI, service, privileged job consumer or lifecycle adapter.
Never treat a web request as authorization. A separately commissioned operator
must inspect the exact target and independently issue the native permit.
"""
import json
import os
import secrets
import stat
import struct
from pathlib import Path

import native_catalog as nc
import native_validator as nv
import world_publish_operator as operator
import world_publish_transaction as tx
import world_recovery as recovery
import world_sandbox as ws

TARGET = 'rooms/r01005'
RECORD = 1005
ADDITION = b'The worn paving stones bear the marks of many footsteps.'
REVIEW = 'hollowdeep-room1005-private-review-v1'
OFFER = 'hollowdeep-room1005-operator-offer-v1'
REQUEST = 'hollowdeep-room1005-admin-request-v1'
MAX_REVIEW_TTL = 7 * 86400
OFFER_TTL = 3600
req = tx.require
digest = recovery.digest


def description_only(before, after):
    """Prove exact approved append; preserve all other room bytes.

    Reject noncanonical/unsupported record shapes rather than parsing embedded
    inventories. The selected room has two exits and no stored entities.
    """
    req(isinstance(before, bytes) and isinstance(after, bytes)
        and 500 <= len(before) <= tx.LIMIT and 500 <= len(after) <= tx.LIMIT,
        'Unsupported room size')
    c = nv.Cursor(before)
    header = c.take(480)
    req(struct.unpack_from('<h', header)[0] == RECORD, 'Wrong room identity')
    req(header[2:82].split(b'\0', 1)[0] == b'Main Street', 'Wrong room name')
    exits = c.count(2, 'exit')
    req(exits == 2, 'Wrong exit count')
    c.take(44 * exits)
    req(c.count(0, 'stored creature') == 0 and c.count(0, 'ground object') == 0,
        'Room contains stored entities')
    n = c.count(4096, 'description')
    c.take(n)
    offset = c.pos
    old = c.take(c.count(4096, 'long description'))
    req(bool(old) and old.endswith(b'\0') and b'\0' not in old[:-1], 'Invalid long description')
    end = c.pos
    extra = c.count(4096, 'alternate description')
    c.take(extra)
    req(c.pos == len(before), 'Unexpected trailing room data')
    text = old[:-1].rstrip() + b'\n' + ADDITION + b'\0'
    req(ADDITION not in old and len(text) <= 4096, 'Description already changed or oversized')
    expected = before[:offset] + struct.pack('<i', len(text)) + text + before[end:]
    req(after == expected, 'Only the exact approved description append is permitted')
    return True


def _decode(data):
    return json.loads(data, object_pairs_hook=nv.unique)


def _review_schema(doc, clock):
    keys = {'schema','id','target','before_sha256','after_sha256','loader_sha256',
            'replay_sha256','layout_sha256','engine_source_commit','native_engine_sha256',
            'created_at','expires_at'}
    req(isinstance(doc, dict) and set(doc) == keys and doc['schema'] == REVIEW
        and doc['target'] == TARGET and ws.ident(doc['id'],32)
        and all(ws.ident(doc[k],64) for k in keys if k.endswith('_sha256'))
        and ws.ident(doc['engine_source_commit'],40)
        and doc['before_sha256'] != doc['after_sha256']
        and type(doc['created_at']) is int and type(doc['expires_at']) is int
        and 0 < doc['created_at'] <= clock + 30
        and 0 < doc['expires_at'] - doc['created_at'] <= MAX_REVIEW_TTL,
        'Invalid protected exact-room review')


def _proofs(doc, loader_bytes, replay_bytes):
    req(digest(loader_bytes) == doc['loader_sha256'] and digest(replay_bytes) == doc['replay_sha256'],
        'Protected runtime proof changed')
    loader = _decode(loader_bytes)
    req(isinstance(loader, dict) and loader.get('schema') == 'hollowdeep-exact-room-loader-proof-v1'
        and loader.get('live_room_unchanged') is True
        and loader.get('production_service_pids_unchanged') is True
        and loader.get('private_network') is True and loader.get('live_write') is False
        and loader.get('publication_authorized') is False, 'Invalid isolated loader receipt')
    pin = loader.get('probe', {})
    req(pin.get('layout_sha256') == doc['layout_sha256']
        and ws.ident(pin.get('engine_commit'),40) and ws.ident(pin.get('probe_sha256'),64),
        'Loader ABI or probe pin differs')
    results = loader.get('results', {})
    req(set(results) == {'before','candidate'}, 'Incomplete loader proof')
    for k, h in [('before',doc['before_sha256']),('candidate',doc['after_sha256'])]:
        row = results[k]
        req(row.get('sha256') == h and row.get('status') == 'passed'
            and row.get('required') == row.get('attempted') == row.get('passed') == 1
            and row.get('checks') == [{'kind':'r','id':RECORD,'status':'passed'}],
            'Exact-room loader failed')
    prefix = b'HD_ROOM1005_FULL_REPLAY_OK '
    lines = [x[len(prefix):] for x in replay_bytes.splitlines() if x.startswith(prefix)]
    req(len(lines) == 1 and b'HD_ROOM1005_REPLAY_CASE_OK before' in replay_bytes.splitlines()
        and b'HD_ROOM1005_REPLAY_CASE_OK candidate' in replay_bytes.splitlines(),
        'Exact full-game replay missing')
    replay = _decode(lines[0])
    req(replay.get('schema') == 'hollowdeep-room-display-proof-v1'
        and replay.get('isolated_public_source_build') is True
        and replay.get('publication_authorized') is False
        and replay.get('engine_source_commit') == doc['engine_source_commit']
        and ws.ident(replay.get('binary_sha256'),64), 'Invalid isolated game replay pin')
    cases = replay.get('cases',{})
    req(set(cases) == {'before','candidate'}, 'Incomplete room display proof')
    for k,h in [('before',doc['before_sha256']),('candidate',doc['after_sha256'])]:
        req(cases[k] == {'room':RECORD,'sha256':h,'description_visible':k=='candidate',
                         'original_text_visible':True}, 'Exact room display mismatch')


def collect(*, private_dir, operator_uid, layout, catalog, engine_sha, clock, action='publish'):
    """Read the protected, independently commissioned review and exact proof bytes.

    Revalidation during stopped maintenance uses the same checked artifact, native
    executable and recent ID-only catalog. No player files, native writes or
    automatic production action. The transaction separately checks current bytes.
    """
    req(os.geteuid() == operator_uid and action in ('publish','rollback'),'Wrong operator or action')
    now = clock()
    fd = tx._private_dir(Path(private_dir),operator_uid)
    try:
        raw = tx._private_read(fd,'review.json',operator_uid)
        doc = _decode(raw)
        _review_schema(doc,now)
        req(action == 'rollback' or now < doc['expires_at'],'Review expired')
        req(engine_sha() == doc['native_engine_sha256'],'Native executable changed')
        req(nc.layout_fingerprint(nv.validate_layout(layout)) == doc['layout_sha256'],'Native ABI differs')
        before = tx._private_read(fd,'before.bin',operator_uid,tx.LIMIT)
        after = tx._private_read(fd,'candidate.bin',operator_uid,tx.LIMIT)
        req(digest(before) == doc['before_sha256'] and digest(after) == doc['after_sha256'],
            'Exact room bytes changed')
        description_only(before,after)
        _proofs(doc,tx._private_read(fd,'loader.json',operator_uid),
                tx._private_read(fd,'replay.log',operator_uid))
        fresh = catalog()
        for data in (before,after):
            result = nv.validate(data,'native-room','r01005',layout,fresh,now)
            req(result['valid'] and result['warning_count']==0
                and result['reference_counts']['catalog']==2
                and result['reference_counts']['unresolved']==0,'Current room references not verified')
        plan = {'target':TARGET,'record_id':RECORD,'before':doc['before_sha256'],
                'after':doc['after_sha256'],'loader':doc['loader_sha256'],
                'replay':doc['replay_sha256'],'abi':doc['layout_sha256']}
        binding = {'review_sha256':digest(raw),'backup_id':doc['id'],
                   'plan_sha256':digest(recovery.canonical(plan)),'artifact_sha256':doc['after_sha256'],
                   'target':TARGET,'record_id':RECORD,'live_sha256':doc['before_sha256'],
                   'candidate_sha256':doc['after_sha256'],'expires_at':doc['expires_at']}
        req(tx.binding_ok(binding),'Invalid exact-room binding')
        return binding,before,after
    finally:os.close(fd)


def offer_for(*, binding, job, action, original_job, clock, ttl=OFFER_TTL):
    """Build only an expiring review screen; a screen cannot authorize surgery."""
    req(tx.binding_ok(binding) and binding['target']==TARGET and binding['record_id']==RECORD
        and ws.ident(job,32) and action in ('publish','rollback')
        and type(ttl) is int and 1<=ttl<=OFFER_TTL
        and ((action=='publish' and original_job is None) or
             (action=='rollback' and ws.ident(original_job,32) and original_job!=job)), 'Invalid exact-room offer')
    now=clock();expires=now+ttl
    before,after=binding['live_sha256'],binding['candidate_sha256']
    if action=='publish':expires=min(expires,binding['expires_at'])
    else:before,after=after,before
    req(expires>now,'Review expired')
    return {'schema':OFFER,'id':job,'target':TARGET,'action':action,'original_job':original_job,
            'review_sha256':binding['review_sha256'],'before_sha256':before,'after_sha256':after,
            'issued_at':now,'expires_at':expires}


def check_offer(offer,binding,clock):
    req(isinstance(offer,dict) and type(offer.get('issued_at')) is int and type(offer.get('expires_at')) is int,
        'Invalid screen offer')
    now=clock()
    req(0<offer['issued_at']<=now+30 and now<offer['expires_at']
        and 1<=offer['expires_at']-offer['issued_at']<=OFFER_TTL,'Stale screen offer')
    expected=offer_for(binding=binding,job=offer.get('id'),action=offer.get('action'),
                       original_job=offer.get('original_job'),clock=lambda:offer['issued_at'],
                       ttl=offer['expires_at']-offer['issued_at'])
    req(offer==expected,'Offer differs from protected binding')


def project_offer(*, status_dir, operator_uid, reader_gid, offer, binding, clock):
    """Publish one fixed, non-authorizing Admin offer; refuses overwrite.

    A separately reviewed operator must retire/archive an old screen before
    another action. The web principal cannot create or replace this file.
    """
    req(os.geteuid()==operator_uid,'Wrong operator identity')
    check_offer(offer,binding,clock)
    fd=nc.open_dir(Path(status_dir))
    name='.offer-'+secrets.token_hex(16)
    try:
        s=os.fstat(fd)
        req(s.st_uid==operator_uid and s.st_gid==reader_gid and stat.S_IMODE(s.st_mode)==0o750,
            'Unprotected Admin offer directory')
        n=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
        with os.fdopen(n,'wb') as f:
            os.fchown(f.fileno(),-1,reader_gid);os.fchmod(f.fileno(),0o640)
            f.write(recovery.canonical(offer));f.flush();os.fsync(f.fileno())
        os.link(name,'offer.json',src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
        os.unlink(name,dir_fd=fd);os.fsync(fd)
    finally:
        try:os.unlink(name,dir_fd=fd)
        except FileNotFoundError:pass
        os.close(fd)


def read_request(*, inbox, web_uid, offer, binding, clock):
    """Read an untrusted exclusive Admin request. No request is a permit."""
    check_offer(offer,binding,clock)
    fd=nc.open_dir(Path(inbox))
    try:
        s=os.fstat(fd)
        req(s.st_uid==web_uid and stat.S_IMODE(s.st_mode)==0o700,'Unexpected request inbox')
        raw=tx._private_read(fd,offer['id']+'.json',web_uid,4096)
        q=_decode(raw)
        expected={**offer,'schema':REQUEST,'confirmation':offer['action'].upper()+' ROOM 1005',
                  'requested_at':q.get('requested_at'),'note':q.get('note')}
        req(q==expected and type(q['requested_at']) is int
            and offer['issued_at']<=q['requested_at']<=clock()+30
            and q['requested_at']<offer['expires_at']
            and isinstance(q['note'],str) and 0<len(q['note'].strip())<=300
            and len(q['note'].encode('utf-8'))<=300,'Request differs from exact operator offer')
        return q,digest(raw)
    finally:os.close(fd)


def authorize(*, offer, binding, inbox, web_uid, operator_dir, operator_uid,
              confirmation, clock, recollect, ttl=120):
    """Separate typed native authorization after Admin web request.

    The caller (not PHP) has already verified the operator identity. Return a
    revalidator that binds the exact untrusted request bytes to this short-lived
    permit. It is called by the guarded transaction before and after fencing.
    """
    _,fingerprint=read_request(inbox=inbox,web_uid=web_uid,offer=offer,binding=binding,clock=clock)
    def fresh():
        b,old,new=recollect()
        req(b==binding,'Protected review changed')
        _,current=read_request(inbox=inbox,web_uid=web_uid,offer=offer,binding=b,clock=clock)
        req(current==fingerprint,'Admin request changed after independent review')
        return b,old,new
    remaining=offer['expires_at']-clock()
    req(type(ttl) is int and 1<=ttl<=300 and remaining>0,'Expired operator authorization')
    permit=operator.issue_permit(operator_dir=operator_dir,operator_uid=operator_uid,
              job=offer['id'],action=offer['action'],expected_binding=binding,
              original_job=offer['original_job'],confirmation=confirmation,
              allowlist={TARGET},clock=clock,recollect=fresh,ttl=min(ttl,remaining))
    return permit,lambda:fresh()[0]

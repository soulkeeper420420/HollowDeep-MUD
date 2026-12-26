#!/usr/bin/env python3
"""Protected operator-side permit and monitor projection primitives.

No CLI, web route, service, or production path. Callers must supply a separately
reviewed immutable host configuration and independent operator authorization.
"""
import os
import secrets
import stat
from pathlib import Path

import native_catalog as nc
import world_publish_transaction as tx
import world_recovery as recovery
import world_sandbox as ws


def issue_permit(*, operator_dir, operator_uid, job, action, expected_binding,
                 original_job, confirmation, allowlist, clock, recollect, ttl=120):
    """Create one exclusive exact-byte permit after a fresh independent review.

    confirmation includes both full hashes and the exact target. No web note,
    request status, or authenticated website session is operator authorization.
    The caller must first verify the identity and authority of the operator.
    """
    tx.require(os.geteuid() == operator_uid, 'Wrong operator identity')
    tx.require(action in ('publish', 'rollback') and ws.ident(job, 32), 'Invalid operator action')
    tx.require((action == 'publish' and original_job is None) or
               (action == 'rollback' and ws.ident(original_job, 32) and original_job != job),
               'Invalid rollback relationship')
    tx.require(tx.binding_ok(expected_binding) and allowlist == {expected_binding['target']},
               'One independently allowlisted target required')
    tx.require(type(ttl) is int and 1 <= ttl <= 300, 'Invalid permit lifetime')
    before, after = (expected_binding['live_sha256'], expected_binding['candidate_sha256'])
    if action == 'rollback':
        before, after = after, before
    typed = f"{action.upper()} {expected_binding['target']} {before} {after}"
    tx.require(confirmation == typed, 'Exact target and before/after digest confirmation required')
    fd = tx._private_dir(operator_dir, operator_uid)
    try:
        b, old, new = recollect()
        tx.require(b == expected_binding and isinstance(old, bytes) and isinstance(new, bytes)
                   and 1 <= len(old) <= tx.LIMIT and 1 <= len(new) <= tx.LIMIT
                   and recovery.digest(old) == b['live_sha256']
                   and recovery.digest(new) == b['candidate_sha256'], 'Protected evidence changed')
        now = clock()
        tx.require(type(now) is int and now > 0, 'Invalid operator clock')
        expiry = now + ttl
        if action == 'publish':
            expiry = min(expiry, b['expires_at'])
        tx.require(expiry > now, 'Review evidence expired')
        permit = {'schema': tx.PERMIT, 'id': job, 'action': action, 'binding': b,
                  'original_job': original_job, 'issued_at': now, 'expires_at': expiry,
                  'confirmation': f"{action.upper()} {b['target']}"}
        tx._write_document(fd, job + '.json', permit)
        tx.require(tx._document(fd, job + '.json', operator_uid) == permit, 'Permit readback differs')
        return permit
    finally:
        os.close(fd)


def project_status(*, state_dir, status_dir, job, operator_uid, reader_gid):
    """Copy only the six-field projection of a protected journal atomically.

    Never project a client-supplied journal. Existing status content cannot be
    writable or linked by the web account. Status is informative, not authority.
    """
    tx.require(os.geteuid() == operator_uid and ws.ident(job, 32), 'Invalid operator identity or job')
    state = tx._private_dir(state_dir, operator_uid)
    journal = status = None
    pending = '.status-' + secrets.token_hex(16)
    try:
        journal = tx._job_dir(state, job, operator_uid)
        doc = tx._document(journal, 'journal.json', operator_uid)
        tx.require(doc.get('id') == job, 'Protected journal identity differs')
        result = tx.maintenance_projection(doc)
        status = nc.open_dir(Path(status_dir))
        meta = os.fstat(status)
        tx.require(meta.st_uid == operator_uid and meta.st_gid == reader_gid
                   and stat.S_IMODE(meta.st_mode) == 0o750, 'Unprotected monitor directory')
        try:
            existing = os.stat('status.json', dir_fd=status, follow_symlinks=False)
        except FileNotFoundError:
            existing = None
        if existing is not None:
            tx.require(stat.S_ISREG(existing.st_mode) and existing.st_nlink == 1
                       and existing.st_uid == operator_uid and existing.st_gid == reader_gid
                       and stat.S_IMODE(existing.st_mode) == 0o640, 'Unprotected monitor status')
        data = recovery.canonical(result)
        q = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                    0o600, dir_fd=status)
        with os.fdopen(q, 'wb') as f:
            if os.fstat(f.fileno()).st_gid != reader_gid:
                os.fchown(f.fileno(), -1, reader_gid)
            os.fchmod(f.fileno(), 0o640)
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(pending, 'status.json', src_dir_fd=status, dst_dir_fd=status)
        os.fsync(status)
        return result
    finally:
        if status is not None:
            try: os.unlink(pending, dir_fd=status)
            except FileNotFoundError: pass
        for fd in (journal, status, state):
            if fd is not None: os.close(fd)

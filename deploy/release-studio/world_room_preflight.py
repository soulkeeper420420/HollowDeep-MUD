#!/usr/bin/env python3
"""Read-only Room 1005 commissioning preflight (library, not an operator permit).

Only inspect the exact publication or rollback offer, request, review and room.
There is no CLI, web endpoint, command execution other than the existing
read-only host observations, or writer. The caller supplies independently
reviewed operator-side filesystem/identity configuration, never web input.
All checks must be repeated by the protected publication transaction.
"""
import json
import os
import stat
from pathlib import Path

import native_catalog as nc
import native_validator as nv
import world_publish_host_readiness as host
import world_publish_transaction as tx
import world_room_pilot as pilot
import world_sandbox as ws

SCHEMA = 'hollowdeep-room1005-preflight-v1'
HOST_SCHEMA = 'hollowdeep-world-commissioning-readiness-v1'
HOST_VERIFIED = (
    'native_service_verified', 'non_root_bridge_verified', 'native_executable_verified',
    'shared_native_lock_verified', 'native_directory_identity_verified',
)


def read_offer(directory, operator_uid, reader_gid):
    """Read the root-side fixed offer; never trust a request-supplied offer."""
    directory = Path(directory)
    fd = nc.open_dir(directory)
    try:
        def check_dir():
            s = os.fstat(fd)
            by_name = os.stat(directory, follow_symlinks=False)
            tx.require(stat.S_ISDIR(by_name.st_mode)
                       and (s.st_dev, s.st_ino) == (by_name.st_dev, by_name.st_ino)
                       and s.st_uid == operator_uid and s.st_gid == reader_gid
                       and stat.S_IMODE(s.st_mode) == 0o750, 'Unprotected offer directory')
        check_dir()

        def read(f):
            s = os.fstat(f)
            tx.require(s.st_uid == operator_uid and s.st_gid == reader_gid
                       and stat.S_IMODE(s.st_mode) == 0o640, 'Unprotected operator offer')
            return nc.pread(f, s.st_size, 0)

        raw, _ = nc.read_record(fd, 'offer.json', read, 1, 4096)
        tx.require(raw is not None, 'Invalid offer size')
        check_dir()
        doc = json.loads(raw, object_pairs_hook=nv.unique)
        tx.require(isinstance(doc, dict), 'Invalid offer document')
        return doc, pilot.digest(raw)
    finally:
        os.close(fd)


def check_host_report(report, clock):
    """Do not promote a snapshot into a fence, permit or writer proof."""
    tx.require(isinstance(report, dict) and report.get('schema') == HOST_SCHEMA
               and all(report.get(k) is True for k in HOST_VERIFIED)
               and all(report.get(k) is False for k in (
                   'writer_quiescence_verified', 'exact_target_approved', 'publication_authorized')),
               'Host readiness evidence incomplete or authorizing')
    observed = report.get('observed_at')
    now = clock()
    tx.require(type(observed) is int and type(now) is int and 0 <= now - observed <= 60,
               'Host readiness observation is missing or stale')
    established, nonterminal, listeners = (
        report.get(k) for k in ('native_established', 'native_nonterminal', 'native_listeners'))
    tx.require(all(type(n) is int for n in (established, nonterminal, listeners))
               and 0 <= established <= nonterminal and listeners > 0
               and report.get('empty_at_observation') is (nonterminal == 0),
               'Inconsistent host connection observation')
    return established, nonterminal


def read_original_receipt(state_dir, operator_uid, offer, binding, original, *, check_history=False):
    """Verify the exact successful publication and its retained recovery bytes.

    During the transaction, its own in-progress journal exists. Revalidate
    the original receipt and backup then, without rejecting that current
    journal. The coordinator independently checks history under its lock.
    Before issuing a permit, check_history also rejects prior rollback or
    unresolved history without creating a journal or locking the filesystem.
    """
    tx.require(offer.get('action') == 'rollback' and offer.get('target') == pilot.TARGET,
               'Rollback offer required')
    # check_offer/read_request must already have validated both identifiers.
    tx.require(ws.ident(offer.get('id'),32) and ws.ident(offer.get('original_job'),32)
               and offer['id'] != offer['original_job'], 'Invalid rollback receipt identity')
    state = tx._private_dir(Path(state_dir),operator_uid)
    d = None
    try:
        if check_history:
            tx._history(state,operator_uid,offer['id'],offer['original_job'],'rollback',binding)
        d = tx._job_dir(state,offer['original_job'],operator_uid)
        raw = tx._private_read(d,'journal.json',operator_uid)
        tx.require(tx._prior(state,operator_uid,offer['original_job'],binding)==original,
                   'Original release recovery bytes differ')
        tx.require(tx._private_read(d,'journal.json',operator_uid)==raw,
                   'Original publication receipt changed')
        return pilot.digest(raw)
    finally:
        if d is not None:
            os.close(d)
        os.close(state)


def inspect(*, private_dir, offer_dir, inbox, world, operator_uid, reader_gid,
            web_uid, target_uid, target_gid, target_mode, layout, catalog,
            clock, engine_sha=None, host_check=None, action='publish', state_dir=None):
    """Join existing independently protected checks without issuing authorization.

    First publication is the default. A rollback must have its own request
    and original successful receipt/recovery bytes in the protected history.
    For offline tests, engine_sha and host_check can be supplied by the fixture.
    Production callers must use the real fixed-host defaults and trusted paths.
    A successful report is only a point-in-time observation, not a guarantee
    that the realm will remain empty or that the publisher is commissioned.
    """
    tx.require(os.geteuid() == operator_uid, 'Wrong operator identity')
    tx.require(action in ('publish','rollback') and ((action=='rollback') == (state_dir is not None)),
               'Rollback requires separate protected history')
    tx.require((engine_sha is None) == (host_check is None),
               'Host test callbacks must be supplied together')
    if engine_sha is None:
        tx.require(operator_uid == 0 and web_uid > 0 and target_uid > 0
                   and target_uid != web_uid and Path(world) == host.WORLD
                   and Path(offer_dir) == Path('/var/lib/hollowdeep-room1005-offer')
                   and Path(inbox) == Path('/var/lib/hollowdeep-room1005-requests'),
                   'Production preflight requires fixed paths and separate identities')
    sha_now = engine_sha if engine_sha is not None else lambda: host.exe_sha(host.BINARY)
    check = host_check if host_check is not None else host.collect

    fd = tx._private_dir(Path(private_dir), operator_uid)
    try:
        raw = tx._private_read(fd, 'review.json', operator_uid)
    finally:
        os.close(fd)
    review = json.loads(raw, object_pairs_hook=nv.unique)
    pilot._review_schema(review, clock())
    reviewed_engine = review['native_engine_sha256']

    def review_evidence():
        binding, before, after = pilot.collect(
            private_dir=private_dir, operator_uid=operator_uid, layout=layout,
            catalog=catalog, engine_sha=sha_now, clock=clock, action=action)
        tx.require(binding['review_sha256'] == pilot.digest(raw), 'Protected review changed')
        return binding, before, after

    def request_evidence(binding, original):
        offer, offer_hash = read_offer(offer_dir, operator_uid, reader_gid)
        tx.require(offer.get('action') == action, 'Offer action differs from preflight')
        _, request_hash = pilot.read_request(inbox=inbox, web_uid=web_uid,
                                             offer=offer, binding=binding, clock=clock)
        prior_hash = read_original_receipt(state_dir,operator_uid,offer,binding,original,
                                           check_history=True) if action=='rollback' else None
        return offer, offer_hash, request_hash, prior_hash

    evidence = review_evidence()
    binding, original, candidate = evidence
    before = original if action=='publish' else candidate
    offered = request_evidence(binding,original)
    target = tx.Target(world, pilot.TARGET, target_uid, target_gid, target_mode)
    try:
        actual, identity = target.read()
        tx.require(actual == before, 'Live Room 1005 differs from reviewed baseline')
        report = check(reviewed_engine)
        established, nonterminal = check_host_report(report, clock)
        tx.require(review_evidence() == evidence, 'Protected review changed')
        tx.require(request_evidence(binding,original) == offered, 'Admin offer or request changed, or original receipt changed during preflight')
        tx.require(target.read() == (actual, identity), 'Live Room 1005 changed during preflight')
        check_host_report(report, clock)
    finally:
        target.close()

    return {
        'schema': SCHEMA, 'target': pilot.TARGET, 'action': action,
        'observed_at': clock(), 'exact_review_verified': True,
        'admin_request_verified': True, 'live_baseline_verified': True,
        'host_observed_at': report.get('observed_at'),
        'native_established': established, 'native_nonterminal': nonterminal,
        'empty_at_observation': nonterminal == 0,
        'writer_quiescence_verified': False, 'exact_target_approved': False,
        'publication_authorized': False,
    }

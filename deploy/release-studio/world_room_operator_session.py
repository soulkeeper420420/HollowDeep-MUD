#!/usr/bin/env python3
"""Private operator Room 1005 first-publication session, not commissioned.

Bind an independently reviewed request and the fixed protected on-disk offer
to the existing short-lived permit and guarded transaction. There is no CLI,
web route, server connection, host adapter, or automatic approval. The
operator-side caller must be separately commissioned, supply trusted paths
and callbacks, verify authority, and obtain independent typed confirmation.
Only the first publication is covered here; rollback remains a separate
existing operator transaction and approval.
"""
from dataclasses import dataclass
from pathlib import Path
import os
import time

import world_publish_host_readiness as host
import world_publish_transaction as tx
import world_room_gate as gate_module
import world_room_pilot as pilot
import world_room_preflight as preflight


@dataclass(frozen=True)
class ReviewedRequest:
    """Private exact fingerprints, never a web status projection or a permit."""
    job: str
    target: str
    review_sha256: str
    offer_sha256: str
    request_sha256: str
    before_sha256: str
    after_sha256: str
    expires_at: int


class OperatorSession:
    """Trusted configuration and explicit independent review for one room."""
    def __init__(self, *, private_dir, offer_dir, inbox, operator_dir, state_dir,
                 native_lock_path, world, operator_uid, reader_gid, web_uid,
                 target_uid, target_gid, target_mode, layout, catalog, gate_factory,
                 clock=None, engine_sha=None, host_check=None):
        tx.require(os.geteuid() == operator_uid, 'Wrong operator identity')
        tx.require((engine_sha is None) == (host_check is None), 'Paired host test callbacks required')
        if engine_sha is None:
            tx.require(clock is None, 'Production session uses the real UTC clock')
            tx.require(operator_uid == 0 and Path(native_lock_path) == host.LOCK
                       and Path(world) == host.WORLD
                       and Path(offer_dir) == Path('/var/lib/hollowdeep-room1005-offer')
                       and Path(inbox) == Path('/var/lib/hollowdeep-room1005-requests')
                       and web_uid > 0 and target_uid > 0 and web_uid != target_uid,
                       'Fixed production paths and independent native/web identities required')
        else:
            tx.require(callable(clock), 'Synthetic session requires its fixture clock')
        self.private_dir, self.offer_dir, self.inbox = private_dir, offer_dir, inbox
        self.operator_dir, self.state_dir, self.native_lock_path = operator_dir, state_dir, native_lock_path
        self.world, self.operator_uid, self.reader_gid, self.web_uid = world, operator_uid, reader_gid, web_uid
        self.target_uid, self.target_gid, self.target_mode = target_uid, target_gid, target_mode
        self.layout, self.catalog = layout, catalog
        self.clock = clock if clock is not None else lambda: int(time.time())
        self.gate_factory = gate_factory
        self.engine_sha, self.host_check = engine_sha, host_check
        self.actual_sha = engine_sha if engine_sha is not None else lambda: host.exe_sha(host.BINARY)

    def _capture(self):
        evidence = pilot.collect(private_dir=self.private_dir, operator_uid=self.operator_uid,
                                 layout=self.layout, catalog=self.catalog, engine_sha=self.actual_sha,
                                 clock=self.clock, action='publish')
        binding = evidence[0]
        offer, offer_hash = preflight.read_offer(self.offer_dir, self.operator_uid, self.reader_gid)
        tx.require(offer.get('action') == 'publish' and offer.get('original_job') is None,
                   'First publication requires a publish offer')
        _, request_hash = pilot.read_request(inbox=self.inbox, web_uid=self.web_uid,
                                               offer=offer, binding=binding, clock=self.clock)
        reviewed = ReviewedRequest(
            job=offer['id'], target=pilot.TARGET, review_sha256=binding['review_sha256'],
            offer_sha256=offer_hash, request_sha256=request_hash,
            before_sha256=binding['live_sha256'], after_sha256=binding['candidate_sha256'],
            expires_at=offer['expires_at'])
        return reviewed, offer, evidence

    def _preflight(self, action='publish', state_dir=None):
        return preflight.inspect(
            private_dir=self.private_dir, offer_dir=self.offer_dir, inbox=self.inbox,
            world=self.world, operator_uid=self.operator_uid, reader_gid=self.reader_gid,
            web_uid=self.web_uid, target_uid=self.target_uid, target_gid=self.target_gid,
            target_mode=self.target_mode, layout=self.layout, catalog=self.catalog,
            clock=self.clock, engine_sha=self.engine_sha, host_check=self.host_check,
            action=action,state_dir=state_dir)

    def review(self):
        """Return private request fingerprints and a non-authorizing observation.

        A caller must present this exact snapshot to the independently
        authorized operator. No permit, journal, gate or mutation is produced.
        """
        first = self._capture()
        report = self._preflight()
        tx.require(self._capture() == first, 'Protected review, offer or request changed during review')
        return first[0], report

    def execute_reviewed(self, reviewed, confirmation, ttl=120):
        """Perform one explicitly approved publish, or defer without a permit.

        confirmation is operator-entered and must include the exact target and
        both full hashes; the web note or existence of a review is not enough.
        Re-read the *on-disk* offer and exact request during permit issuance and
        under the coordinator's shared lock. Retiring the offer, replacing the
        note, or changing the review invalidates this transaction.
        """
        tx.require(type(reviewed) is ReviewedRequest and reviewed.target == pilot.TARGET,
                   'Independent exact request review required')
        return self._execute_confirmed(reviewed,confirmation,'publish',None,ttl)

    def _execute_confirmed(self, reviewed, confirmation, action, original_job, ttl):
        typed = f'{action.upper()} {pilot.TARGET} {reviewed.before_sha256} {reviewed.after_sha256}'
        tx.require(isinstance(confirmation,str) and confirmation == typed,
                   'Exact independent typed confirmation required')
        tx.require(type(ttl) is int and 1 <= ttl <= 300, 'Invalid permit lifetime')
        snapshot, report = self.review()
        tx.require(snapshot == reviewed, 'Operator-reviewed request changed')
        if report['empty_at_observation'] is not True:
            return {'schema':'hollowdeep-room1005-operator-deferral-v1','target':pilot.TARGET,
                    'status':'deferred-preflight-active','publication_authorized':False,
                    'native_nonterminal':report['native_nonterminal']}

        current, offer, evidence = self._capture()
        tx.require(current == reviewed and offer['action']==action and offer['original_job']==original_job,
                   'Operator-reviewed request changed')
        binding = evidence[0]

        def fresh():
            snapshot, live_offer, live_evidence = self._capture()
            tx.require(snapshot == reviewed and live_offer == offer and live_evidence == evidence,
                       'Operator-reviewed request changed')
            return live_evidence

        # Constructing the gate must not itself take maintenance action. No
        # request-supplied command, service name, path or callback is used.
        gate = self.gate_factory(reviewed)
        tx.require(type(gate) is gate_module.RoomGate
                   and gate.hashes == {reviewed.before_sha256, reviewed.after_sha256}
                   and gate.phase == 'unobserved' and not gate.stop_attempted and not gate.reopen_attempted,
                   'A fresh exact-room gate is required')
        fresh()
        _, revalidate = pilot.authorize(
            offer=offer, binding=binding, inbox=self.inbox, web_uid=self.web_uid,
            operator_dir=self.operator_dir, operator_uid=self.operator_uid,
            confirmation=confirmation, clock=self.clock, recollect=fresh, ttl=ttl)
        # The coordinator independently checks the permit, locks, complete
        # journal history, original bytes and gate, and calls revalidate
        # before and after quiescence. Never retry automatically.
        return tx.execute(
            job=reviewed.job, action=action, original_job=original_job, evidence=evidence,
            operator_dir=self.operator_dir, state_dir=self.state_dir,
            native_lock_path=self.native_lock_path, world=self.world,
            operator_uid=self.operator_uid, target_uid=self.target_uid,
            target_gid=self.target_gid, target_mode=self.target_mode,
            allowlist={pilot.TARGET}, gate=gate, clock=self.clock, revalidate=revalidate)

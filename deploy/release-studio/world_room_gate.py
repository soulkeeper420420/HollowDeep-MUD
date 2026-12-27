#!/usr/bin/env python3
"""Room 1005 transaction gate composition: not a commissioned host adapter.

The caller must independently commission and bind the ingress fence, fixed
native service controller, writer-boundary proof and actual in-game runtime
probe. There are no production defaults, CLI, shell commands, web hooks or
permit creation here. Only the existing independently authorized coordinator
may invoke lifecycle operations on a real host.
"""
import re

import world_publish_transaction as tx
from world_room_pilot import TARGET


class RoomGate:
    """Wire reviewed host callbacks to the transaction's maintenance contract.

    fence_backend: engage(), verified() -> bool, release(). True must mean
      verified all-ingress fencing, including the same-host browser bridge.
    service: stop_native(), start_native() for the fixed native unit only.
      On return the controller must have waited for its expected state.
    observer: LifecycleObserver with the reviewed engine and same bridge pin.
    writers_quiescent: independent proof that all native writers are excluded.
    verify_visible_room: private real-engine probe of the exact room and sha;
      must check the expected visible description, close its session and
      return True only if content is correct. A checksum alone is insufficient.

    Callback injection is for operator-side integration and isolated tests;
    the web offer/request cannot configure callbacks or call this class.
    """
    def __init__(self, *, observer, fence_backend, service, writers_quiescent,
                 verify_visible_room, before_sha, after_sha):
        tx.require(all(isinstance(s,str) and re.fullmatch('[a-f0-9]{64}',s)
                       for s in (before_sha, after_sha)) and before_sha != after_sha,
                   'Two distinct reviewed room hashes required')
        self.observer, self.backend, self.service = observer, fence_backend, service
        self.writers_quiescent, self.verify_visible_room = writers_quiescent, verify_visible_room
        self.hashes = frozenset((before_sha, after_sha))
        self.phase = 'unobserved'
        self.stop_attempted = False
        self.runtime_verified = None
        self.reopen_attempted = False

    @staticmethod
    def _count(report):
        tx.require(isinstance(report,dict), 'Unknown native connection count')
        if 'native_nonterminal' in report:
            value, established = report.get('native_nonterminal'), report.get('native_established')
        else:
            value, established = report.get('nonterminal'), report.get('established')
        tx.require(type(value) is int and type(established) is int and 0 <= established <= value,
                   'Unknown native connection count')
        return value

    def fenced(self):
        value = self.backend.verified()
        tx.require(type(value) is bool, 'Unknown ingress fence state')
        return value

    def fence(self):
        if not self.fenced():
            self.backend.engage()
        tx.require(self.fenced() is True, 'Ingress fence not verified')

    def _running(self):
        if self.phase == 'unobserved':
            result = self.observer.capture()
        elif self.phase == 'starting':
            result = self.observer.observe_restarted()
        else:
            tx.require(self.phase in ('running','stopping'), 'Native service state is not running')
            result = self.observer.observe_current()
        count = self._count(result)
        self.phase = 'running'
        return count

    def _stopped(self):
        tx.require(self.phase in ('stopping','stopped','starting'), 'No controlled native stop attempted')
        report = self.observer.observe_stopped()
        tx.require(isinstance(report,dict) and all(report.get(k) is True for k in
                   ('native_unit_stopped','native_cgroup_empty','native_port_drained','bridge_unchanged')),
                   'Native stop observation incomplete')
        self.phase = 'stopped'

    def is_serving(self):
        try:
            self._running()
        except (OSError, ValueError, RuntimeError):
            return False
        return True

    def stopped(self):
        if self.phase not in ('stopping','stopped','starting'):
            return False
        try:
            self._stopped()
        except (OSError, ValueError, RuntimeError):
            return False
        return True

    def connections(self):
        if self.phase == 'starting':
            # A lost start response may still have produced a new verified
            # process. Check that before testing inactive state, which would
            # clear the observer's prior stop proof on an active unit.
            try:
                return self._running()
            except (OSError, ValueError, RuntimeError):
                if self.stopped():
                    return 0
                raise
        if self.phase in ('stopping','stopped','starting') and self.stopped():
            return 0
        # If a service command failed, prove whether the service is actually
        # serving. Unknown/lost process evidence must not be reported as zero.
        return self._running()

    def _empty_fence(self):
        tx.require(self.fenced() is True and self.connections() == 0 and self.fenced() is True,
                   'Ingress fence or empty-realm proof missing')

    def stop(self):
        tx.require(not self.reopen_attempted, 'Ingress reopen already attempted')
        tx.require(self.is_serving() is True, 'Native service cannot be verified running')
        self._empty_fence()
        self.phase = 'stopping'
        self.stop_attempted = True
        self.runtime_verified = None
        self.service.stop_native()
        self._stopped()
        self._empty_fence()

    def no_other_writers(self):
        if self.fenced() is not True or self.stopped() is not True:
            return False
        return self.writers_quiescent() is True and self.stopped() is True and self.fenced() is True

    def start_private(self):
        tx.require(not self.reopen_attempted, 'Ingress reopen already attempted')
        self._empty_fence()
        tx.require(self.stopped() is True and self.no_other_writers() is True,
                   'Native unit or writer boundary not verified')
        self.phase = 'starting'
        self.runtime_verified = None
        self.service.start_native()
        self._running()
        self._empty_fence()

    def verify_runtime(self, target, sha):
        tx.require(not self.reopen_attempted, 'Ingress reopen already attempted')
        tx.require(target == TARGET and isinstance(sha,str) and sha in self.hashes,
                   'Runtime verification target not reviewed')
        tx.require(self.stop_attempted and self.is_serving() is True, 'No private native restart')
        self.runtime_verified = None
        self._empty_fence()
        result = self.verify_visible_room(target, sha)
        self._empty_fence()
        tx.require(self.is_serving() is True, 'Native service changed during runtime verification')
        if result is True:
            self.runtime_verified = sha
            return True
        return False

    def reopen(self):
        tx.require(not self.reopen_attempted, 'Ingress reopen already attempted')
        tx.require(self.fenced() is True and self.is_serving() is True, 'Ingress reopen state not verified')
        if self.stop_attempted:
            tx.require(self.runtime_verified in self.hashes, 'Private in-game verification required')
            self._empty_fence()
        # If the initial realm was occupied the coordinator defers without
        # stopping it. In that case existing connections must be preserved.
        self.reopen_attempted = True
        self.backend.release()
        tx.require(self.fenced() is False and self.is_serving() is True, 'Ingress reopen not verified')

#!/usr/bin/env python3
"""Separate private Room 1005 rollback session, not commissioned.

A fresh rollback offer and independent exact reverse-hash approval are
required. Revalidate the original successful publication receipt and its
recovery bytes, the current candidate, and the separately recorded rollback
request. No CLI, automatic retry, production defaults for service control,
or action based only on a publish request. OperatorSession's protected
configuration and host callbacks remain independently commissioned.
"""
from dataclasses import dataclass

import world_publish_transaction as tx
import world_room_operator_session as publication
import world_room_pilot as pilot
import world_room_preflight as preflight


@dataclass(frozen=True)
class ReviewedRollback(publication.ReviewedRequest):
    original_job: str
    original_receipt_sha256: str


class RollbackSession(publication.OperatorSession):
    """A separate review and transaction for the one previously published room."""
    def _capture(self):
        evidence = pilot.collect(
            private_dir=self.private_dir,operator_uid=self.operator_uid,
            layout=self.layout,catalog=self.catalog,engine_sha=self.actual_sha,
            clock=self.clock,action='rollback')
        binding, original, _ = evidence
        offer, offer_hash = preflight.read_offer(self.offer_dir,self.operator_uid,self.reader_gid)
        tx.require(offer.get('action')=='rollback' and offer.get('original_job') is not None,
                   'Independent rollback offer required')
        _, request_hash = pilot.read_request(inbox=self.inbox,web_uid=self.web_uid,
                                              offer=offer,binding=binding,clock=self.clock)
        prior_hash = preflight.read_original_receipt(
            self.state_dir,self.operator_uid,offer,binding,original)
        snapshot = ReviewedRollback(
            job=offer['id'],target=pilot.TARGET,review_sha256=binding['review_sha256'],
            offer_sha256=offer_hash,request_sha256=request_hash,
            before_sha256=binding['candidate_sha256'],after_sha256=binding['live_sha256'],
            expires_at=offer['expires_at'],original_job=offer['original_job'],
            original_receipt_sha256=prior_hash)
        return snapshot,offer,evidence

    def _preflight(self):
        # Separate rollback offer and fresh ID catalog are required even if
        # the original publication review's issue window has elapsed.
        return super()._preflight(action='rollback',state_dir=self.state_dir)

    def execute_reviewed(self, reviewed, confirmation, ttl=120):
        """Use the explicit ROLLBACK confirmation, candidate hash first."""
        tx.require(type(reviewed) is ReviewedRollback and reviewed.target==pilot.TARGET,
                   'Independent exact rollback review required')
        return self._execute_confirmed(reviewed,confirmation,'rollback',reviewed.original_job,ttl)

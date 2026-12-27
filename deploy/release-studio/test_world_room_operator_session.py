import dataclasses
import json
import unittest

import test_world_room_gate as fixtures
import world_room_operator_session as op
import world_room_pilot as pilot
import world_room_preflight as pre


class OperatorSessionTests(unittest.TestCase):
    def setUp(self):
        self.g = fixtures.GateTests()
        self.g.setUp()
        self.addCleanup(self.g.doCleanups)
        f = self.f = self.g.f
        pilot.project_offer(status_dir=f.root/'status',operator_uid=f.uid,reader_gid=f.gid,
                            offer=f.offer,binding=f.binding,clock=f.clock)
        self.offer=f.root/'status'/'offer.json'
        self.request=f.request()
        self.factory_calls=0
        self.report={'schema':pre.HOST_SCHEMA,'observed_at':f.now,
                     **{key:True for key in pre.HOST_VERIFIED},
                     'native_listeners':1,'native_established':0,'native_nonterminal':0,
                     'empty_at_observation':True,'writer_quiescence_verified':False,
                     'exact_target_approved':False,'publication_authorized':False}
        self.s=op.OperatorSession(
            private_dir=f.root/'private',offer_dir=f.root/'status',inbox=f.root/'inbox',
            operator_dir=f.root/'operator',state_dir=f.root/'state',
            native_lock_path=f.root/'lock'/'native-update.lock',world=f.root/'world',
            operator_uid=f.uid,reader_gid=f.gid,web_uid=f.uid,
            target_uid=f.uid,target_gid=f.gid,target_mode=0o600,layout=f.layout,
            catalog=lambda:f.catalog,clock=f.clock,gate_factory=self.factory,
            engine_sha=lambda:f.sha,host_check=self.host_check)

    def host_check(self,expected):
        self.assertEqual(expected,self.f.sha)
        self.report['observed_at']=self.f.now
        return dict(self.report)

    def factory(self,reviewed):
        self.factory_calls+=1
        self.assertEqual(reviewed.target,pilot.TARGET)
        return self.g.g

    def typed(self,reviewed):
        return f'PUBLISH {pilot.TARGET} {reviewed.before_sha256} {reviewed.after_sha256}'

    def review(self):
        snapshot,report=self.s.review()
        self.assertFalse(report['publication_authorized'])
        return snapshot

    def assert_no_transaction(self):
        self.assertEqual(self.g.path.read_bytes(),self.f.old)
        self.assertEqual(list((self.f.root/'operator').iterdir()),[])
        self.assertEqual(list((self.f.root/'state').iterdir()),[])
        self.assertEqual(self.g.service.events,[])
        self.assertEqual(self.g.backend.events,[])

    def test_review_is_read_only_and_pins_exact_offer_request(self):
        snapshot=self.review()
        self.assertEqual(snapshot.job,self.f.offer['id'])
        self.assertEqual(snapshot.offer_sha256,pilot.digest(self.offer.read_bytes()))
        self.assertEqual(snapshot.request_sha256,pilot.digest(self.request.read_bytes()))
        self.assertEqual(snapshot.before_sha256,self.f.binding['live_sha256'])
        self.assertEqual(self.factory_calls,0)
        self.assert_no_transaction()

    def test_web_request_and_wrong_hash_confirmation_are_not_authority(self):
        snapshot=self.review()
        for phrase in ('PUBLISH ROOM 1005',self.typed(snapshot).replace(snapshot.after_sha256,'9'*64)):
            with self.assertRaisesRegex(ValueError,'independent typed confirmation'):
                self.s.execute_reviewed(snapshot,phrase)
        with self.assertRaisesRegex(ValueError,'exact request review'):
            self.s.execute_reviewed(self.f.offer,self.typed(snapshot))
        self.assertEqual(self.factory_calls,0)
        self.assert_no_transaction()

    def test_modified_note_after_review_refused(self):
        snapshot=self.review()
        self.f.request(note='Edited after operator review')
        with self.assertRaisesRegex(ValueError,'Operator-reviewed request changed'):
            self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assert_no_transaction()

    def test_offer_replaced_after_review_even_same_bytes_binding(self):
        snapshot=self.review()
        # Reformatting an otherwise semantically equal offer changes its
        # independently reviewed raw fingerprint.
        self.offer.write_text(json.dumps(self.f.offer,indent=2))
        with self.assertRaisesRegex(ValueError,'Operator-reviewed request changed'):
            self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assert_no_transaction()

    def test_retired_offer_cannot_authorize(self):
        snapshot=self.review()
        self.offer.unlink()
        with self.assertRaises(FileNotFoundError):
            self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assert_no_transaction()

    def test_expired_offer_cannot_authorize(self):
        snapshot=self.review()
        self.f.now=snapshot.expires_at
        with self.assertRaises(ValueError):
            self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assert_no_transaction()

    def test_preflight_occupied_defers_without_permit_or_gate(self):
        snapshot=self.review()
        self.report.update(native_established=0,native_nonterminal=1,empty_at_observation=False)
        result=self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assertEqual(result['status'],'deferred-preflight-active')
        self.assertFalse(result['publication_authorized'])
        self.assertEqual(self.factory_calls,0)
        self.assert_no_transaction()

    def test_unreviewed_request_fingerprint_cannot_be_substituted(self):
        snapshot=self.review()
        bad=dataclasses.replace(snapshot,request_sha256='9'*64)
        with self.assertRaisesRegex(ValueError,'Operator-reviewed request changed'):
            self.s.execute_reviewed(bad,self.typed(bad))
        self.assert_no_transaction()

    def test_offer_or_request_change_during_gate_construction_is_refused(self):
        snapshot=self.review()
        def change(reviewed):
            self.f.request(note='Changed before permit')
            return self.factory(reviewed)
        self.s.gate_factory=change
        with self.assertRaisesRegex(ValueError,'Operator-reviewed request changed'):
            self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assert_no_transaction()

    def test_invalid_gate_or_lifetime_never_mints_permit(self):
        snapshot=self.review()
        with self.assertRaisesRegex(ValueError,'Invalid permit lifetime'):
            self.s.execute_reviewed(snapshot,self.typed(snapshot),ttl=301)
        self.g.g.hashes=frozenset(('8'*64,'9'*64))
        with self.assertRaisesRegex(ValueError,'fresh exact-room gate'):
            self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assert_no_transaction()

    def test_actual_synthetic_coordinator_completes_with_private_typed_approval(self):
        snapshot=self.review()
        result=self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assertEqual(result['status'],'complete')
        self.assertEqual(self.g.path.read_bytes(),self.f.new)
        self.assertEqual(self.g.peer.read_bytes(),b'unrelated fixture')
        self.assertEqual(self.g.service.events,['stop','start'])
        self.assertEqual(self.g.backend.events,['fence','reopen'])
        self.assertEqual(self.factory_calls,1)
        self.assertFalse(self.g.backend.closed)

    def test_late_arrival_between_review_and_fence_defers_without_stopping(self):
        snapshot=self.review()
        original=self.g.backend.engage
        def connect():
            original()
            self.g.l.rows+='ESTAB 0 0 127.0.0.1:4040 127.0.0.1:61001\n'
        self.g.backend.engage=connect
        result=self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assertEqual(result['status'],'deferred-active')
        self.assertEqual(self.g.service.events,[])
        self.assertEqual(self.g.path.read_bytes(),self.f.old)

    def test_offer_retired_after_permit_during_fence_cannot_publish(self):
        snapshot=self.review()
        original=self.g.backend.engage
        def retire():
            original()
            self.offer.unlink()
        self.g.backend.engage=retire
        result=self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assertEqual(result['status'],'compensated')
        self.assertNotIn('candidate-written',result['history'])
        self.assertEqual(self.g.path.read_bytes(),self.f.old)
        self.assertEqual(self.g.runtime_calls,[self.f.binding['live_sha256']])

    def test_request_changed_after_permit_during_stop_cannot_publish(self):
        snapshot=self.review()
        original=self.g.service.stop_native
        def change():
            original()
            self.f.request(note='Changed while native stopped')
        self.g.service.stop_native=change
        result=self.s.execute_reviewed(snapshot,self.typed(snapshot))
        self.assertEqual(result['status'],'compensated')
        self.assertNotIn('candidate-written',result['history'])
        self.assertEqual(self.g.path.read_bytes(),self.f.old)


if __name__ == '__main__':
    unittest.main()

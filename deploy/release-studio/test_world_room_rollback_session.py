import json
import unittest

import test_world_room_operator_session as fixtures
import world_publish_lifecycle_observer as lifecycle
import world_room_pilot as pilot
import world_room_rollback_session as rollback


class RollbackSessionTests(unittest.TestCase):
    def setUp(self):
        self.o=fixtures.OperatorSessionTests()
        self.o.setUp()
        self.addCleanup(self.o.doCleanups)
        self.f=self.o.f
        published=self.o.review()
        self.assertEqual(self.o.s.execute_reviewed(published,self.o.typed(published))['status'],'complete')
        self.published=published
        self.original_job=published.job
        self.original_dir=self.f.root/'state'/self.original_job
        self.offer=self.o.offer
        self.prepare_offer()
        self.new_gate()
        s=self.o.s
        self.r=rollback.RollbackSession(
            private_dir=s.private_dir,offer_dir=s.offer_dir,inbox=s.inbox,
            operator_dir=s.operator_dir,state_dir=s.state_dir,native_lock_path=s.native_lock_path,
            world=s.world,operator_uid=s.operator_uid,reader_gid=s.reader_gid,web_uid=s.web_uid,
            target_uid=s.target_uid,target_gid=s.target_gid,target_mode=s.target_mode,
            layout=s.layout,catalog=s.catalog,clock=s.clock,gate_factory=self.o.factory,
            engine_sha=s.engine_sha,host_check=s.host_check)
        self.initial_events=list(self.o.g.service.events)
        self.initial_permits={x.name for x in (self.f.root/'operator').iterdir()}
        self.initial_states={x.name for x in (self.f.root/'state').iterdir()}

    def prepare_offer(self,job='c'*32,original_job=None):
        if self.offer.exists():
            self.offer.unlink()
        self.rollback_offer=pilot.offer_for(
            binding=self.f.binding,job=job,action='rollback',
            original_job=original_job or self.original_job,clock=self.f.clock)
        pilot.project_offer(status_dir=self.f.root/'status',operator_uid=self.f.uid,
                            reader_gid=self.f.gid,offer=self.rollback_offer,
                            binding=self.f.binding,clock=self.f.clock)
        self.request=self.f.request(self.rollback_offer)

    def new_gate(self):
        g,l=self.o.g,self.o.g.l
        l.obs=lifecycle.LifecycleObserver(expected_sha=l.sha,runner=l.runner,
            proc=l.procs.__getitem__,birth=l.tokens.__getitem__,hasher=lambda p:l.sha,
            running_hasher=lambda pid:l.sha,cgroup_check=lambda p:l.empty)
        g.g=g.make_gate()

    def typed(self,snapshot):
        return f'ROLLBACK {pilot.TARGET} {snapshot.before_sha256} {snapshot.after_sha256}'

    def review(self):
        snapshot,report=self.r.review()
        self.assertFalse(report['publication_authorized'])
        self.assertEqual(report['action'],'rollback')
        return snapshot

    def assert_no_rollback(self):
        self.assertEqual(self.o.g.path.read_bytes(),self.f.new)
        self.assertEqual(self.o.g.service.events,self.initial_events)
        self.assertEqual({x.name for x in (self.f.root/'operator').iterdir()},self.initial_permits)
        self.assertEqual({x.name for x in (self.f.root/'state').iterdir()},self.initial_states)

    def test_review_pins_reversed_hashes_and_original_receipt(self):
        snapshot=self.review()
        self.assertEqual(snapshot.original_job,self.original_job)
        self.assertEqual(snapshot.before_sha256,self.f.binding['candidate_sha256'])
        self.assertEqual(snapshot.after_sha256,self.f.binding['live_sha256'])
        self.assertEqual(snapshot.original_receipt_sha256,
                         pilot.digest((self.original_dir/'journal.json').read_bytes()))
        self.assert_no_rollback()

    def test_separately_authorized_restore_retains_candidate_backup(self):
        snapshot=self.review()
        result=self.r.execute_reviewed(snapshot,self.typed(snapshot))
        self.assertEqual(result['status'],'complete')
        self.assertEqual(result['action'],'rollback')
        self.assertEqual(result['original_job'],self.original_job)
        job=self.f.root/'state'/snapshot.job
        self.assertEqual((job/'before.bin').read_bytes(),self.f.new)
        self.assertEqual((self.original_dir/'before.bin').read_bytes(),self.f.old)
        self.assertEqual(self.o.g.path.read_bytes(),self.f.old)
        self.assertEqual(self.o.g.peer.read_bytes(),b'unrelated fixture')
        self.assertFalse(self.o.g.backend.closed)

    def test_publish_review_or_wrong_reverse_confirmation_is_not_rollback_authority(self):
        snapshot=self.review()
        for text in ('ROLLBACK ROOM 1005',self.typed(snapshot).replace('ROLLBACK','PUBLISH'),
                     f'ROLLBACK {pilot.TARGET} {snapshot.after_sha256} {snapshot.before_sha256}'):
            with self.assertRaisesRegex(ValueError,'independent typed confirmation'):
                self.r.execute_reviewed(snapshot,text)
        with self.assertRaisesRegex(ValueError,'exact rollback review'):
            self.r.execute_reviewed(self.published,self.typed(snapshot))
        self.assert_no_rollback()

    def test_fresh_rollback_offer_can_use_older_successful_publication_review(self):
        self.f.now=self.f.review['expires_at']+1
        self.f.catalog['generated_at']=self.f.now
        self.prepare_offer(job='d'*32)
        snapshot=self.review()
        self.assertGreater(snapshot.expires_at,self.f.now)
        self.assertEqual(self.r.execute_reviewed(snapshot,self.typed(snapshot))['status'],'complete')
        self.assertEqual(self.o.g.path.read_bytes(),self.f.old)

    def test_expired_rollback_offer_refused(self):
        snapshot=self.review()
        self.f.now=snapshot.expires_at
        self.f.catalog['generated_at']=self.f.now
        with self.assertRaises(ValueError):
            self.r.execute_reviewed(snapshot,self.typed(snapshot))
        self.assert_no_rollback()

    def test_missing_original_publication_receipt_refused(self):
        self.prepare_offer(original_job='e'*32)
        with self.assertRaises(FileNotFoundError):
            self.review()
        self.assert_no_rollback()

    def test_corrupt_original_backup_refused_after_review(self):
        snapshot=self.review()
        self.f.save(self.original_dir/'before.bin', b'foreign bytes')
        with self.assertRaisesRegex(ValueError,'recovery bytes differ'):
            self.r.execute_reviewed(snapshot,self.typed(snapshot))
        self.assert_no_rollback()

    def test_original_journal_byte_change_refused_even_when_still_complete(self):
        snapshot=self.review()
        path=self.original_dir/'journal.json'
        document=json.loads(path.read_bytes())
        document['updated_at']+=1
        self.f.save(path,json.dumps(document).encode())
        with self.assertRaisesRegex(ValueError,'Operator-reviewed request changed'):
            self.r.execute_reviewed(snapshot,self.typed(snapshot))
        self.assert_no_rollback()

    def test_original_publication_must_be_complete(self):
        path=self.original_dir/'journal.json'
        document=json.loads(path.read_bytes());document['status']='compensated'
        self.f.save(path,json.dumps(document).encode())
        with self.assertRaisesRegex(ValueError,'successful publication is missing'):
            self.review()
        self.assert_no_rollback()

    def test_current_candidate_must_still_match(self):
        self.f.save(self.o.g.path,self.f.old)
        with self.assertRaisesRegex(ValueError,'differs from reviewed baseline'):
            self.review()
        self.assertEqual(self.o.g.service.events,self.initial_events)
        self.assertEqual({x.name for x in (self.f.root/'operator').iterdir()},self.initial_permits)

    def test_cannot_rollback_original_successfully_twice(self):
        snapshot=self.review()
        self.assertEqual(self.r.execute_reviewed(snapshot,self.typed(snapshot))['status'],'complete')
        events=list(self.o.g.service.events)
        permits={x.name for x in (self.f.root/'operator').iterdir()}
        # Simulate an unrelated fixture put back at the candidate bytes.
        self.f.save(self.o.g.path,self.f.new)
        self.prepare_offer(job='d'*32);self.new_gate()
        with self.assertRaisesRegex(ValueError,'already been rolled back'):
            self.review()
        self.assertEqual(self.o.g.service.events,events)
        self.assertEqual({x.name for x in (self.f.root/'operator').iterdir()},permits)

    def test_changed_rollback_request_during_stop_cannot_restore(self):
        snapshot=self.review()
        original=self.o.g.service.stop_native
        def change():
            original()
            self.f.request(self.rollback_offer,note='Changed under the fence')
        self.o.g.service.stop_native=change
        result=self.r.execute_reviewed(snapshot,self.typed(snapshot))
        self.assertEqual(result['status'],'compensated')
        self.assertNotIn('candidate-written',result['history'])
        self.assertEqual(self.o.g.path.read_bytes(),self.f.new)
        self.assertFalse(self.o.g.backend.closed)

    def test_original_receipt_change_during_stop_cannot_restore(self):
        snapshot=self.review()
        original=self.o.g.service.stop_native
        def change():
            original()
            path=self.original_dir/'journal.json'
            document=json.loads(path.read_bytes());document['updated_at']+=1
            self.f.save(path,json.dumps(document).encode())
        self.o.g.service.stop_native=change
        result=self.r.execute_reviewed(snapshot,self.typed(snapshot))
        self.assertEqual(result['status'],'compensated')
        self.assertNotIn('candidate-written',result['history'])
        self.assertEqual(self.o.g.path.read_bytes(),self.f.new)

    def test_busy_preflight_defers_without_rollback_permit(self):
        snapshot=self.review()
        self.o.report.update(native_established=1,native_nonterminal=1,empty_at_observation=False)
        result=self.r.execute_reviewed(snapshot,self.typed(snapshot))
        self.assertEqual(result['status'],'deferred-preflight-active')
        self.assert_no_rollback()


if __name__ == '__main__':
    unittest.main()

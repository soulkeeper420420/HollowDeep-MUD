import unittest

import test_world_room_pilot as pilot_fixtures
import test_world_publish_lifecycle_observer as life_fixtures
import world_room_pilot as pilot
import world_room_gate as gate_module
import world_publish_transaction as tx
import world_publish_lifecycle_observer as lifecycle


class Fence:
    def __init__(self):
        self.closed = False
        self.events = []
        self.engage_ok = True
        self.release_raises = False

    def verified(self):
        return self.closed

    def engage(self):
        self.events.append('fence')
        if self.engage_ok:
            self.closed = True

    def release(self):
        self.events.append('reopen')
        self.closed = False
        if self.release_raises:
            raise RuntimeError('Ambiguous fixture reopen')


class Services:
    def __init__(self, life, fence):
        self.life, self.fence = life, fence
        self.events = []
        self.pid = 102
        self.stop_raises = False
        self.start_raises = False

    def stop_native(self):
        assert self.fence.closed
        self.events.append('stop')
        self.life.stop_fixture()
        if self.stop_raises:
            self.stop_raises = False
            raise RuntimeError('Fixture stop response lost')

    def start_native(self):
        assert self.fence.closed
        self.events.append('start')
        self.pid += 1
        self.life.restart_fixture(pid=self.pid)
        self.life.tokens[self.pid] = 1000 + self.pid
        if self.start_raises:
            self.start_raises=False
            raise RuntimeError('Fixture start response lost')


class GateTests(unittest.TestCase):
    def setUp(self):
        self.f = pilot_fixtures.RoomPilotTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.l = life_fixtures.LifecycleTests()
        self.l.setUp()
        self.addCleanup(self.l.doCleanups)
        self.backend = Fence()
        self.service = Services(self.l,self.backend)
        self.writer_ok = True
        self.reject = set()
        self.runtime_calls = []
        self.on_probe = None
        self.path = self.f.root/'world'/pilot.TARGET
        self.peer = self.f.root/'world'/'rooms/r01006'
        self.f.save(self.peer,b'unrelated fixture')
        self.g = self.make_gate()

    def make_gate(self):
        return gate_module.RoomGate(
            observer=self.l.obs, fence_backend=self.backend, service=self.service,
            writers_quiescent=lambda:self.writer_ok, verify_visible_room=self.probe,
            before_sha=self.f.binding['live_sha256'], after_sha=self.f.binding['candidate_sha256'])

    def probe(self,target,sha):
        self.assertEqual(target,pilot.TARGET)
        self.assertTrue(self.backend.closed)
        self.runtime_calls.append(sha)
        visible = pilot.ADDITION in self.path.read_bytes()
        expected_visible = sha == self.f.binding['candidate_sha256']
        # Synthetic marker verifier: a production callback must use actual
        # private native gameplay and close its connection before returning.
        self.assertEqual(visible,expected_visible)
        self.assertEqual(pilot.digest(self.path.read_bytes()),sha)
        if self.on_probe:
            self.on_probe()
        return sha not in self.reject

    def execute(self,offer=None,action='publish'):
        f=self.f;offer=offer or f.offer
        f.request(offer)
        _,review=f.authorization(offer,action=action)
        return tx.execute(job=offer['id'],action=action,evidence=f.collect(action),
                          original_job=offer['original_job'],operator_dir=f.root/'operator',
                          state_dir=f.root/'state',native_lock_path=f.root/'lock'/'native-update.lock',
                          world=f.root/'world',operator_uid=f.uid,target_uid=f.uid,target_gid=f.gid,
                          target_mode=0o600,allowlist={pilot.TARGET},gate=self.g,clock=f.clock,
                          revalidate=review)

    def test_publish_and_separately_authorized_restore(self):
        f=self.f
        self.assertEqual(self.execute()['status'],'complete')
        self.assertEqual(self.path.read_bytes(),f.new)
        self.assertEqual(self.service.events,['stop','start'])
        self.assertEqual(self.backend.events,['fence','reopen'])
        self.assertEqual(self.runtime_calls,[f.binding['candidate_sha256']])
        # A separate operator transaction uses a fresh observer/pin, not a
        # previous transaction's successful runtime verification.
        self.l.obs=lifecycle.LifecycleObserver(
            expected_sha=self.l.sha,runner=self.l.runner,proc=self.l.procs.__getitem__,
            birth=self.l.tokens.__getitem__,hasher=lambda p:self.l.sha,
            running_hasher=lambda pid:self.l.sha,cgroup_check=lambda p:self.l.empty)
        self.g=self.make_gate()
        rollback=pilot.offer_for(binding=f.binding,job='c'*32,action='rollback',
                                  original_job=f.offer['id'],clock=f.clock)
        self.assertEqual(self.execute(rollback,'rollback')['status'],'complete')
        self.assertEqual(self.path.read_bytes(),f.old)
        self.assertEqual(self.peer.read_bytes(),b'unrelated fixture')
        self.assertEqual(self.runtime_calls,[f.binding['candidate_sha256'], f.binding['live_sha256']])
        self.assertFalse(self.backend.closed)

    def test_active_and_half_open_sessions_defer_without_stop(self):
        # One established and one half-open socket. Neither can be ignored.
        for state in ('ESTAB','SYN-RECV'):
            self.l.rows+=f'{state} 0 0 127.0.0.1:4040 127.0.0.1:60600\n'
        self.assertEqual(self.execute()['status'],'deferred-active')
        self.assertEqual(self.service.events,[])
        self.assertEqual(self.backend.events,['fence','reopen'])
        self.assertEqual(self.path.read_bytes(),self.f.old)

    def test_failed_candidate_probe_compensates_before_reopening(self):
        self.reject.add(self.f.binding['candidate_sha256'])
        result=self.execute()
        self.assertEqual(result['status'],'compensated')
        self.assertEqual(self.service.events,['stop','start','stop','start'])
        self.assertEqual(self.backend.events,['fence','reopen'])
        self.assertEqual(self.runtime_calls,[self.f.binding['candidate_sha256'],self.f.binding['live_sha256']])
        self.assertEqual(self.path.read_bytes(),self.f.old)

    def test_writer_proof_required_even_when_unit_stopped(self):
        self.writer_ok=False
        self.assertEqual(self.execute()['status'],'needs-operator')
        self.assertEqual(self.service.events,['stop'])
        self.assertEqual(self.path.read_bytes(),self.f.old)
        self.assertTrue(self.backend.closed)

    def test_failed_fence_never_stops_or_writes(self):
        self.backend.engage_ok=False
        self.assertEqual(self.execute()['status'],'needs-operator')
        self.assertEqual(self.service.events,[])
        self.assertEqual(self.path.read_bytes(),self.f.old)

    def test_lost_stop_reply_can_compensate_only_after_observing_dead_unit(self):
        self.service.stop_raises=True
        self.assertEqual(self.execute()['status'],'compensated')
        self.assertEqual(self.service.events,['stop','start'])
        self.assertEqual(self.path.read_bytes(),self.f.old)
        self.assertFalse(self.backend.closed)

    def test_lost_start_reply_can_compensate_after_verifying_new_process(self):
        self.service.start_raises=True
        self.assertEqual(self.execute()['status'],'compensated')
        self.assertEqual(self.service.events,['stop','start','stop','start'])
        self.assertEqual(self.path.read_bytes(),self.f.old)
        self.assertFalse(self.backend.closed)

    def test_failed_reopen_refences_and_does_not_compensate(self):
        self.backend.release_raises=True
        self.assertEqual(self.execute()['status'],'needs-operator')
        self.assertEqual(self.path.read_bytes(),self.f.new)
        self.assertEqual(self.service.events,['stop','start'])
        self.assertEqual(self.backend.events,['fence','reopen','fence'])
        self.assertTrue(self.backend.closed)
        with self.assertRaisesRegex(ValueError,'reopen already attempted'):
            self.g.reopen()
        with self.assertRaisesRegex(ValueError,'reopen already attempted'):
            self.g.stop()

    def test_bridge_identity_drift_during_probe_retains_fence(self):
        self.on_probe=lambda:self.l.tokens.__setitem__(102,self.l.tokens[102]+1)
        self.assertEqual(self.execute()['status'],'needs-operator')
        self.assertTrue(self.backend.closed)
        self.assertEqual(self.service.events,['stop','start'])
        self.assertEqual(self.path.read_bytes(),self.f.new)

    def test_stopping_requires_fence_and_no_connections(self):
        with self.assertRaisesRegex(ValueError,'fence or empty'):
            self.g.stop()
        self.g.fence();self.l.rows+='CLOSE-WAIT 0 0 127.0.0.1:4040 127.0.0.1:60600\n'
        with self.assertRaisesRegex(ValueError,'fence or empty'):
            self.g.stop()
        self.assertEqual(self.service.events,[])

    def test_fence_lost_during_empty_observation_refuses_stop(self):
        self.g.fence()
        running=self.g.connections
        def lose():
            count=running()
            self.backend.closed=False
            return count
        self.g.connections=lose
        with self.assertRaisesRegex(ValueError,'fence or empty'):
            self.g.stop()
        self.assertEqual(self.service.events,[])

    def test_runtime_scope_and_reopen_require_private_probe(self):
        self.g.fence();self.g.stop();self.g.start_private()
        with self.assertRaisesRegex(ValueError,'target not reviewed'):
            self.g.verify_runtime('rooms/r01006',self.f.binding['live_sha256'])
        with self.assertRaisesRegex(ValueError,'target not reviewed'):
            self.g.verify_runtime(pilot.TARGET,'f'*64)
        with self.assertRaisesRegex(ValueError,'in-game verification'):
            self.g.reopen()
        self.assertTrue(self.backend.closed)

    def test_unknown_or_inconsistent_connection_count_not_zero(self):
        self.g.is_serving()
        for report in ({}, {'nonterminal':0,'established':1},
                       {'nonterminal':False,'established':0}):
            self.l.obs.observe_current=lambda:report
            with self.assertRaisesRegex(ValueError,'Unknown native connection count'):
                self.g.connections()


if __name__ == '__main__':
    unittest.main()

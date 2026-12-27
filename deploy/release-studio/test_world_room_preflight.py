import copy
import os
import unittest

import test_world_room_pilot as fixtures
import world_room_pilot as pilot
import world_room_preflight as pre


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.RoomPilotTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        f = self.f
        pilot.project_offer(status_dir=f.root/'status', operator_uid=f.uid,
                            reader_gid=f.gid, offer=f.offer, binding=f.binding,
                            clock=f.clock)
        self.request = f.request()
        self.target = f.root/'world'/pilot.TARGET
        self.offer = f.root/'status'/'offer.json'
        self.report = {'schema': pre.HOST_SCHEMA, 'observed_at': f.now,
                       **{k: True for k in pre.HOST_VERIFIED},
                       'native_listeners': 1, 'native_established': 0,
                       'native_nonterminal': 0, 'empty_at_observation': True,
                       'writer_quiescence_verified': False, 'exact_target_approved': False,
                       'publication_authorized': False}

    def check(self, **changes):
        f = self.f
        args = dict(private_dir=f.root/'private', offer_dir=f.root/'status',
                    inbox=f.root/'inbox', world=f.root/'world', operator_uid=f.uid,
                    reader_gid=f.gid, web_uid=f.uid, target_uid=f.uid, target_gid=f.gid,
                    target_mode=0o600, layout=f.layout, catalog=lambda:f.catalog,
                    clock=f.clock, engine_sha=lambda:f.sha, host_check=self.host_check)
        args.update(changes)
        return pre.inspect(**args)

    def host_check(self, expected):
        self.assertEqual(expected, self.f.sha)
        return copy.deepcopy(self.report)

    def test_empty_observation_creates_no_permit_or_world_write(self):
        before = self.target.stat()
        report = self.check()
        self.assertTrue(report['empty_at_observation'])
        self.assertTrue(report['admin_request_verified'])
        self.assertTrue(report['live_baseline_verified'])
        for flag in ('writer_quiescence_verified', 'exact_target_approved', 'publication_authorized'):
            self.assertFalse(report[flag])
        self.assertEqual(self.target.read_bytes(), self.f.old)
        self.assertEqual(self.target.stat().st_ino, before.st_ino)
        for directory in ('operator', 'state', 'lock'):
            self.assertEqual(list((self.f.root/directory).iterdir()), [])
        self.assertNotIn('Reviewed', str(report))
        self.assertNotIn(self.f.offer['before_sha256'], str(report))

    def test_active_or_nonterminal_connections_are_never_ready_to_write(self):
        for established in (0, 1):
            self.report.update(native_established=established, native_nonterminal=1,
                               empty_at_observation=False)
            report = self.check()
            self.assertEqual(report['native_established'], established)
            self.assertFalse(report['empty_at_observation'])
            self.assertFalse(report['publication_authorized'])

    def test_exact_target_must_match(self):
        self.f.save(self.target, self.f.new)
        with self.assertRaisesRegex(ValueError, 'differs from reviewed baseline'):
            self.check()

    def test_changed_target_during_observation(self):
        def change(expected):
            self.f.save(self.target, self.f.new)
            return self.host_check(expected)
        with self.assertRaisesRegex(ValueError, 'changed during preflight'):
            self.check(host_check=change)

    def test_same_bytes_at_replaced_inode_still_rejected(self):
        def change(expected):
            replacement = self.target.with_name('fixture-replacement')
            self.f.save(replacement, self.f.old)
            replacement.replace(self.target)
            return self.host_check(expected)
        with self.assertRaisesRegex(ValueError, 'changed during preflight'):
            self.check(host_check=change)

    def test_changed_valid_request_during_observation(self):
        def change(expected):
            self.f.request(note='Different note')
            return self.host_check(expected)
        with self.assertRaisesRegex(ValueError, 'offer or request changed'):
            self.check(host_check=change)

    def test_missing_or_expired_request(self):
        self.request.unlink()
        with self.assertRaises(FileNotFoundError):
            self.check()
        self.f.request()
        self.f.now = self.f.offer['expires_at']
        with self.assertRaises(ValueError):
            self.check()

    def test_writeable_or_linked_offer_refused(self):
        self.offer.chmod(0o666)
        with self.assertRaisesRegex(ValueError, 'Unprotected operator offer'):
            self.check()
        self.offer.chmod(0o640)
        os.link(self.offer, self.f.root/'alias')
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_request_action_refused(self):
        self.f.request(confirmation='ROLLBACK ROOM 1005')
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_engine_and_incomplete_host_evidence(self):
        with self.assertRaisesRegex(ValueError, 'Native executable changed'):
            self.check(engine_sha=lambda:'9'*64)
        self.report['native_executable_verified'] = False
        with self.assertRaisesRegex(ValueError, 'Host readiness evidence'):
            self.check()

    def test_connection_report_inconsistent_or_claims_authority(self):
        self.report['native_nonterminal'] = 1
        with self.assertRaisesRegex(ValueError, 'Inconsistent host connection'):
            self.check()
        self.report.update(native_nonterminal=0, publication_authorized=True)
        with self.assertRaisesRegex(ValueError, 'Host readiness evidence'):
            self.check()

    def test_missing_or_stale_host_observation_refused(self):
        for value in (None, self.f.now - 61, self.f.now + 1):
            self.report['observed_at'] = value
            with self.assertRaisesRegex(ValueError, 'observation is missing or stale'):
                self.check()

    def test_production_defaults_refuse_fixture_paths(self):
        with self.assertRaisesRegex(ValueError, 'fixed paths and separate identities'):
            self.check(engine_sha=None, host_check=None)


if __name__ == '__main__':
    unittest.main()

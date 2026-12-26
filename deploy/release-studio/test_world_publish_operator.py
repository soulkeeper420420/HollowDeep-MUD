"""Operator permit and private status projection tests using disposable fixtures."""
import copy
import json
import os
import unittest
from pathlib import Path
from test_world_publish_transaction import TransactionTests
import world_publish_operator as op
import world_publish_transaction as tx


class OperatorTests(TransactionTests):
    # Inherited tests intentionally disabled here: tested in the coordinator suite.
    def setUp(self):
        super().setUp()
        self.status = self.root / 'status'
        self.status.mkdir(mode=0o750)
        self.status.chmod(0o750)

    def issue(self, action='publish', job=None, original=None, **overrides):
        b = self.binding
        before, after = b['live_sha256'], b['candidate_sha256']
        if action == 'rollback': before, after = after, before
        args = dict(operator_dir=self.operator, operator_uid=os.geteuid(), job=job or self.job,
                    action=action, expected_binding=copy.deepcopy(b), original_job=original,
                    confirmation=f"{action.upper()} {b['target']} {before} {after}",
                    allowlist={b['target']}, clock=lambda:self.now,
                    recollect=lambda:(b,self.old,self.new))
        args.update(overrides)
        return op.issue_permit(**args)

    def projection(self, **overrides):
        args = dict(state_dir=self.state,status_dir=self.status,job=self.job,
                    operator_uid=os.geteuid(),reader_gid=os.getegid())
        args.update(overrides)
        return op.project_status(**args)

    def test_operator_round_trip(self):
        self.issue()
        out = self.run_tx()
        self.assertEqual(out['status'],'complete')
        p = self.projection()
        self.assertEqual(p,tx.maintenance_projection(out))
        self.assertEqual(json.loads((self.status/'status.json').read_text()),p)
        self.assertEqual((self.status/'status.json').stat().st_mode&0o777,0o640)
        self.issue(action='rollback',job='b'*32,original=self.job)
        self.assertEqual(self.run_tx('b'*32,'rollback',self.job)['status'],'complete')
        self.assertEqual(self.projection(job='b'*32)['action'],'rollback')
        self.assertEqual(self.path.read_bytes(),self.old)

    def test_full_digest_confirmation_required(self):
        for confirmation in ('PUBLISH '+self.binding['target'], 'publish '+self.binding['target'], ''):
            with self.assertRaises(ValueError):self.issue(confirmation=confirmation)
        self.assertEqual(list(self.operator.iterdir()),[])

    def test_stale_or_altered_evidence_refused(self):
        self.binding['expires_at']=self.now
        with self.assertRaises(ValueError):self.issue()
        self.binding['expires_at']=self.now+600
        with self.assertRaises(ValueError):self.issue(recollect=lambda:(self.binding,self.old,b'altered'))
        self.assertEqual(list(self.operator.iterdir()),[])

    def test_permit_exclusive_and_bounded(self):
        self.binding['expires_at']=self.now+30
        p=self.issue(ttl=200)
        self.assertEqual(p['expires_at'],self.now+30)
        with self.assertRaises(FileExistsError):self.issue()
        with self.assertRaises(ValueError):self.issue(job='b'*32,ttl=301)

    def test_unsafe_monitor_refused(self):
        self.issue();self.run_tx()
        outside=self.root/'outside';outside.write_text('unchanged')
        dest=self.status/'status.json'
        dest.symlink_to(outside)
        with self.assertRaises(ValueError):self.projection()
        self.assertEqual(outside.read_text(),'unchanged')
        dest.unlink()
        self.status.chmod(0o770)
        with self.assertRaises(ValueError):self.projection()
        self.status.chmod(0o750)
        dest.write_text('old');dest.chmod(0o666)
        with self.assertRaises(ValueError):self.projection()
        self.assertEqual(dest.read_text(),'old')

    def test_monitor_cannot_project_untrusted_job_or_doc(self):
        self.issue();self.run_tx()
        path=self.state/self.job/'journal.json'
        doc=json.loads(path.read_text());doc['id']='b'*32;path.write_text(json.dumps(doc))
        with self.assertRaises(ValueError):self.projection()
        self.assertFalse((self.status/'status.json').exists())


if __name__=='__main__':
    tests=unittest.TestSuite(OperatorTests(n) for n in (
        'test_operator_round_trip','test_full_digest_confirmation_required',
        'test_stale_or_altered_evidence_refused','test_permit_exclusive_and_bounded',
        'test_unsafe_monitor_refused','test_monitor_cannot_project_untrusted_job_or_doc'))
    result=unittest.TextTestRunner(verbosity=2).run(tests)
    raise SystemExit(not result.wasSuccessful())

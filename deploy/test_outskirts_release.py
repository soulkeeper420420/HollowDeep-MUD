#!/usr/bin/env python3
"""Offline receipt-gate tests; never access the actual native realm."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import activate_outskirts as release


def digest(data):
    return hashlib.sha256(data).hexdigest()


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.candidate=self.root/"candidate"
        self.candidate.mkdir()
        self.receipt=self.root/"result.json"
        rows,_=release.coast.encounters()
        self.manifest={"rows":rows,"access":{key:[] for key in release.coast.ENTRANCES}}
        self.pin="a"*64
        self.record=release.receipt_for(self.pin,self.manifest)
        self.save()
        for obj,name,kwargs in (
            (release.coast,"verify",dict(return_value=self.manifest)),
            (release.support,"protected_dir",dict(return_value=None)),
            (release.support,"regular",dict(side_effect=lambda path:path.read_bytes())),
        ):
            mock=patch.object(obj,name,**kwargs)
            mock.start()
            self.addCleanup(mock.stop)

    def save(self):
        raw=json.dumps(self.record,sort_keys=True).encode()
        self.receipt.write_bytes(raw)
        self.receipt_pin=digest(raw)

    def verify(self):
        return release.verify(self.root,self.candidate,self.receipt,self.pin,self.receipt_pin)

    def test_exact_private_receipt(self):
        self.assertEqual(self.verify(),self.manifest)
        release.coast.verify.assert_called_once_with(self.root,self.candidate,self.pin)

    def test_wrong_reviewed_hash(self):
        self.receipt_pin="b"*64
        with self.assertRaisesRegex(ValueError,"does not prove"):
            self.verify()

    def test_partial_or_wrong_replay(self):
        original=dict(self.record)
        for changes in (
            {"status":"failed"},
            {"manifest":"b"*64},
            {"binary":"c"*64},
            {"test":"portable-outskirts"},
            {"routes":["dunes","marsh","piers"]},
            {"rooms":20},
            {"checks":["natural-pack"]},
            {"checks":original["checks"]+["single-respawn"]},
        ):
            with self.subTest(changes=changes):
                self.record={**original,**changes}
                self.save()
                with self.assertRaisesRegex(ValueError,"does not prove"):
                    self.verify()

    def test_bad_pin_rejected_before_world_read(self):
        self.pin="not-a-sha"
        with self.assertRaisesRegex(ValueError,"reviewed SHA"):
            self.verify()
        release.coast.verify.assert_not_called()

    def test_candidate_drift_rejected(self):
        release.coast.verify.side_effect=ValueError("Candidate mismatch")
        with self.assertRaisesRegex(ValueError,"Candidate mismatch"):
            self.verify()

    def test_receipt_drift_rejected(self):
        original=self.receipt.read_bytes()
        release.support.regular.side_effect=[original,b"changed"]
        with self.assertRaisesRegex(ValueError,"receipt changed"):
            self.verify()


if __name__=="__main__":
    unittest.main()

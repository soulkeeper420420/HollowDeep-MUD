#!/usr/bin/env python3
"""Offline combined-release guards and synthetic collection replay checks.

These fixtures never run or access the live server.
"""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import activate_outskirts_combined as release
import replay_outskirts_combined as replay


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class CombinedGate(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.world=root/"world"
        self.rooms=root/"rooms"
        self.engine=root/"engine"
        for folder in (self.world,self.rooms,self.engine):
            folder.mkdir()
        self.parent=root/"parent.json"
        self.receipt=root/"result.json"
        self.pins=("a"*64,"b"*64)
        rows,_=release.coast.encounters()
        world_targets={release.coast.path(n) for n,_ in release.coast.ENTRANCES.values()}
        world_targets|={release.coast.path(n) for n in range(release.coast.FIRST,release.coast.END)}
        world_targets.add(release.coast.TABLE)
        self.geometry={"binary":release.coast.ENGINE,
                       "access":{key:[] for key in release.coast.ENTRANCES},
                       "rows":rows,
                       "baseline":{k:None for k in world_targets},
                       "candidate":{k:"c"*64 for k in world_targets}}
        self.native={"baseline":{k:release.coast.ENGINE for k in release.book.TARGETS},
                     "candidate":{k:"d"*64 for k in release.book.TARGETS},
                     "registry_sha256":"e"*64}
        raw=json.dumps(self.native).encode()
        (self.engine/"manifest.json").write_bytes(raw)
        self.engine_pin=digest(raw)
        for obj,name,kwargs in (
            (release.coast,"verify",dict(return_value=self.geometry)),
            (release.book,"verify",dict(return_value=self.native)),
            (release.support,"protected_dir",dict(return_value=None)),
            (release.support,"regular",dict(side_effect=lambda path:path.read_bytes())),
        ):
            mock=patch.object(obj,name,**kwargs)
            mock.start()
            self.addCleanup(mock.stop)

    def review(self):
        return release.review(self.world,self.parent,self.pins[0],
                              self.rooms,self.pins[1],self.engine,self.engine_pin)

    def test_exact_combined_candidate(self):
        checked=self.review()
        targets=release.target_manifest(checked)
        self.assertEqual(len(targets["candidate"]),29)
        self.assertEqual(targets["candidate"][release.coast.BINARY],"d"*64)
        self.assertEqual(targets["baseline"][release.coast.BINARY],release.coast.ENGINE)
        self.assertEqual(len(checked["world"]["rows"]),21)

    def test_incompatible_world_predecessor(self):
        self.geometry["binary"]="f"*64
        with self.assertRaisesRegex(ValueError,"Incompatible"):
            self.review()

    def test_wrong_engine_pin(self):
        self.engine_pin="0"*64
        with self.assertRaisesRegex(ValueError,"checksum mismatch"):
            self.review()
        release.book.verify.assert_not_called()

    def test_overlapping_target_refused(self):
        self.geometry["candidate"][release.coast.BINARY]="d"*64
        with self.assertRaisesRegex(ValueError,"Incompatible"):
            self.review()

    def test_world_candidate_alias_refused(self):
        alias=self.world.parent/"alias"
        alias.symlink_to(self.rooms,target_is_directory=True)
        self.rooms=alias
        with self.assertRaisesRegex(ValueError,"canonical private"):
            self.review()

    def test_receipt_is_bound_to_both_candidates(self):
        checked=self.review()
        exact=release.receipt_for(checked)
        for changes in ({},{"binary":"0"*64},{"world_manifest":"0"*64},
                        {"engine_manifest":"0"*64},{"parent_manifest":"0"*64},
                        {"registry":"0"*64},{"test":"outskirts"},
                        {"checks":["natural-pack"]},{"rooms":20}):
            with self.subTest(changes=changes):
                raw=json.dumps({**exact,**changes}).encode()
                self.receipt.write_bytes(raw)
                if changes:
                    with self.assertRaisesRegex(ValueError,"receipt differs"):
                        release.verify_receipt(checked,self.receipt,digest(raw))
                else:
                    release.verify_receipt(checked,self.receipt,digest(raw))


class CollectionTest(unittest.TestCase):
    def test_book_roundtrip_and_tamper(self):
        for count in (18,29):
            kills=[0]*count
            drops=[0]*count
            kills[0]=1
            drops[0]=1
            raw=replay.encode(kills,drops)
            self.assertEqual(len(raw),4*(2+2*count))
            self.assertEqual(replay.decode(raw,count),(tuple(kills),tuple(drops)))
            changed=bytearray(raw)
            changed[4]^=1
            with self.assertRaises(ValueError):
                replay.decode(changed,count)

    def test_synthetic_legacy_book_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"hollowdeep-data").mkdir()
            with patch.object(replay.os,"chown"):
                observer=replay.Collections(root)
            class Client:
                def command(self,command,expected):
                    if " hopper" in command or " brassback" in command:
                        return str(expected)+"\n  No equipment recorded yet."
                    return str(expected)
            hero=owner=Client()
            observer.observe("before",hero,owner)
            kills=[0]*29
            kills[0]=1
            observer.new.write_bytes(replay.encode(kills,[0]*29))
            observer.observe("wander",hero,owner)
            kills[2]=1
            observer.new.write_bytes(replay.encode(kills,[0]*29))
            observer.observe("guardian",hero,owner)
            observer.observe("restart",hero,owner)
            observer.observe("respawn",hero,owner)
            observer.finish()
            observer.legacy.write_bytes(b"bad")
            with self.assertRaisesRegex(AssertionError,"original book"):
                observer.finish()


if __name__=="__main__":
    unittest.main()

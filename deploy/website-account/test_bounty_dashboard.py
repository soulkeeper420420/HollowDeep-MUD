"""Generation isolation, C writer/decoder, broker and authenticated HTTP replay."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from bounty_snapshot import decode_bounty, validate_bounty, bounty_snapshot, MAX_BOUNTY
from map_snapshot import SnapshotError, RetiredLink, open_map_dir
from map_broker import serve_connection
from map_wire import send_frame, read_frame, MAX_REQUEST, MAX_REPLY
from test_linked_map import A, B, private
import test_character_profile as profile_fixture

BOUNTY = dict(recorded=1798488000, completed=5, reputation=30, active_id=1, progress=6,
              required=6, rank="Hunter", title="Rats in the Ruins")
RAW = b"HDBOUNTY1 1798488000 5 30 1 6 6 48756e746572 5261747320696e20746865205275696e73\n"

class BountySnapshot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.directory = Path(self.tmp.name)
        private(self.directory / "id-explorer", f"HDID1 {A}\n\n".encode())
        self.path = self.directory / (A + ".bounty")
        private(self.path, RAW)
        self.fd = open_map_dir(self.directory, os.geteuid())
    def tearDown(self):
        os.close(self.fd)
        self.tmp.cleanup()
    def test_schema(self):
        self.assertEqual(decode_bounty(RAW), BOUNTY)
        self.assertEqual(bounty_snapshot(self.fd, "Explorer", A, os.geteuid()), BOUNTY)
        empty = decode_bounty(b"HDBOUNTY1 1 0 0 0 0 0 4170706c6963616e74 -\n")
        self.assertEqual(empty["rank"], "Applicant")
        self.assertEqual(empty["active_id"], 0)
        for bad in (RAW[:-1], RAW+b"x\n", RAW.replace(b"5 30", b"5 4"),
                    RAW.replace(b"1 6 6", b"10 6 6"), RAW.replace(b"1 6 6", b"0 6 6"),
                    RAW.replace(b"1 6 6", b"1 7 6"), RAW.replace(b"48756e746572", b"4e6f76696365"),
                    RAW.replace(b"5261747320696e20746865205275696e73", b"00"),
                    b"x"*MAX_BOUNTY):
            with self.subTest(bad=bad[:40]), self.assertRaises(SnapshotError):
                decode_bounty(bad)
        for extra in ("password", "generation", "raw_receipts"):
            with self.assertRaises(SnapshotError):
                validate_bounty(dict(BOUNTY, **{extra: "forbidden"}))
        with self.assertRaises(SnapshotError):
            validate_bounty(dict(BOUNTY, completed=True))
    def test_generation_and_unsafe_files(self):
        self.path.chmod(0o644)
        with self.assertRaises(SnapshotError):
            bounty_snapshot(self.fd,"Explorer",A,os.geteuid())
        self.path.unlink()
        self.assertIsNone(bounty_snapshot(self.fd,"Explorer",A,os.geteuid()))
        other=self.directory/"other";private(other,RAW)
        self.path.symlink_to(other)
        with self.assertRaises(OSError):
            bounty_snapshot(self.fd,"Explorer",A,os.geteuid())
        self.path.unlink();os.link(other,self.path)
        with self.assertRaises(SnapshotError):
            bounty_snapshot(self.fd,"Explorer",A,os.geteuid())
        self.path.unlink();private(self.path,RAW)
        private(self.directory/"id-explorer",f"HDID1 {B}\n\n".encode())
        with self.assertRaises(RetiredLink):
            bounty_snapshot(self.fd,"Explorer",A,os.geteuid())
        self.assertIsNone(bounty_snapshot(self.fd,"Explorer",B,os.geteuid()))
    def test_retire_during_read(self):
        import bounty_snapshot as module
        read=module.read_file
        def changed(dirfd,filename,uid,limit):
            result=read(dirfd,filename,uid,limit)
            private(self.directory/"id-explorer",f"HDID1 {B}\n\n".encode())
            return result
        with patch.object(module,"read_file",side_effect=changed),self.assertRaises(RetiredLink):
            bounty_snapshot(self.fd,"Explorer",A,os.geteuid())
    def test_kernel_peer_and_version(self):
        uid=os.geteuid()
        if uid<=0:self.skipTest("non-root test runner required")
        def exchange(version,website_uid,key=A):
            listener,client=socket.socketpair()
            try:
                client.settimeout(2)
                send_frame(client, {"v":version,"character":"Explorer","generation":key},MAX_REQUEST)
                serve_connection(listener,self.fd,uid+1,website_uid)
                listener.close()
                try:return read_frame(client,MAX_REPLY)
                except (OSError,ValueError):return None
            finally:listener.close();client.close()
        with patch("map_broker.bounty_snapshot",return_value=BOUNTY) as reader:
            self.assertEqual(exchange(3,uid),{"status":"ok","bounty":BOUNTY})
            reader.assert_called_once_with(self.fd,"Explorer",A,uid+1)
            reader.reset_mock()
            self.assertIsNone(exchange(3,uid+2))
            self.assertIsNone(exchange(5,uid))
            self.assertIsNone(exchange(3,uid,"../escape"))
            reader.assert_not_called()
            reader.return_value=None
            self.assertEqual(exchange(3,uid),{"status":"not-recorded"})
    def test_exact_source_stage(self):
        import sys
        root=Path(__file__).resolve().parents[2]
        sys.path.insert(0,str(root/"deploy/account-map"))
        try:
            from stage_bounty_projection import stage, PINS, HOOK
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);source=base/"native";source.mkdir();output=base/"staged"
            for name in PINS:
                (source/name).write_bytes((root/"engine/extensions"/name).read_bytes())
            self.assertEqual(len(stage(source,output)),4)
            core=(source/"hollowdeep_bounty.c").read_bytes()
            self.assertEqual((output/"hollowdeep_bounty.c").read_bytes(),core+HOOK)
            (source/"hollowdeep_bounty.c").write_bytes(core+b"/* different */")
            with self.assertRaises(ValueError):stage(source,base/"refused")
            self.assertFalse((base/"refused").exists())
            with self.assertRaises(ValueError):stage(source,source/"inside")
    def test_native_writer_to_decoder(self):
        root=Path(__file__).resolve().parents[2]
        source=root/"deploy/account-map"
        with tempfile.TemporaryDirectory() as d:
            directory=Path(d);binary=directory/"writer";maps=directory/"maps";maps.mkdir(mode=0o700)
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2","-I",str(root/"engine/extensions"),
                            str(source/"test_account_bounty.c"),str(source/"account_identity.c"),
                            str(source/"account_map.c"),"-o",str(binary)],check=True)
            key=subprocess.check_output([str(binary),str(maps)],text=True).strip()
            fd=open_map_dir(maps,os.geteuid())
            try:self.assertEqual(bounty_snapshot(fd,"Explorer",key,os.geteuid()),BOUNTY)
            finally:os.close(fd)

class BountyHTTP(unittest.TestCase):
    tearDown=profile_fixture.ProfileHTTP.tearDown
    call=profile_fixture.ProfileHTTP.call
    def setUp(self):
        profile_fixture.ProfileHTTP.setUp(self)
        self.bounty_calls=[]
        def fetch(name,generation):
            self.bounty_calls.append((name,generation))
            if generation!=self.current:return {"status":"not-current"}
            if generation==B:return {"status":"not-recorded"}
            return {"status":"ok","bounty":dict(BOUNTY,title="<script> native contract")}
        self.state["server"].bounty_fetcher=fetch
    def test_profile_card_auth_and_escape(self):
        self.assertEqual(self.call("profile",None)[0],403)
        self.assertEqual(self.call("profile",2)[0],403)
        self.assertEqual(self.bounty_calls,[])
        status,body,headers=self.call("profile")
        self.assertEqual(status,200)
        self.assertIn("Hunter’s Guild and bounties",body)
        self.assertIn("Ready to claim",body)
        self.assertIn("&lt;script&gt; native contract",body)
        self.assertNotIn("<script>",body)
        self.assertNotIn(A,body)
        self.assertEqual(self.bounty_calls,[("Explorer",A)])
        self.assertEqual(self.call("profile",1)[0],409)
        self.current=B
        status,body,_=self.call("profile",1)
        self.assertEqual(status,200)
        self.assertNotIn("native contract",body)
    def test_missing_bad_disabled_and_retired(self):
        for data,needle in (({"status":"not-recorded"},"No bounty summary recorded"),
                            ({"status":"unavailable"},"Bounty progress is temporarily unavailable"),
                            ({"status":"ok","bounty":dict(BOUNTY,required=0)},"Bounty progress is temporarily unavailable")):
            self.state["server"].bounty_fetcher=lambda *_:data
            status,body,_=self.call("profile")
            self.assertEqual(status,200);self.assertIn(needle,body);self.assertIn("Character statistics",body)
        self.state["server"].bounty_fetcher=lambda *_:{"status":"not-current"}
        status,body,_=self.call("profile")
        self.assertEqual(status,409);self.assertNotIn("Character statistics",body)
        self.state["server"].bounty_fetcher=None
        status,body,_=self.call("profile")
        self.assertEqual(status,200);self.assertNotIn("Hunter’s Guild",body)

if __name__=="__main__":unittest.main()

import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from profession_snapshot import decode_profession, validate_profession, profession_snapshot, progress
from map_snapshot import SnapshotError, RetiredLink, open_map_dir
from map_broker import serve_connection
from map_wire import read_frame,send_frame,MAX_REPLY,MAX_REQUEST
from test_linked_map import A,B,private
import test_character_profile as fixture

PROFESSION=dict(recorded=1798488000,state=1,fishing=5,foraging=15,cooking=225)
RAW=b"HDPROFESSION1 1798488000 1 5 15 225\n"
class Snapshot(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.directory=Path(self.tmp.name)
        private(self.directory/"id-explorer",f"HDID1 {A}\n\n".encode())
        self.path=self.directory/(A+".profession");private(self.path,RAW)
        self.fd=open_map_dir(self.directory,os.geteuid())
    def tearDown(self):
        os.close(self.fd);self.tmp.cleanup()
    def test_schema_curve(self):
        self.assertEqual(decode_profession(RAW),PROFESSION)
        for count,level in ((0,1),(4,1),(5,2),(14,2),(15,3),(224,9),(225,10),(0xffffffff,10)):
            self.assertTrue(progress(count).startswith(f"Level {level} "))
        self.assertEqual(progress(5),"Level 2 · 5/15 successful actions")
        for bad in (RAW[:-1],RAW+b"x\n",RAW.replace(b"1 5",b"3 5"),RAW.replace(b"225",b"4294967296"),b"HDPROFESSION1 1 1 0 0 0\n"):
            with self.assertRaises(SnapshotError):decode_profession(bad)
        with self.assertRaises(SnapshotError):validate_profession(dict(PROFESSION,receipt="secret"))
    def test_retirement(self):
        self.assertEqual(profession_snapshot(self.fd,"Explorer",A,os.geteuid()),PROFESSION)
        self.path.chmod(0o644)
        with self.assertRaises(SnapshotError):profession_snapshot(self.fd,"Explorer",A,os.geteuid())
        self.path.chmod(0o600)
        import profession_snapshot as module
        original=module.read_file
        def retire(*args):
            data=original(*args);private(self.directory/"id-explorer",f"HDID1 {B}\n\n".encode());return data
        with patch.object(module,"read_file",side_effect=retire),self.assertRaises(RetiredLink):
            profession_snapshot(self.fd,"Explorer",A,os.geteuid())
        self.assertIsNone(profession_snapshot(self.fd,"Explorer",B,os.geteuid()))
    def test_kernel_protocol5(self):
        uid=os.geteuid()
        if uid<=0:self.skipTest("non-root test runner required")
        def exchange(version,website_uid):
            listener,client=socket.socketpair()
            try:
                client.settimeout(2);send_frame(client,{"v":version,"character":"Explorer","generation":A},MAX_REQUEST)
                serve_connection(listener,self.fd,uid+1,website_uid);listener.close()
                try:return read_frame(client,MAX_REPLY)
                except (OSError,ValueError):return None
            finally:listener.close();client.close()
        with patch("map_broker.profession_snapshot",return_value=PROFESSION) as reader:
            self.assertEqual(exchange(5,uid),{"status":"ok","profession":PROFESSION})
            reader.assert_called_once_with(self.fd,"Explorer",A,uid+1)
            reader.reset_mock();self.assertIsNone(exchange(5,uid+2));self.assertIsNone(exchange(6,uid));reader.assert_not_called()
    def test_c_writer(self):
        root=Path(__file__).resolve().parents[2];source=root/"deploy/account-map"
        with tempfile.TemporaryDirectory() as d:
            directory=Path(d);binary=directory/"writer";maps=directory/"maps";maps.mkdir(mode=0o700)
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",
                            "-I",str(root/"deploy/provisions/native"),
                            str(source/"test_account_profession.c"),str(source/"account_identity.c"),
                            str(source/"account_map.c"),"-o",str(binary)],check=True)
            key=subprocess.check_output([str(binary),str(maps)],text=True).strip()
            fd=open_map_dir(maps,os.geteuid())
            try:self.assertEqual(profession_snapshot(fd,"Explorer",key,os.geteuid()),PROFESSION)
            finally:os.close(fd)
class HTTP(unittest.TestCase):
    tearDown=fixture.ProfileHTTP.tearDown
    call=fixture.ProfileHTTP.call
    def setUp(self):
        fixture.ProfileHTTP.setUp(self);self.calls=[]
        def fetch(name,gen):
            self.calls.append((name,gen))
            if gen!=self.current:return {"status":"not-current"}
            return {"status":"ok","profession":PROFESSION}
        self.state["server"].profession_fetcher=fetch
    def test_private_progress(self):
        self.assertEqual(self.call("profile",None)[0],403);self.assertEqual(self.call("profile",2)[0],403)
        self.assertEqual(self.calls,[])
        status,body,_=self.call("profile");self.assertEqual(status,200)
        self.assertIn("Level 2 · 5/15",body);self.assertIn("Level 3 · 15/30",body);self.assertIn("Level 10 (mastery)",body)
        self.assertNotIn(A,body);self.assertEqual(self.calls,[("Explorer",A)])
        self.assertEqual(self.call("profile",1)[0],409)
        self.state["server"].profession_fetcher=lambda *_:{"status":"ok","profession":dict(recorded=1,state=2,fishing=0,foraging=0,cooking=0)}
        self.assertIn("Level 1 · 0/5",self.call("profile")[1])
        self.state["server"].profession_fetcher=lambda *_:{"status":"not-recorded"}
        self.assertNotIn("Level 1 · 0/5",self.call("profile")[1])
        self.state["server"].profession_fetcher=lambda *_:{"status":"not-current"}
        status,body,_=self.call("profile");self.assertEqual(status,409);self.assertNotIn("Character statistics",body)

if __name__=="__main__":unittest.main()

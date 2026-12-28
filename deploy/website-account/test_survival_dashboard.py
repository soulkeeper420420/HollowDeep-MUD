import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from survival_snapshot import decode_survival, validate_survival, survival_snapshot, reserve_text, MAX_SURVIVAL
from map_snapshot import SnapshotError, RetiredLink, open_map_dir
from map_broker import serve_connection
from map_wire import read_frame,send_frame,MAX_REPLY,MAX_REQUEST
from test_linked_map import A,B,private
import test_character_profile as fixture

SURVIVAL=dict(recorded=1798488000,state=1,food=1800,water=0,food_empty=0,water_empty=1,gather_wait=179)
RAW=b"HDSURVIVAL1 1798488000 1 1800 0 0 1 179\n"

class Snapshot(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.directory=Path(self.tmp.name)
        private(self.directory/"id-explorer",f"HDID1 {A}\n\n".encode())
        self.path=self.directory/(A+".survival");private(self.path,RAW)
        self.fd=open_map_dir(self.directory,os.geteuid())
    def tearDown(self):
        os.close(self.fd);self.tmp.cleanup()
    def test_schema_and_balance(self):
        self.assertEqual(decode_survival(RAW),SURVIVAL)
        self.assertEqual(survival_snapshot(self.fd,"Explorer",A,os.geteuid()),SURVIVAL)
        for status in (2,3,4):
            self.assertEqual(decode_survival(f"HDSURVIVAL1 1 {status} 0 0 0 0 0\n".encode())["state"],status)
        for bad in (RAW[:-1],RAW+b"extra\n",RAW.replace(b"179\n",b"181\n"),RAW.replace(b"1 1800",b"3 1800"),
                    RAW.replace(b"1800 0 0 1",b"1800 0 1 1"),RAW.replace(b"1800",b"3601"),b"x"*MAX_SURVIVAL):
            with self.assertRaises(SnapshotError):decode_survival(bad)
        with self.assertRaises(SnapshotError):validate_survival(dict(SURVIVAL,raw="secret"))
        self.assertEqual(reserve_text(3600,3600,0),"10.00/10 (normal)")
        self.assertEqual(reserve_text(1,3600,0),"<0.01/10 (low)")
        self.assertEqual(reserve_text(900,3600,0),"2.50/10 (low)")
        self.assertEqual(reserve_text(0,2700,1),"0.00/10 (empty; 14m 59s grace)")
        self.assertEqual(reserve_text(0,2700,900),"0.00/10 (critical)")
    def test_io_and_retirement(self):
        self.path.chmod(0o644)
        with self.assertRaises(SnapshotError):survival_snapshot(self.fd,"Explorer",A,os.geteuid())
        self.path.unlink();self.assertIsNone(survival_snapshot(self.fd,"Explorer",A,os.geteuid()))
        private(self.path,RAW)
        import survival_snapshot as module
        original=module.read_file
        def retire(*args):
            data=original(*args);private(self.directory/"id-explorer",f"HDID1 {B}\n\n".encode());return data
        with patch.object(module,"read_file",side_effect=retire),self.assertRaises(RetiredLink):
            survival_snapshot(self.fd,"Explorer",A,os.geteuid())
        self.assertIsNone(survival_snapshot(self.fd,"Explorer",B,os.geteuid()))
    def test_kernel_protocol4(self):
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
        with patch("map_broker.survival_snapshot",return_value=SURVIVAL) as reader:
            self.assertEqual(exchange(4,uid),{"status":"ok","survival":SURVIVAL})
            reader.assert_called_once_with(self.fd,"Explorer",A,uid+1)
            reader.reset_mock();self.assertIsNone(exchange(4,uid+2));self.assertIsNone(exchange(6,uid));reader.assert_not_called()
    def test_c_writer_and_decoder(self):
        root=Path(__file__).resolve().parents[2];source=root/"deploy/account-map"
        with tempfile.TemporaryDirectory() as d:
            directory=Path(d);binary=directory/"writer";maps=directory/"maps";maps.mkdir(mode=0o700)
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",
                            "-I",str(root/"deploy/provisions"),"-I",str(root/"deploy/provisions/native"),
                            str(source/"test_account_survival.c"),str(source/"account_identity.c"),
                            str(source/"account_map.c"),"-o",str(binary)],check=True)
            key=subprocess.check_output([str(binary),str(maps)],text=True).strip()
            fd=open_map_dir(maps,os.geteuid())
            try:self.assertEqual(survival_snapshot(fd,"Explorer",key,os.geteuid()),SURVIVAL)
            finally:os.close(fd)

class HTTP(unittest.TestCase):
    tearDown=fixture.ProfileHTTP.tearDown
    call=fixture.ProfileHTTP.call
    def setUp(self):
        fixture.ProfileHTTP.setUp(self);self.calls=[]
        def fetch(name,gen):
            self.calls.append((name,gen))
            if gen!=self.current:return {"status":"not-current"}
            return {"status":"ok","survival":SURVIVAL}
        self.state["server"].survival_fetcher=fetch
    def test_snapshot_only(self):
        self.assertEqual(self.call("profile",None)[0],403)
        self.assertEqual(self.call("profile",2)[0],403);self.assertEqual(self.calls,[])
        status,body,_=self.call("profile")
        self.assertEqual(status,200);self.assertIn("5.00/10 (normal)",body)
        self.assertIn("14m 59s grace",body);self.assertIn("2m 59s online remaining",body)
        self.assertNotIn(A,body);self.assertEqual(self.calls,[("Explorer",A)])
        self.assertEqual(self.call("profile",1)[0],409)
        for state,wanted in ((2,"not been recorded"),(3,"paused or unavailable"),(4,"exempt")):
            self.state["server"].survival_fetcher=lambda *_:{"status":"ok","survival":dict(recorded=1,state=state,food=0,water=0,food_empty=0,water_empty=0,gather_wait=0)}
            status,body,_=self.call("profile");self.assertEqual(status,200);self.assertIn(wanted,body);self.assertNotIn("0.00/10",body)
        self.state["server"].survival_fetcher=lambda *_:{"status":"not-current"}
        status,body,_=self.call("profile");self.assertEqual(status,409);self.assertNotIn("Character statistics",body)
        self.state["server"].survival_fetcher=None
        self.assertNotIn("Survival and gathering",self.call("profile")[1])

if __name__=="__main__":unittest.main()

import ctypes
import http.client
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import threading
import unittest
from urllib.parse import urlencode
from store import Store, password_hash
from service import make_server, trusted_proof, COOKIE, PREFIX

class Accounts(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.clock=1000
        self.store=Store(Path(self.tmp.name)/"accounts.sqlite3",lambda:self.clock)
        self.a=self.store.register("Explorer", "web-password-1")
        self.b=self.store.register("Ranger", "web-password-2")
        self._a=self.store.create_session(self.a)
        self._b=self.store.create_session(self.b)
    def tearDown(self):
        self.store.db.close();self.tmp.cleanup()
    def test_native_generation_and_one_time_pair(self):
        s=self.store
        self.assertEqual(s.authenticate("EXPLORER","web-password-1"),self.a)
        self.assertIsNone(s.authenticate("Explorer","web-password-2"))
        self.assertIsNone(s.register("EXPLORER","web-password-1"))
        self.assertIsNone(s.register("abc","ab"))
        c=s.start_pair(self.a,self._a);self.assertIsNotNone(c)
        self.assertIsNone(s.start_pair(self.a,self._b))
        self.assertFalse(s.native_proof(c,"invalid","Explorer"))
        self.assertTrue(s.native_proof(c,"a"*32,"Explorer"))
        self.assertFalse(s.native_proof(c,"b"*32,"Ranger"))
        self.assertIsNone(s.candidate(self.a,self._b))
        self.assertIsNone(s.candidate(self.b,self._b))
        self.assertFalse(s.confirm(self.a,self._b))
        self.assertEqual(s.candidate(self.a,self._a),"Explorer")
        self.assertIsNone(s.link(self.a))
        self.assertTrue(s.confirm(self.a,self._a))
        self.assertFalse(s.confirm(self.a,self._a))
        self.assertEqual(s.link(self.a),"Explorer")
        c2=s.start_pair(self.b,self._b)
        self.assertFalse(s.native_proof(c2,"a"*32,"Explorer"))
        # Same visible character name does not prove same generation.
        self.assertTrue(s.native_proof(c2,"b"*32,"Explorer"))
        self.assertTrue(s.confirm(self.b,self._b))
        self.assertEqual(s.link(self.b),"Explorer")
    def test_registration_limits_and_legacy_login(self):
        s=self.store
        self.assertIsNone(s.register("toosmall","ab"))
        self.assertIsNone(s.register("toolong","x"*17))
        three=s.register("three","a7Z")
        sixteen=s.register("sixteen","A1b2C3d4E5f6G7h8")
        self.assertIsNotNone(three)
        self.assertIsNotNone(sixteen)
        self.assertEqual(s.authenticate("three","a7Z"),three)
        self.assertEqual(s.authenticate("sixteen","A1b2C3d4E5f6G7h8"),sixteen)
        self.assertIsNone(s.authenticate("sixteen","A1b2C3d4E5f6G7h"))
        # Seed a synthetic old-policy row exactly as the previous store did.
        old_password="old-policy-website-password-is-long"
        salt=os.urandom(16)
        legacy=s.db.execute("INSERT INTO users(name,salt,password) VALUES(?,?,?)",("legacy",salt,password_hash(old_password,salt))).lastrowid
        self.assertEqual(s.authenticate("legacy",old_password),legacy)
        self.assertIsNone(s.authenticate("legacy",old_password[:16]))
        self.assertIsNone(s.register("legacy2",old_password))
    def test_expiry_logout_replacement_and_restart(self):
        s=self.store
        c=s.start_pair(self.a,self._a);self.clock+=600
        self.assertFalse(s.native_proof(c,"a"*32,"Explorer"))
        c=s.start_pair(self.a,self._a);d=s.start_pair(self.a,self._a)
        self.assertFalse(s.native_proof(c,"a"*32,"Explorer"))
        self.assertTrue(s.native_proof(d,"a"*32,"Explorer"))
        s.logout(self._a)
        self.assertFalse(s.confirm(self.a,self._a))
        self._a=s.create_session(self.a);c=s.start_pair(self.a,self._a)
        self.assertTrue(s.native_proof(c,"a"*32,"Explorer"))
        self.assertTrue(s.confirm(self.a,self._a))
        s.db.close();self.store=Store(Path(self.tmp.name)/"accounts.sqlite3",lambda:self.clock)
        self.assertEqual(self.store.link(self.a),"Explorer")
        data=(Path(self.tmp.name)/"accounts.sqlite3").read_bytes()
        self.assertNotIn(b"web-password-1",data)
        self.assertNotIn(c.encode(),data)
    @unittest.skipIf(os.environ.get("HD_WEB_SKIP_SOCKET_TEST")=="1","Local sandbox prohibits Unix datagrams; required in CI")
    def test_kernel_authenticated_native_datagram(self):
        p=Path(self.tmp.name);lib=p/"pair.so"
        subprocess.run([os.environ.get("CC","cc"),"-shared","-fPIC","-Wall","-Wextra","-Werror",
          str(Path(__file__).with_name("native_pair.c")),"-o",str(lib)],check=True)
        fn=ctypes.CDLL(str(lib)).hd_web_native_pair;fn.argtypes=[ctypes.c_char_p]*4;fn.restype=ctypes.c_int
        path=p/"pair.sock";sock=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM|socket.SOCK_NONBLOCK)
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1);sock.bind(str(path))
        try:
            c=self.store.start_pair(self.a,self._a)
            def send(code,gen=b"a"*32,name=b"Explorer"):
                return fn(code.encode(),gen,name,os.fsencode(path))
            self.assertFalse(send(c,b"../bad"))
            self.assertTrue(send(c))
            self.assertTrue(trusted_proof(sock,self.store,os.getuid()+1))
            self.assertIsNone(self.store.candidate(self.a,self._a))
            self.assertTrue(send(c));self.assertTrue(trusted_proof(sock,self.store,os.getuid()))
            self.assertEqual(self.store.candidate(self.a,self._a),"Explorer")
            self.assertFalse(trusted_proof(sock,self.store,os.getuid()))
        finally:sock.close()

class Http(unittest.TestCase):
    def test_separate_website_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            # The service uses one DB connection and one event loop; create both
            # on the server thread, then drive real HTTP from the test thread.
            ready=threading.Event();state={}
            def serve():
                store=Store(Path(tmp)/"web.sqlite3")
                server=make_server(store,"https://www.hollowdeepmud.com")
                state.update(server=server,port=server.server_port);ready.set()
                server.serve_forever();server.server_close();store.db.close()
            thread=threading.Thread(target=serve);thread.start();self.assertTrue(ready.wait(5))
            try:
                cookie=""
                def call(method,path,fields=None,origin="https://www.hollowdeepmud.com"):
                    nonlocal cookie
                    conn=http.client.HTTPConnection("127.0.0.1",state["port"],timeout=10)
                    headers={"X-Real-IP":"127.0.0.1","Cookie":cookie,"Origin":origin}
                    body=None
                    if fields is not None:
                        body=urlencode(fields);headers["Content-Type"]="application/x-www-form-urlencoded"
                    conn.request(method,path,body,headers);r=conn.getresponse();text=r.read().decode()
                    self.assertEqual(r.getheader("Referrer-Policy"),"same-origin")
                    sc=r.getheader("Set-Cookie")
                    if sc:cookie=sc.split(";",1)[0]
                    result=r.status,text,sc;r.close();conn.close();return result
                status,body,sc=call("GET",PREFIX+"register")
                self.assertEqual(status,200);self.assertIn("Website password",body)
                self.assertEqual(body.count('minlength="3" maxlength="16"'),2)
                self.assertIn("Secure",sc);self.assertIn("HttpOnly",sc);self.assertIn("SameSite=Strict",sc)
                old=cookie;csrf=re.search(r'name="csrf" value="([^"]+)"',body)[1]
                fields={"csrf":csrf,"name":"newplayer","password":"a7Z","confirm":"a7Z"}
                self.assertEqual(call("POST",PREFIX+"register",fields,"https://evil.example")[0],403)
                self.assertEqual(call("POST",PREFIX+"register",fields,"null")[0],403)
                self.assertEqual(call("POST",PREFIX+"register",dict(fields,csrf="bad"))[0],403)
                self.assertEqual(call("POST",PREFIX+"register",fields)[0],303)
                self.assertNotEqual(cookie,old)
                st,body,_=call("GET",PREFIX);self.assertEqual(st,200);self.assertIn("does not connect you to the MUD",body)
                self.assertIn("Generate link code",body);csrf=re.search(r'name="csrf" value="([^"]+)"',body)[1]
                st,body,_=call("POST",PREFIX+"pair",{"csrf":csrf});self.assertEqual(st,200)
                self.assertRegex(body,r"weblink [0-9a-f]{32}")
                self.assertNotIn("weblink ",call("GET",PREFIX)[1])
                self.assertEqual(call("POST",PREFIX+"logout",{"csrf":csrf})[0],303)
                body=call("GET",PREFIX)[1]
                self.assertIn("Website sign in",body)
                self.assertIn('minlength="3" maxlength="128"',body)
                csrf=re.search(r'name="csrf" value="([^"]+)"',body)[1]
                self.assertEqual(call("POST",PREFIX+"login",{"csrf":csrf,"name":"newplayer","password":"wrong-password-value"})[0],400)
                self.assertEqual(call("POST",PREFIX+"login",{"csrf":csrf,"name":"newplayer","password":"a7Z"})[0],303)
                self.assertIn("newplayer",call("GET",PREFIX)[1])
            finally:
                state["server"].shutdown();thread.join(5)

if __name__=="__main__":unittest.main()

import http.client
import json
import os
from pathlib import Path
import socket
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from map_snapshot import (decode_graph, snapshot, open_map_dir, SnapshotError, RetiredLink, known_route)
from map_broker import serve_connection
from map_wire import send_frame, read_frame, MAX_REQUEST, MAX_REPLY
from service import make_server, COOKIE, PREFIX
from store import Store

A="a"*32
B="b"*32
ORIGIN="https://www.hollowdeepmud.com"
GRAPH={"revision":3,"rooms":[{"id":1001,"name":"Oceancrest Fountain"},{"id":1002,"name":"Main Street"}],
       "links":[{"from":1001,"to":1002,"direction":"east"}]}
OTHER={"revision":1,"rooms":[{"id":7000,"name":"Private other character"}],"links":[]}
def encoded(graph):
    rows=[f"HDMAP1 {graph['revision']} {len(graph['rooms'])} {len(graph['links'])}"]
    rows.extend(f"R {r['id']} {r['name'].encode('ascii').hex()}" for r in graph["rooms"])
    rows.extend(f"L {e['from']} {e['to']} {e['direction'].encode('ascii').hex()}" for e in graph["links"])
    return ("\n".join(rows)+"\n").encode("ascii")
def private(path,data):
    path.write_bytes(data)
    path.chmod(0o600)

class Snapshot(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.directory=Path(self.tmp.name);self.directory.chmod(0o700)
        private(self.directory/"id-explorer",f"HDID1 {A}\n\n".encode())
        private(self.directory/(A+".map"),encoded(GRAPH))
        self.fd=open_map_dir(self.directory,os.geteuid())
    def tearDown(self):
        os.close(self.fd);self.tmp.cleanup()
    def test_snapshot_and_direction(self):
        self.assertEqual(snapshot(self.fd,"Explorer",A,os.geteuid()),GRAPH)
        self.assertEqual(known_route(GRAPH,1001,1002),GRAPH["links"])
        self.assertIsNone(known_route(GRAPH,1002,1001))
        self.assertIsNone(known_route(GRAPH,1001,999))
        self.assertEqual(known_route(GRAPH,1001,1001),[])
    def test_lifecycle(self):
        with self.assertRaises(RetiredLink):snapshot(self.fd,"Explorer",B,os.geteuid())
        private(self.directory/"id-explorer",f"HDID1 {B}\n\n".encode())
        with self.assertRaises(RetiredLink):snapshot(self.fd,"Explorer",A,os.geteuid())
        self.assertEqual(snapshot(self.fd,"Explorer",B,os.geteuid()),{"revision":0,"rooms":[],"links":[]})
        (self.directory/"id-explorer").unlink()
        with self.assertRaises(RetiredLink):snapshot(self.fd,"Explorer",B,os.geteuid())
    def test_identity_change_mid_read(self):
        import map_snapshot
        original=map_snapshot.read_file
        def changed(fd,name,uid,maximum):
            data=original(fd,name,uid,maximum)
            if name==A+".map":private(self.directory/"id-explorer",f"HDID1 {B}\n\n".encode())
            return data
        with patch("map_snapshot.read_file",side_effect=changed):
            with self.assertRaises(RetiredLink):snapshot(self.fd,"Explorer",A,os.geteuid())
    def test_corruption_and_permissions(self):
        for bad in (b"HDMAP1 2 1 0\nR 1 00\n",b"HDMAP1 2 1 1\nR 1 41\nL 1 2 6e\n",
                    b"HDMAP1 2 2 0\nR 1 41\nR 1 42\n",b"HDMAP1 2 1 0\nR 1 4A\n",
                    b"HDMAP1 2 1 0\nR 1 41",encoded(GRAPH)+b"EXTRA\n"):
            with self.assertRaises(SnapshotError):decode_graph(bad)
        p=self.directory/(A+".map")
        p.chmod(0o640)
        with self.assertRaises(SnapshotError):snapshot(self.fd,"Explorer",A,os.geteuid())
        p.unlink();p.symlink_to(self.directory/"id-explorer")
        with self.assertRaises(OSError):snapshot(self.fd,"Explorer",A,os.geteuid())
        p.unlink();os.mkfifo(p,0o600)
        with self.assertRaises(SnapshotError):snapshot(self.fd,"Explorer",A,os.geteuid())
    def test_max_graph(self):
        rooms=[{"id":i,"name":"Room "+str(i)} for i in range(1,4097)]
        edges=[]
        for n in range(4):
            for i in range(1,4097):
                if len(edges)==16000:break
                edges.append({"from":i,"to":(i+n)%4096+1,"direction":"path"+str(n)})
        graph={"revision":20096,"rooms":rooms,"links":edges}
        self.assertEqual(decode_graph(encoded(graph)),graph)
        self.assertIsNotNone(known_route(graph,1,4096))

    def test_actual_kernel_peer_rejection(self):
        # Actual Unix socket credentials are checked before a decoder is invoked.
        listener,client=socket.socketpair()
        try:
            with patch("map_broker.snapshot") as read:
                serve_connection(listener,self.fd,os.geteuid(),os.geteuid()+1)
                read.assert_not_called()
        finally:listener.close();client.close()

class HttpMap(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.ready=threading.Event();self.state={};self.calls=[];self.current=A
        def serve():
            store=Store(Path(self.temp.name)/"website.sqlite3")
            ids=[store.register(n,"test-password-long") for n in ("websitea","websiteb","websitec")]
            tokens=[store.create_session(i) for i in ids]
            # Same visible native name, two generations, third unlinked.
            for owner,token,gen in zip(ids,tokens,(A,B)):
                self.assertTrue(store.native_proof(store.start_pair(owner,token),gen,"Explorer"))
                self.assertTrue(store.confirm(owner,token))
            csrf=[store.session(token)[1] for token in tokens]
            def fetch(character,gen):
                self.calls.append((character,gen))
                if gen!=self.current:return {"status":"not-current"}
                return {"status":"ok","graph":GRAPH if gen==A else OTHER}
            server=make_server(store,ORIGIN,map_fetcher=fetch)
            self.state.update(server=server,port=server.server_port,tokens=tokens,csrf=csrf,store=store)
            self.ready.set();server.serve_forever();server.server_close();store.db.close()
        self.thread=threading.Thread(target=serve);self.thread.start();self.assertTrue(self.ready.wait(10))
    def tearDown(self):
        self.state["server"].shutdown();self.thread.join(5);self.temp.cleanup()
    def call(self,action,who=0,fields=None,view=None,origin=ORIGIN):
        c=http.client.HTTPConnection("127.0.0.1",self.state["port"],timeout=10)
        h={"X-Real-IP":"127.0.0.1","Origin":origin};body=None
        if who is not None:
            h["Cookie"]=COOKIE+"="+self.state["tokens"][who]
            h["X-HD-Map-View"]=self.state["csrf"][who] if view is None else view
        if fields is not None:
            h["Content-Type"]="application/x-www-form-urlencoded"
            body=urlencode(dict(fields,csrf=self.state["csrf"][who]))
        try:
            c.request("GET" if fields is None else "POST",PREFIX+action,body,h);r=c.getresponse()
            result=r.status,r.read().decode(),dict(r.getheaders());self.assertEqual(r.getheader("Cache-Control"),"no-store");return result
        finally:c.close()
    def test_private_map_access(self):
        self.assertEqual(self.call("map-data",None)[0],401)
        self.assertEqual(self.call("map-data",2)[0],403)
        self.assertEqual(self.call("map-data",1,view=self.state["csrf"][0])[0],403)
        self.assertEqual(self.calls,[])
        s,b,h=self.call("map");self.assertEqual(s,200);self.assertIn("Character atlas",b);self.assertNotIn(A,b);self.assertIn("script-src 'self'",h["Content-Security-Policy"])
        s,b,_=self.call("map-data");self.assertEqual(s,200);self.assertEqual(json.loads(b)["graph"],GRAPH);self.assertNotIn(A,b)
        self.assertEqual(self.calls,[("Explorer",A)])
        self.assertEqual(self.call("map-data?character=Other")[0],404)
        self.assertEqual(self.call("map-data",1)[0],409)
        self.current=B
        self.assertEqual(self.call("map-data",0)[0],409)
        s,b,_=self.call("map-data",1);self.assertEqual(s,200);self.assertEqual(json.loads(b)["graph"],OTHER);self.assertNotIn("Oceancrest",b);self.assertNotIn(B,b)
    def test_bookmarks_and_direction(self):
        self.assertEqual(self.call("map-marker",fields={"label":"Fountain","room":"9999","note":"unknown"})[0],400)
        self.assertEqual(self.call("map-marker",fields={"label":"Fountain","room":"1001","note":"Water"},origin="https://foreign.example")[0],403)
        s,b,_=self.call("map-marker",fields={"label":"<img src=x>","room":"1001","note":"Water"})
        self.assertEqual(s,200);marker=json.loads(b)["bookmarks"][0];self.assertEqual(marker["label"],"<img src=x>")
        self.assertEqual(self.call("map-route",fields={"label":"Reverse path","room":"1002","destination":"1001"})[0],400)
        self.assertEqual(self.call("map-route",fields={"label":"Main Street","room":"1001","destination":"1002"})[0],200)
        self.current=B
        self.assertEqual(json.loads(self.call("map-data",1)[1])["bookmarks"],[])
        self.assertEqual(self.call("map-delete",1,fields={"id":str(marker["id"])})[0],400)
        self.assertEqual(self.call("map-delete",0,fields={"id":str(marker["id"])})[0],409)
        self.current=A
        self.assertEqual(len(json.loads(self.call("map-data",0)[1])["bookmarks"]),2)
        self.assertEqual(self.call("map-delete",0,fields={"id":str(marker["id"])})[0],200)
        self.assertEqual(len(json.loads(self.call("map-data",0)[1])["bookmarks"]),1)
    def test_store_persistence(self):
        self.assertEqual(self.call("map-marker",fields={"label":"Keep me","room":"1001","note":""})[0],200)
        db=Store(Path(self.temp.name)/"website.sqlite3")
        try:
            session=db.session(self.state["tokens"][0])
            self.assertEqual(db.map_bookmarks(session[0],self.state["tokens"][0])[0]["label"],"Keep me")
        finally:db.db.close()

if __name__=="__main__":unittest.main()

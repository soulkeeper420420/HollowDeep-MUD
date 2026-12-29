"""Combined native snapshot / broker / web rehearsal using synthetic accounts only.

Default mode tests the real native writer and all decoders without privilege.
--distinct-uids additionally drives the real Unix broker and HTTP service under
separate disposable numeric UIDs. Intended for an isolated Linux CI runner.
No systemd services, existing user accounts, production paths or data are used.
"""
import argparse
import http.client
import json
import os
from pathlib import Path
import socket
import shutil
import subprocess
import sys
import tempfile
import threading
from map_snapshot import open_map_dir, snapshot, RetiredLink, SnapshotError
from profile_snapshot import profile_snapshot
from bounty_snapshot import bounty_snapshot
from survival_snapshot import survival_snapshot
from profession_snapshot import profession_snapshot
from map_broker import serve_connection
from map_fetch import fetch_map, fetch_profile, fetch_bounty, fetch_survival, fetch_profession
from map_wire import read_frame, send_frame, MAX_REQUEST, MAX_REPLY
from service import make_server, COOKIE
from store import Store

NATIVE, WEB = 65534, 65533
ORIGIN = "https://www.hollowdeepmud.com"
HERE = Path(__file__).resolve().parent
READERS = (snapshot, profile_snapshot, bounty_snapshot, survival_snapshot, profession_snapshot)
FETCHERS = (fetch_map, fetch_profile, fetch_bounty, fetch_survival, fetch_profession)

def compile_writer(binary):
    root=HERE.parent/"account-map"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",
                    "-I",str(HERE.parent.parent/"engine/extensions"),"-I",str(HERE.parent/"provisions"),"-I",str(HERE.parent/"provisions/native"),
                    *[str(root/p) for p in ("test_dashboard_bundle.c","account_identity.c","account_map.c")],
                    "-o",str(binary)],check=True)

def check_native(path, old, second, new=None):
    fd=open_map_dir(path,os.geteuid())
    try:
        def read(reader,name,key):
            return reader(fd,name,key,os.geteuid())
        if new is None:
            a=[read(r,"Explorer",old) for r in READERS]
            assert a[0]["links"][0]["direction"]=="east"
            assert a[1]["stats"]["experience"]==123456
            assert a[2]["title"]=="Rats in the Ruins" and a[2]["standing"]==[10,0,20] and a[2]["redeemed"]==33
            assert a[3]["food"]==1800
            assert a[4]["cooking"]==225
        else:
            for r in READERS:
                try:read(r,"Explorer",old)
                except RetiredLink:pass
                else:raise AssertionError("Retired generation accepted")
            assert read(snapshot,"Explorer",new)["rooms"]==[]
            assert all(read(r,"Explorer",new) is None for r in READERS[1:])
        b=[read(r,"Ranger",second) for r in READERS]
        assert b[0]["rooms"][0]["name"]=="Private ranger room"
        assert b[1]["stats"]["level"]==3 and b[2]["completed"]==0 and b[2]["standing"]==[0,0,0] and b[2]["redeemed"]==0
        assert b[3]["food"]==3600 and b[4]["state"]==2
    finally:os.close(fd)

def broker(path,fd):
    listener=socket.socket(fileno=fd);directory=open_map_dir(path,NATIVE)
    try:
        while True:
            conn,_=listener.accept()
            with conn:serve_connection(conn,directory,NATIVE,WEB)
    finally:os.close(directory);listener.close()

def website(directory,sock,old,second,new,faults=False):
    faults=bool(faults)
    directory=Path(directory)
    if sock:
        fetchers=[lambda name,key,f=f:f(sock,NATIVE,WEB,name,key) for f in FETCHERS]
        # The real website UID cannot read the native snapshot directory.
        try:os.listdir(directory.parent/"maps")
        except PermissionError:pass
        else:raise AssertionError("Website can read native files")
    else:
        # Unprivileged local rehearsal only: exercise actual decoders and HTTP
        # together. This deliberately does not claim kernel UID isolation.
        def read(name,key,reader,field):
            fd=open_map_dir(directory.parent/"maps",os.geteuid())
            try:
                data=reader(fd,name,key,os.geteuid())
                return {"status":"not-recorded"} if data is None else {"status":"ok",field:data}
            except RetiredLink:return {"status":"not-current"}
            except (OSError,SnapshotError):return {"status":"unavailable"}
            finally:os.close(fd)
        fetchers=[lambda name,key,r=r,k=k:read(name,key,r,k)
                  for r,k in zip(READERS,("graph","profile","bounty","survival","profession"))]
    for index,f in enumerate(fetchers):
        assert f("Ranger",old)=={"status":"not-current"}
        assert f("Ranger",second)["status"]=="ok"
        expected="not-current" if new else ("not-recorded" if faults and index==2 else ("unavailable" if faults and index==3 else "ok"))
        assert f("Explorer",old)["status"]==expected
    if new:
        assert fetchers[0]("Explorer",new)["graph"]["rooms"]==[]
        assert all(f("Explorer",new)=={"status":"not-recorded"} for f in fetchers[1:])
    ready=threading.Event();state={}
    def serve():
        store=Store(directory/"website.sqlite3")
        tokens_path=directory/"fixture-tokens.json"
        if new or faults:
            tokens=json.loads(tokens_path.read_text())
        else:
            owners=[store.register(n,"fixture-password") for n in ("explorerweb","rangerweb","unlinkedweb")]
            tokens=[store.create_session(u) for u in owners]
            for owner,token,key,name in zip(owners,tokens,(old,second),("Explorer","Ranger")):
                assert store.native_proof(store.start_pair(owner,token),key,name)
                assert store.confirm(owner,token)
            tokens_path.write_text(json.dumps(tokens));tokens_path.chmod(0o600)
        server=make_server(store,ORIGIN,map_fetcher=fetchers[0],profile_fetcher=fetchers[1],
                           bounty_fetcher=fetchers[2],survival_fetcher=fetchers[3],profession_fetcher=fetchers[4])
        state.update(server=server,tokens=tokens)
        ready.set();server.serve_forever();server.server_close();store.db.close()
    thread=threading.Thread(target=serve,daemon=True);thread.start();assert ready.wait(10)
    try:
        def profile(who):
            conn=http.client.HTTPConnection("127.0.0.1",state["server"].server_port,timeout=15)
            headers={"X-Real-IP":"127.0.0.1","Origin":ORIGIN}
            if who is not None:headers["Cookie"]=COOKIE+"="+state["tokens"][who]
            try:
                conn.request("GET","/website-account/profile",headers=headers)
                result=conn.getresponse();body=result.read().decode()
                assert result.getheader("Cache-Control")=="no-store"
                assert not any(k and k in body for k in (old,second,new))
                return result.status,body
            finally:conn.close()
        assert profile(None)[0]==403 and profile(2)[0]==403
        status,body=profile(0)
        if new:
            assert status==409 and "Character statistics" not in body and "Rats in the Ruins" not in body
        else:
            assert status==200
            labels=("123,456","a &lt;script&gt; test blade","Level 10 (mastery)")
            if faults:
                labels+=("No bounty summary recorded yet","Survival progress is temporarily unavailable")
                assert "Rats in the Ruins" not in body and "5.00/10 (normal)" not in body
            else:labels+=("Rats in the Ruins","5.00/10 (normal)","Brownhaven Ward","Trusted","Honored","Redeemed")
            for label in labels:assert label in body,label
        status,body=profile(1)
        assert status==200 and "ranger staff" in body and "10.00/10 (normal)" in body
        assert all(label not in body for label in ("123,456","test blade","Rats in the Ruins","Level 10 (mastery)","Trusted","Honored","Redeemed"))
    finally:state["server"].shutdown();thread.join(5)
    print("DASHBOARD_HTTP_OK", "retired" if new else ("faults" if faults else "current"),flush=True)

def run(distinct):
    if distinct and os.geteuid()!=0:raise SystemExit("Distinct-UID test requires isolated root CI runner")
    if not distinct and os.geteuid()==0:raise SystemExit("Use --distinct-uids as root")
    with tempfile.TemporaryDirectory(prefix="hd-dashboard-bundle-") as tmp:
        root=Path(tmp);maps=root/"maps";maps.mkdir(mode=0o700);binary=root/"writer"
        compile_writer(binary)
        if distinct:
            root.chmod(0o755);binary.chmod(0o755);os.chown(maps,NATIVE,NATIVE)
        identity=dict(user=NATIVE,group=NATIVE,extra_groups=[]) if distinct else {}
        def write(mode):
            return subprocess.check_output([str(binary),str(maps),mode],text=True,timeout=10,**identity).strip()
        old,second=write("create").split()
        web=root/"website";web.mkdir(mode=0o700)
        def with_faults(check):
            # Only private synthetic fixture records, never real snapshots.
            bounty=maps/(old+".bounty");saved=maps/(old+".bounty.test")
            survival=maps/(old+".survival")
            bounty.rename(saved);survival.chmod(0o644)
            try:check()
            finally:survival.chmod(0o600);saved.rename(bounty)
        if not distinct:
            check_native(maps,old,second);website(web,None,old,second,"")
            with_faults(lambda:website(web,None,old,second,"",True))
            new=write("retire");check_native(maps,old,second,new);website(web,None,old,second,new)
            print("DASHBOARD_NATIVE_BUNDLE_OK five writers and decoders, HTTP, isolation, retirement")
            return
        os.chown(web,WEB,WEB)
        # CI checkout parents may not be traversable by fixture UIDs.
        # Copy only the public Python/JS/CSS modules into our disposable root.
        staged=root/"app";staged.mkdir(mode=0o755);staged.chmod(0o755)
        for item in HERE.iterdir():
            if item.is_file() and item.suffix in (".py",".js",".css"):
                shutil.copyfile(item,staged/item.name);(staged/item.name).chmod(0o644)
        script=str(staged/Path(__file__).name)
        sock=root/"map.sock"
        listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        listener.bind(str(sock));os.chown(sock,NATIVE,WEB);sock.chmod(0o660);listener.listen(8)
        proc=subprocess.Popen([sys.executable,"-B",script,"--broker",str(maps),str(listener.fileno())],
                              pass_fds=(listener.fileno(),),**identity)
        listener.close()
        try:
            def check_web(new="",faults=""):
                subprocess.run([sys.executable,"-B",script,"--website",str(web),str(sock),old,second,new,faults],
                               user=WEB,group=WEB,extra_groups=[],check=True,timeout=90)
            # Even privileged root is not the configured website peer.
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as invalid:
                invalid.settimeout(3);invalid.connect(str(sock))
                try:
                    send_frame(invalid,{"v":2,"character":"Explorer","generation":old},MAX_REQUEST)
                    read_frame(invalid,MAX_REPLY)
                except (OSError,ValueError):pass
                else:raise AssertionError("Wrong peer received a reply")
            check_web();with_faults(lambda:check_web(faults="yes"));new=write("retire");check_web(new)
        finally:
            proc.terminate()
            try:proc.wait(5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        print("DASHBOARD_DISTINCT_UID_OK real native writer, broker v1-v5, HTTP, stale link")

if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--broker":broker(sys.argv[2],int(sys.argv[3]))
    elif len(sys.argv)>1 and sys.argv[1]=="--website":website(*sys.argv[2:])
    else:
        parser=argparse.ArgumentParser();parser.add_argument("--distinct-uids",action="store_true")
        run(parser.parse_args().distinct_uids)

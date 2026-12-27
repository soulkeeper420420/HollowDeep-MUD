#!/usr/bin/env python3
"""Test the original greeting transform and authenticated session counts."""
import argparse, importlib.util, os, re, secrets, subprocess, sys, tempfile, unittest
from pathlib import Path
from login_player_count import ANCHOR, COUNT, MARKER, digest, stage, transform

ROOT = Path(__file__).resolve().parents[1]
class LoginCountTests(unittest.TestCase):
    def test_exact_patch_only(self):
        raw=b'prefix\n'+ANCHOR+b'\n\tprint(fd, "Please enter name: ");\ntrailer'
        out=transform(raw)
        self.assertEqual(out.replace(COUNT,b'',1),raw)
        self.assertEqual(out.count(MARKER),1)
        self.assertIn(b'Ply[hd_slot].ply->fd == hd_slot',out)
        self.assertIn(b'hd_slot < Tablesize && hd_slot < PMAX',out)
        self.assertNotIn(b'Numplayers',COUNT)
        for bad in (raw.replace(ANCHOR,b'other'),raw+ANCHOR,out):
            with self.assertRaises(ValueError):transform(bad)
    def test_staging_never_overwrites(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);source=folder/'io.c';source.write_bytes(ANCHOR);out=folder/'candidate.c'
            with self.assertRaises(ValueError):stage(source,out,'0'*64)
            sha=stage(source,out,digest(ANCHOR))
            self.assertEqual(sha,digest(out.read_bytes()))
            self.assertEqual(source.read_bytes(),ANCHOR)
            with self.assertRaises(ValueError):stage(source,out,digest(ANCHOR))

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def native(archive):
    manage=load('hd_manage_login_test',ROOT/'engine/manage.py')
    runtime=load('hd_runtime_login_test',ROOT/'engine/tests/test_runtime.py')
    passwords=[secrets.token_hex(6),secrets.token_hex(6)]
    clients=[];process=None
    with tempfile.TemporaryDirectory(prefix='hd-login-count-fixture-') as temp:
        base=Path(temp);world=manage.prepare_archive(archive.resolve(),base/'world','Realmkeeper')
        io=world/manage.SOURCE_DIR/'io.c'
        original=io.read_bytes();io.write_bytes(transform(original))
        subprocess.run([sys.executable,str(ROOT/'engine/manage.py'),'build','--work',str(world)],check=True,timeout=240)
        exe=world/manage.SOURCE_DIR/'frp.new'
        assert exe.read_bytes()[:5]==b'\x7fELF\x01'
        port=runtime.available_port(None)
        with (base/'engine.log').open('wb') as log:
            try:
                process=subprocess.Popen([str(exe),str(port),'-r'],cwd=world,env={**os.environ,'HOLLOWDEEP_BIND':'127.0.0.1'},stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
                def open_expect(n):
                    c=runtime.connect(port,process,passwords);clients.append(c)
                    greeting=c.read_until('Please enter name: ',label='online-player greeting')
                    matches=re.findall(r'Players online: (\d+)\b',greeting)
                    if matches != [str(n)] or 'Gates of the Realm' not in greeting:
                        raise runtime.SmokeFailure(f'Expected {n} authenticated players in native greeting; received {matches}')
                    # Reinsert already-read text so the ordinary create/login helper can consume it.
                    c.pending=greeting+c.pending
                    return c
                hero=open_expect(0)
                idle=open_expect(0)
                hero.create('Countfirst',passwords[0])
                hero.command('look','The Tree of Life')
                friend=open_expect(1)
                friend.create('Countsecond',passwords[1])
                friend.command('look','The Tree of Life')
                observer=open_expect(2);observer.close()
                # The unauthenticated idle socket must not affect the count.
                friend.quit();open_expect(1).close()
                hero.quit();open_expect(0).close()
                idle.close()
                returning=open_expect(0);returning.login('Countfirst',passwords[0])
                open_expect(1).close();returning.quit();open_expect(0).close()
                print('LOGIN_PLAYER_COUNT_NATIVE_OK: 0, 1, 2, idle sockets excluded, logout and reconnect',flush=True)
            finally:
                for c in clients:c.close()
                runtime.stop(process)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path);a=p.parse_args()
    suite=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(LoginCountTests))
    if not suite.wasSuccessful():sys.exit(1)
    if a.archive:native(a.archive)

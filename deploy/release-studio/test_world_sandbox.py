"""Review-only queue, checksum, bounds, and native probe fixture tests."""
import hashlib,json,os,subprocess,tempfile,time,unittest
from pathlib import Path
import test_native_validator as f
import native_catalog as nc
import world_sandbox as w

def fixtures(layout):
    saved=f.LAYOUT;f.LAYOUT=layout
    try:
        mon=f.entity('monster',type=layout['monster_type'],level=1,hpcur=20,hpmax=20)
        item=f.entity('item',type=1,weight=1,value=10)
    finally:f.LAYOUT=saved
    return [('rooms/r00002',f.room(2)),('objmon/m00',bytes(1184)+mon+bytes(1184*98)),('objmon/o00',bytes(352)+item+bytes(352*98))]
def q(data,kind='native-bundle',target='',job='a'*32,now=None):
    return {'schema':w.SCHEMA,'id':job,'kind':kind,'target':target,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'submitted':int(time.time()) if now is None else now}
def make_job(inbox,req,data):
    d=inbox/req['id'];d.mkdir();(d/'request.json').write_text(json.dumps(req));(d/'payload').write_bytes(data)
class SandboxTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.layout=f.fixture_layout()
        self.data=f.pack(fixtures(self.layout))
    def test_plan_and_selected_native_paths(self):
        world=self.root/'world';world.mkdir()
        checks,empty,warnings=w.prepare(self.data,'native-bundle','',self.layout,world)
        self.assertEqual(checks,[('m',1),('o',1),('r',2)])
        self.assertEqual(empty,0);self.assertEqual((world/'rooms/r00002').read_bytes(),f.room(2))
        self.assertFalse((world/'player').exists())
    def test_fail_closed_format_planning_and_limits(self):
        for raw in [f.pack([('../rooms/r00002',f.room())]),f.pack([('world-review.json',f.manifest())]),f.pack([('objmon/o00',bytes(352*100))]),f.pack([(f'rooms/r{i:05d}',f.room(i)) for i in range(2,131)])]:
            world=self.root/'world';world.mkdir()
            with self.assertRaises(ValueError):w.prepare(raw,'native-bundle','',self.layout,world)
            self.assertEqual(list(world.iterdir()),[]);world.rmdir()
    def test_report_results_not_publication(self):
        seen=[]
        def fake(probe,world,kind,n,timeout):
            self.assertTrue((world/'rooms/r00002').exists());seen.append((kind,n))
            return 'passed' if kind!='m' else 'native loader failed'
        result=w.check(self.data,q(self.data),self.layout,self.root/'probe',fake)
        self.assertEqual(result['status'],'failed');self.assertEqual(result['passed'],2);self.assertEqual(len(seen),3)
        self.assertEqual(w.check(self.data,q(self.data),self.layout,self.root/'probe',lambda *a:'passed')['status'],'passed')
        result=w.check(self.data,q(self.data),self.layout,self.root/'probe',lambda *a:'confinement unavailable')
        self.assertEqual(result['attempted'],1);self.assertEqual(result['status'],'failed')
    def test_request_integrity_ttl_symlink(self):
        inbox=self.root/'inbox';inbox.mkdir();req=q(self.data);make_job(inbox,req,self.data)
        self.assertEqual(w.request(inbox,req['id'],req['submitted'])[1],self.data)
        with self.assertRaises(ValueError):w.request(inbox,req['id'],req['submitted']+901)
        p=inbox/req['id']/'payload';p.write_bytes(b'bad')
        with self.assertRaises(ValueError):w.request(inbox,req['id'],req['submitted'])
        p.unlink();p.symlink_to('/nonexistent')
        with self.assertRaises(OSError):w.request(inbox,req['id'],req['submitted'])
    def test_independent_receipts(self):
        inbox=self.root/'inbox';inbox.mkdir();state=self.root/'state';state.mkdir();code=self.root/'code';code.mkdir()
        (code/'native-layout.json').write_text(json.dumps(self.layout));probe=code/'world-load-probe';probe.write_bytes(b'fake probe')
        config={'engine_commit':'1'*40,'probe_sha256':hashlib.sha256(probe.read_bytes()).hexdigest(),'layout_sha256':nc.layout_fingerprint(self.layout)}
        (code/'probe.json').write_text(json.dumps(config))
        req=q(self.data);make_job(inbox,req,self.data)
        w.run(inbox,state,code,runner=lambda *a:'passed')
        receipt=json.loads((state/(req['id']+'.json')).read_text())
        self.assertEqual(receipt['status'],'passed');self.assertEqual(receipt['publication_class'],'review-only');self.assertEqual(receipt['sha256'],req['sha256'])
        req2=q(self.data,job='b'*32);make_job(inbox,req2,self.data)
        w.atomic(state,req2['id']+'.json',{'status':'processing','id':req2['id']})
        w.run(inbox,state,code,runner=lambda *a:self.fail('Unexpected retry'))
        self.assertEqual(json.loads((state/(req2['id']+'.json')).read_text())['status'],'interrupted')
        probe.write_bytes(b'changed')
        with self.assertRaises(RuntimeError):w.run(inbox,state,code)

def real_probe(probe,layout):
    with tempfile.TemporaryDirectory(prefix='hd-world-loader-fixtures-') as tmp:
        base=Path(tmp);world=base/'world';world.mkdir();(base/'outside').write_bytes(b'synthetic denied data')
        data=f.pack(fixtures(layout));checks,_,_=w.prepare(data,'native-bundle','',layout,world)
        check=subprocess.run([str(probe),'self-test'],cwd=world,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5)
        if check.returncode!=0 or check.stdout!=b'HD_WORLD_CONFINEMENT_OK\n':raise RuntimeError('Native probe confinement failed: '+str(check.returncode))
        for kind,n in checks:
            result=w.execute(probe,world,kind,n,3)
            if result!='passed':raise RuntimeError(f'Native synthetic {kind} load failed: {result}')
        if w.execute(probe,world,'r',3,3)=='passed':raise RuntimeError('Missing room passed native loader')
        high=layout['room_max']-1;(world/'rooms'/f'r{high:05d}').write_bytes(f.room(high))
        if w.execute(probe,world,'r',high,3)!='passed':raise RuntimeError('Highest supported room failed native loader')
        print('WORLD_PROBE_REAL_FIXTURES_OK room, monster, item, missing room, confined filesystem')
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--probe',type=Path);p.add_argument('--layout',type=Path)
    a=p.parse_args()
    if a.probe:
        assert a.layout;real_probe(a.probe.resolve(),json.loads(a.layout.read_text()))
    unittest.main(argv=['test_world_sandbox.py'])

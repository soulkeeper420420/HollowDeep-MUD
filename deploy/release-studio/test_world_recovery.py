"""Synthetic tests only: no production world or player data."""
import json, os, tempfile, time, unittest
from pathlib import Path
import native_catalog as nc
import test_native_validator as f
from test_world_sandbox import fixtures,q,make_job
import world_sandbox as ws
import world_recovery as r

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.now=int(time.time());self.layout=f.fixture_layout()
        self.inbox,self.state,self.vault,self.tests,self.receipts,self.world=[self.root/n for n in ('inbox','state','vault','tests','receipts','world')]
        for p in (self.inbox,self.state,self.vault,self.tests,self.receipts,self.world,self.world/'rooms',self.world/'objmon'):
            p.mkdir(mode=0o700)
        self.entries=dict(fixtures(self.layout));self.payload=f.pack(list(self.entries.items()));self.req=q(self.payload,now=self.now)
        make_job(self.tests,self.req,self.payload)
        self.pin={'layout_sha256':nc.layout_fingerprint(self.layout),'engine_commit':'1'*40,'probe_sha256':'2'*64}
        ws.atomic(self.receipts,'catalog.json',{'schema':ws.SCHEMA,'updated_at':self.now,'max_checks':128,**self.pin})
        self.test_receipt={'schema':ws.RECEIPT,'id':self.req['id'],'sha256':self.req['sha256'],'status':'passed','publication_class':'review-only','started_at':self.now,'attempted':3,'required':3,'passed':3,**self.pin}
        ws.atomic(self.receipts,self.req['id']+'.json',self.test_receipt)
        self.original=bytes(118400)
        (self.world/'objmon/m00').write_bytes(self.original)
        (self.world/'objmon/o00').write_bytes(self.entries['objmon/o00'])
    def queue(self,job,action='plan',**kw):
        doc={'id':job,'action':action,'schema':r.SCHEMA,'artifact':self.req['id'],'sha256':self.req['sha256'],'submitted':self.now,**kw}
        ws.atomic(self.inbox,job+'.json',doc)
    def run_job(self,job):
        r.run(self.inbox,self.state,self.vault,self.tests,self.receipts,self.world,self.layout,self.now)
        return json.loads((self.state/(job+'.json')).read_text())
    def plan(self):
        self.queue('b'*32);p=self.run_job('b'*32);self.assertEqual(p['status'],'planned');return p
    def backup(self,p,job='c'*32,**kw):
        fields={'plan_id':p['id'],'plan_sha256':p['plan_sha256'],'confirmation':'BACKUP '+p['id'][:8],**kw}
        self.queue(job,'backup',**fields);return self.run_job(job)
    def test_exact_backup_and_rehearsal(self):
        p=self.plan();self.assertEqual([x['operation'] for x in p['plan']['rows']],['replace','unchanged','new'])
        b=self.backup(p);self.assertEqual(b['status'],'backed-up',b);self.assertTrue(b['backup_verified']);self.assertTrue(b['rehearsal_verified'])
        dest=self.vault/b['id'];self.assertEqual((dest/'objmon/m00').read_bytes(),self.original)
        self.assertFalse((dest/'objmon/o00').exists());self.assertFalse((dest/'rooms/r00002').exists())
        self.assertFalse((self.world/'rooms/r00002').exists());self.assertEqual((self.world/'objmon/m00').read_bytes(),self.original)
        self.assertEqual((dest/'objmon/m00').stat().st_mode&0o777,0o600)
        self.assertEqual((dest/'manifest.json').stat().st_mode&0o777,0o600)
        self.assertEqual((dest.stat().st_mode)&0o777,0o700)
        self.assertEqual(self.backup(p,job='d'*32)['status'],'rejected')
        (dest/'objmon/m00').write_bytes(b'tampered')
        with self.assertRaises(ValueError):r.rehearse(dest,self.entries,p['plan']['rows'])
    def test_stale_changed_live_file(self):
        p=self.plan();(self.world/'rooms/r00002').write_bytes(f.room(2));self.assertEqual(self.backup(p)['status'],'rejected');self.assertEqual(list(self.vault.iterdir()),[])
    def test_expired_plan(self):
        p=self.plan();self.now+=1801
        ws.atomic(self.receipts,'catalog.json',{'schema':ws.SCHEMA,'updated_at':self.now,'max_checks':128,**self.pin})
        self.assertEqual(self.backup(p)['status'],'rejected')
    def test_confirmation_hash(self):
        p=self.plan();self.assertEqual(self.backup(p,confirmation='wrong')['status'],'rejected')
        self.assertEqual(self.backup(p,job='d'*32,plan_sha256='0'*64)['status'],'rejected')
    def test_links_and_wrong_size(self):
        target=self.world/'objmon/m00';target.unlink();target.symlink_to(self.world/'objmon/o00')
        self.queue('b'*32);self.assertEqual(self.run_job('b'*32)['status'],'rejected')
        target.unlink();os.link(self.world/'objmon/o00',target)
        self.queue('c'*32);self.assertEqual(self.run_job('c'*32)['status'],'rejected')
        target.unlink();target.write_bytes(b'bad')
        self.queue('d'*32);self.assertEqual(self.run_job('d'*32)['status'],'rejected')
    def test_bad_test_receipt(self):
        ws.atomic(self.receipts,self.req['id']+'.json',{**self.test_receipt,'status':'failed'})
        self.queue('b'*32);self.assertEqual(self.run_job('b'*32)['status'],'rejected')
    def test_bad_candidate_and_pin(self):
        (self.tests/self.req['id']/'payload').write_bytes(b'bad')
        self.queue('b'*32);self.assertEqual(self.run_job('b'*32)['status'],'rejected')
        (self.tests/self.req['id']/'payload').write_bytes(self.payload)
        ws.atomic(self.receipts,self.req['id']+'.json',{**self.test_receipt,'probe_sha256':'3'*64})
        self.queue('c'*32);self.assertEqual(self.run_job('c'*32)['status'],'rejected')
    def test_no_changes_no_copy(self):
        for path,raw in self.entries.items():(self.world/path).write_bytes(raw)
        p=self.plan();self.assertEqual(self.backup(p)['status'],'rejected')
    def test_malformed_request(self):
        self.queue('b'*32,action='restore');self.assertEqual(self.run_job('b'*32)['status'],'rejected')
        self.queue('c'*32,artifact='../player');self.assertEqual(self.run_job('c'*32)['status'],'rejected')
    def test_vault_permission(self):
        p=self.plan();self.vault.chmod(0o750);self.assertEqual(self.backup(p)['status'],'rejected')

if __name__=='__main__':unittest.main()

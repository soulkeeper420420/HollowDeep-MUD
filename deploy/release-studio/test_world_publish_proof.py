"""Synthetic full-chain evidence, publication and rollback tests."""
import copy
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
import native_catalog as nc
import test_native_validator as f
import world_recovery as r
import world_sandbox as ws
import world_publish_proof as p
from test_world_sandbox import q, make_job

class PublicationProofTests(unittest.TestCase):
    def setup_chain(self, kind='room', *, new_file=False, two_slots=False, bundle=False):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.now=int(time.time());self.layout=f.fixture_layout()
        self.test_inbox,self.test_state,self.recovery_inbox,self.recovery_state,self.vault,self.world=[
            self.root/n for n in ('test-input','test-state','recovery-input','recovery-state','vault','world')]
        for d in (self.test_inbox,self.test_state,self.recovery_inbox,self.recovery_state,self.vault,self.world,self.world/'rooms',self.world/'objmon'):
            d.mkdir(mode=0o700)
        if kind=='room':
            self.target='rooms/r00002';self.old=f.room();self.new=f.room(destination=3);native='native-room'
        else:
            rec='monster' if kind=='monster' else 'item';width=1184 if rec=='monster' else 352
            kwargs={'type':1,'level':1,'hpcur':20,'hpmax':20} if rec=='monster' else {'type':1,'value':10,'weight':1}
            a=f.entity(rec,**kwargs)
            kwargs['level' if rec=='monster' else 'value']=2
            b=f.entity(rec,**kwargs)
            self.old=bytes(width)+a+a+bytes(width*97)
            self.new=bytes(width)+b+(b if two_slots else a)+bytes(width*97)
            self.target='objmon/'+('m00' if rec=='monster' else 'o00')
            native='native-monsters' if rec=='monster' else 'native-items'
        if not new_file:(self.world/self.target).write_bytes(self.old)
        # Unrelated sentinel proves the original tree is untouched.
        (self.world/'rooms/r00004').write_bytes(f.room(4))
        payload=self.new if not bundle else f.pack([(self.target,self.new),('rooms/r00004',f.room(4))])
        req=q(payload,native if not bundle else 'native-bundle',self.target.split('/')[1] if not bundle else '',now=self.now)
        self.req=req
        make_job(self.test_inbox,req,payload)
        self.pins={'layout_sha256':nc.layout_fingerprint(self.layout),'engine_commit':'1'*40,'probe_sha256':'2'*64}
        ws.atomic(self.test_state,'catalog.json',{'schema':ws.SCHEMA,'updated_at':self.now,**self.pins})
        self.test_receipt={'schema':ws.RECEIPT,'id':req['id'],'sha256':req['sha256'],'status':'passed','publication_class':'review-only',
                           'started_at':self.now,'finished_at':self.now,'required':1,'passed':1,'attempted':1,**self.pins}
        ws.atomic(self.test_state,req['id']+'.json',self.test_receipt)
        def recover(job,action,**fields):
            ws.atomic(self.recovery_inbox,job+'.json',{'schema':r.SCHEMA,'id':job,'action':action,'artifact':req['id'],
                                                    'sha256':req['sha256'],'submitted':self.now,**fields})
            r.run(self.recovery_inbox,self.recovery_state,self.vault,self.test_inbox,self.test_state,self.world,self.layout,self.now)
            return r.read_json(self.recovery_state,job+'.json')
        self.plan=plan=recover('b'*32,'plan');self.assertEqual(plan['status'],'planned')
        self.backup=backup=recover('c'*32,'backup',plan_id=plan['id'],plan_sha256=plan['plan_sha256'],confirmation='BACKUP '+plan['id'][:8])
        self.assertEqual(backup['status'],'backed-up',backup)
        self.now=max(self.now,backup['finished_at'])
        self.review={'schema':p.REVIEW,'status':'review-only','backup_id':backup['id'],'plan_id':plan['id'],'artifact':req['id'],
                     'sha256':req['sha256'],'plan_sha256':plan['plan_sha256'],'pins':self.pins,
                     'evidence_expires_at':plan['plan']['expires_at'],'requested_at':self.now,'note':'Synthetic proof only',
                     'live_publication_authorized':False,'window_start':self.now,'window_end':self.now+900}
    def collect(self,**kwargs):
        return p.collect(kwargs.pop('review',self.review),cancelled=kwargs.pop('cancelled',False),
                         test_inbox=self.test_inbox,test_state=self.test_state,recovery_state=self.recovery_state,vault=self.vault,
                         world=self.world,layout=self.layout,now=kwargs.pop('now',self.now),evidence_owner=os.geteuid(),
                         test_evidence_owner=os.geteuid(),**kwargs)
    def permit(self,binding):
        return {'schema':p.PERMIT,'binding':copy.deepcopy(binding),'issued_at':self.now,'expires_at':self.now+100,
                'confirmation':'REHEARSE '+self.target}
    def proof(self,fault=None):
        ev=self.collect();return p.rehearse(ev,self.permit(ev[0]),{self.target},self.now,fault=fault)
    def test_room_monster_item_exact_replace_restore(self):
        for kind in ('room','monster','item'):
            with self.subTest(kind=kind):
                self.setup_chain(kind)
                receipt=self.proof();self.assertEqual(receipt['status'],'passed')
                self.assertEqual(receipt['history'],['intent','candidate-verified','compensating-restore','original-restored'])
                self.assertEqual(receipt['restored_sha256'],r.digest(self.old))
                self.assertEqual(receipt['candidate_sha256'],r.digest(self.new))
                self.assertEqual(receipt['record_id'],2 if kind=='room' else 1)
                self.assertFalse(receipt['live_publication_authorized'])
                self.assertEqual((self.world/self.target).read_bytes(),self.old)
                self.assertEqual((self.world/'rooms/r00004').read_bytes(),f.room(4))
    def test_interrupt_before_and_after_swap(self):
        self.setup_chain()
        self.assertEqual(self.proof('before-swap')['status'],'interrupted-original-intact')
        self.assertEqual(self.proof('after-swap')['status'],'interrupted-restored')
        result=self.proof('foreign-change')
        self.assertEqual(result['status'],'manual-intervention-required')
        self.assertNotIn('original-restored',result['history'])
        self.assertEqual((self.world/self.target).read_bytes(),self.old)
    def test_review_cancel_time_and_forged_authority(self):
        self.setup_chain()
        for change in ({'live_publication_authorized':True},{'window_start':self.now+120,'window_end':self.now+1020},
                       {'evidence_expires_at':self.now-1},{'plan_sha256':'0'*64},{'backup_id':'../player'}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.collect(review={**self.review,**change})
        with self.assertRaises(ValueError):self.collect(cancelled=True)
    def test_permit_requires_exact_binding_allowlist_and_freshness(self):
        self.setup_chain();ev=self.collect();permit=self.permit(ev[0])
        for bad in ({**permit,'schema':'production'},{**permit,'confirmation':'PUBLISH '+self.target},
                    {**permit,'binding':{**permit['binding'],'candidate_sha256':'0'*64}},
                    {**permit,'expires_at':self.now-1}):
            with self.assertRaises(ValueError):p.rehearse(ev,bad,{self.target},self.now)
        for allowed in (set(),{self.target,'rooms/r00004'}):
            with self.assertRaises(ValueError):p.rehearse(ev,permit,allowed,self.now)
    def test_stale_baseline_candidate_and_backup(self):
        self.setup_chain()
        target=self.world/self.target;target.write_bytes(f.room(destination=4))
        with self.assertRaises(ValueError):self.collect()
        target.write_bytes(self.old)
        payload=self.test_inbox/self.req['id']/'payload';payload.write_bytes(b'tampered')
        with self.assertRaises(ValueError):self.collect()
        payload.write_bytes(self.new)
        saved=self.vault/self.backup['id']/self.target;saved.write_bytes(b'tampered')
        with self.assertRaises(ValueError):self.collect()
    def test_unprotected_or_linked_evidence(self):
        self.setup_chain()
        receipt=self.recovery_state/(self.backup['id']+'.json')
        receipt.chmod(0o666)
        with self.assertRaises(ValueError):self.collect()
        receipt.chmod(0o640)
        test=self.test_state/(self.req['id']+'.json');test.chmod(0o666)
        with self.assertRaises(ValueError):self.collect()
        test.chmod(0o640)
        saved=self.vault/self.backup['id']/self.target;saved.unlink();saved.symlink_to(self.world/self.target)
        with self.assertRaises(OSError):self.collect()
    def test_reject_new_files_multifile_and_multiple_table_slots(self):
        for options in ({'new_file':True},{'bundle':True},{'kind':'monster','two_slots':True}):
            with self.subTest(options=options):
                self.setup_chain(**options)
                with self.assertRaises(ValueError):self.collect()
    def test_forbid_table_record_addition_or_deletion(self):
        self.setup_chain('item')
        width=352
        with self.assertRaises(ValueError):p._record_id(self.target,bytes(width)+bytes(width)+self.old[2*width:],self.new,self.layout)
        with self.assertRaises(ValueError):p._record_id(self.target,self.old,self.old[:width]+bytes(width)+self.old[2*width:],self.layout)
    def test_manifest_mismatch(self):
        self.setup_chain()
        manifest=self.vault/self.backup['id']/'manifest.json'
        doc=json.loads(manifest.read_text());doc['rehearsal_verified']=False
        manifest.write_text(json.dumps(doc))
        with self.assertRaises(ValueError):self.collect()

if __name__=='__main__':unittest.main()

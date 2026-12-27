"""Synthetic Room 1005 exact-scope, proof/offer/request and permit tests."""
import copy
import json
import os
from pathlib import Path
import struct
import tempfile
import time
import unittest

import native_catalog as nc
import test_native_validator as f
from test_world_publish_transaction import LocalGate
import world_publish_transaction as tx
import world_room_pilot as pilot

def synthetic(add=False):
    header=bytearray(480);struct.pack_into('<h',header,0,1005);header[2:13]=b'Main Street'
    exits=[]
    for label,n in [(b'north',1006),(b'south',1001)]:
        x=bytearray(44);x[:len(label)]=label;struct.pack_into('<h',x,20,n);exits.append(bytes(x))
    desc=b'Synthetic street test. '
    if add:desc=desc.rstrip()+b'\n'+pilot.ADDITION
    fields=[b'Synthetic short\0',desc+b'\0',b'']
    return bytes(header)+struct.pack('<i',2)+b''.join(exits)+bytes(8)+b''.join(struct.pack('<i',len(v))+v for v in fields)

class RoomPilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.now=int(time.time());self.uid=os.geteuid();self.gid=os.getegid()
        for k in ('private','inbox','operator','state','world','world/rooms','status','lock'):
            (self.root/k).mkdir(mode=0o700)
        (self.root/'status').chmod(0o750)
        self.old,self.new=synthetic(),synthetic(True);self.layout=f.fixture_layout()
        self.sha='1'*64;self.source='2'*40
        self.loader={'schema':'hollowdeep-exact-room-loader-proof-v1','live_room_unchanged':True,
                     'production_service_pids_unchanged':True,'private_network':True,'live_write':False,
                     'publication_authorized':False,'probe':{'layout_sha256':nc.layout_fingerprint(self.layout),
                     'engine_commit':'3'*40,'probe_sha256':'4'*64},'results':{}}
        replay={'schema':'hollowdeep-room-display-proof-v1','isolated_public_source_build':True,
                'publication_authorized':False,'engine_source_commit':self.source,'binary_sha256':'5'*64,'cases':{}}
        for k,data in [('before',self.old),('candidate',self.new)]:
            self.loader['results'][k]={'sha256':pilot.digest(data),'status':'passed','required':1,
                'attempted':1,'passed':1,'checks':[{'kind':'r','id':1005,'status':'passed'}]}
            replay['cases'][k]={'room':1005,'sha256':pilot.digest(data),'description_visible':k=='candidate',
                                'original_text_visible':True}
        self.loader_bytes=json.dumps(self.loader).encode()
        self.replay_bytes=b'HD_ROOM1005_REPLAY_CASE_OK before\nHD_ROOM1005_REPLAY_CASE_OK candidate\nHD_ROOM1005_FULL_REPLAY_OK '+json.dumps(replay).encode()+b'\n'
        self.review={'schema':pilot.REVIEW,'id':'a'*32,'target':pilot.TARGET,
            'before_sha256':pilot.digest(self.old),'after_sha256':pilot.digest(self.new),
            'loader_sha256':pilot.digest(self.loader_bytes),'replay_sha256':pilot.digest(self.replay_bytes),
            'layout_sha256':nc.layout_fingerprint(self.layout),'engine_source_commit':self.source,
            'native_engine_sha256':self.sha,'created_at':self.now,'expires_at':self.now+3600}
        for name,data in [('before.bin',self.old),('candidate.bin',self.new),('loader.json',self.loader_bytes),
                          ('replay.log',self.replay_bytes),('review.json',json.dumps(self.review).encode())]:
            self.save(self.root/'private'/name,data)
        self.save(self.root/'world'/pilot.TARGET,self.old)
        self.catalog={'schema':nc.SCHEMA,'generated_at':self.now,'layout_sha256':nc.layout_fingerprint(self.layout),
                      'ids':{'rooms':[1001,1005,1006],'monsters':[],'items':[]},
                      'skipped_files':{'rooms':0,'monsters':0,'items':0}}
        self.binding,*_=self.collect()
        self.offer=pilot.offer_for(binding=self.binding,job='b'*32,action='publish',original_job=None,clock=self.clock)
    def clock(self):return self.now
    def save(self,path,data):
        path.write_bytes(data);path.chmod(0o600)
    def collect(self,action='publish',**kw):
        args=dict(private_dir=self.root/'private',operator_uid=self.uid,layout=self.layout,
                  catalog=lambda:self.catalog,engine_sha=lambda:self.sha,clock=self.clock,action=action)
        args.update(kw);return pilot.collect(**args)
    def request(self,offer=None,**kw):
        offer=offer or self.offer
        doc={**offer,'schema':pilot.REQUEST,'requested_at':self.now,'confirmation':offer['action'].upper()+' ROOM 1005','note':'Reviewed',**kw}
        path=self.root/'inbox'/(offer['id']+'.json');self.save(path,json.dumps(doc).encode());return path
    def authorization(self,offer=None,confirmation=None,action='publish'):
        offer=offer or self.offer
        confirmation=confirmation or (offer['action'].upper()+' '+pilot.TARGET+' '+offer['before_sha256']+' '+offer['after_sha256'])
        return pilot.authorize(offer=offer,binding=self.binding,inbox=self.root/'inbox',web_uid=self.uid,
                operator_dir=self.root/'operator',operator_uid=self.uid,confirmation=confirmation,
                clock=self.clock,recollect=lambda:self.collect(action))
    def test_description_only(self):
        self.assertTrue(pilot.description_only(self.old,self.new))
        for bad in (self.old,self.new+b'x',self.new.replace(b'Main Street',b'Main Alley '),
                    self.new.replace(b'north',b'other'),self.new.replace(pilot.ADDITION,b'Unreviewed text'),
                    self.new.replace(b'Synthetic short',b'Modified  short')):
            with self.assertRaises(ValueError):pilot.description_only(self.old,bad)
    def test_exact_proofs_and_catalog(self):
        self.assertEqual(self.collect()[0],self.binding)
        with self.assertRaises(ValueError):self.collect(engine_sha=lambda:'9'*64)
        bad=copy.deepcopy(self.catalog);bad['ids']['rooms'].remove(1006)
        with self.assertRaises(ValueError):self.collect(catalog=lambda:bad)
        self.now+=301
        with self.assertRaises(ValueError):self.collect()
    def test_proof_mutation_fails(self):
        self.save(self.root/'private'/'replay.log',self.replay_bytes+b'untested')
        with self.assertRaises(ValueError):self.collect()
    def test_hardlink_and_symlink_rejected(self):
        p=self.root/'private'/'candidate.bin';os.link(p,self.root/'alias')
        with self.assertRaises(ValueError):self.collect()
        (self.root/'alias').unlink();p.unlink();p.symlink_to(self.root/'private'/'before.bin')
        with self.assertRaises(OSError):self.collect()
    def test_offer_scope_and_expiry(self):
        self.assertEqual(set(self.offer),{'schema','id','target','action','original_job','review_sha256',
                                       'before_sha256','after_sha256','issued_at','expires_at'})
        for bad in ({**self.offer,'target':'rooms/r01006'},{**self.offer,'before_sha256':'9'*64},
                    {**self.offer,'expires_at':self.now-1},{**self.offer,'original_job':'e'*32}):
            with self.assertRaises(ValueError):pilot.check_offer(bad,self.binding,self.clock)
        path=self.root/'status'/'offer.json'
        pilot.project_offer(status_dir=path.parent,operator_uid=self.uid,reader_gid=self.gid,
                            offer=self.offer,binding=self.binding,clock=self.clock)
        self.assertEqual(json.loads(path.read_bytes()),self.offer);self.assertEqual(path.stat().st_mode&0o777,0o640)
        with self.assertRaises(FileExistsError):pilot.project_offer(status_dir=path.parent,operator_uid=self.uid,
               reader_gid=self.gid,offer=self.offer,binding=self.binding,clock=self.clock)
    def test_web_request_is_not_authority(self):
        self.request()
        with self.assertRaises(ValueError):self.authorization(confirmation='PUBLISH ROOM 1005')
        self.assertEqual(list((self.root/'operator').iterdir()),[])
        self.request(note='bad',target='rooms/r01006')
        with self.assertRaises(ValueError):self.authorization()
        self.request()
        permit,revalidate=self.authorization()
        self.assertEqual(permit['binding'],self.binding);self.assertEqual(revalidate(),self.binding)
        self.request(note='changed')
        with self.assertRaises(ValueError):revalidate()
    def test_request_path_and_mode(self):
        path=self.request();path.chmod(0o666)
        with self.assertRaises(ValueError):self.authorization()
        path.unlink();path.symlink_to(self.root/'private'/'review.json')
        with self.assertRaises(OSError):self.authorization()
    def test_synthetic_transaction_and_separate_rollback(self):
        self.request();_,revalidate=self.authorization()
        world=self.root/'world';gate=LocalGate(world);self.addCleanup(gate.close)
        peer=world/'rooms/r01006';self.save(peer,b'unrelated fixture')
        def execute(offer,review,action='publish'):
            return tx.execute(job=offer['id'],action=action,evidence=self.collect(action),
                original_job=offer['original_job'],operator_dir=self.root/'operator',state_dir=self.root/'state',
                native_lock_path=self.root/'lock'/'native-update.lock',world=world,operator_uid=self.uid,
                target_uid=self.uid,target_gid=self.gid,target_mode=0o600,allowlist={pilot.TARGET},
                gate=gate,clock=self.clock,revalidate=review)
        self.assertEqual(execute(self.offer,revalidate)['status'],'complete')
        self.assertEqual((world/pilot.TARGET).read_bytes(),self.new)
        rollback=pilot.offer_for(binding=self.binding,job='c'*32,action='rollback',original_job=self.offer['id'],clock=self.clock)
        self.request(rollback)
        with self.assertRaises(ValueError):self.authorization(rollback,confirmation='ROLLBACK ROOM 1005',action='rollback')
        _,review=self.authorization(rollback,action='rollback')
        self.assertEqual(execute(rollback,review,'rollback')['status'],'complete')
        self.assertEqual((world/pilot.TARGET).read_bytes(),self.old)
        self.assertEqual(peer.read_bytes(),b'unrelated fixture')

if __name__=='__main__':unittest.main()

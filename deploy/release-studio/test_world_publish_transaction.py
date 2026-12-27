"""Exercise real loopback connection fencing and durable synthetic file transactions."""
import copy
import fcntl
import json
import os
import socket
import tempfile
import time
import unittest
from pathlib import Path

import test_native_validator as f
import test_world_publish_proof as proof_tests
import world_publish_transaction as tx
import world_recovery as r

class LocalGate:
    """Test-only loopback model, not a production systemd or firewall adapter."""
    def __init__(self,world):
        self.world=world;self.listener=None;self.port=0;self.running=True;self.closed=False
        self.peers=[];self.events=[];self.reject=set();self.on_verify=None
        self.race=False;self.fail_stop=False;self.fail_reopen=False;self.writer=False
        self.listen()
    def listen(self):
        s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind(('127.0.0.1',self.port));s.listen(3);s.settimeout(1)
        self.port=s.getsockname()[1];self.listener=s
    def connect(self):
        c=socket.create_connection(('127.0.0.1',self.port),timeout=1)
        server,_=self.listener.accept()
        self.peers.append((c,server))
        return c,server
    def is_serving(self):return self.running
    def fence(self):
        self.events.append('fence')
        if self.race and self.listener is not None:
            self.race=False;self.connect()
        if self.listener is not None:self.listener.close();self.listener=None
        self.closed=True
        # Confirm the listener refuses fresh connections; accepted sockets survive.
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            if s.connect_ex(('127.0.0.1',self.port))==0:raise RuntimeError('Synthetic fence leaked ingress')
    def fenced(self):return self.closed
    def connections(self):return len(self.peers)
    def stop(self):
        self.events.append('stop')
        assert self.closed and not self.peers
        if self.fail_stop:return
        self.running=False
    def stopped(self):return not self.running
    def no_other_writers(self):return not self.writer
    def start_private(self):
        self.events.append('start-private');assert self.closed and not self.peers
        self.running=True
    def verify_runtime(self,target,sha):
        self.events.append(('verify',sha));assert self.closed and self.running
        if self.on_verify:self.on_verify(target,sha)
        return sha not in self.reject and r.digest((self.world/target).read_bytes())==sha
    def reopen(self):
        self.events.append('reopen');assert self.running and self.closed
        self.listen();self.closed=False
        if self.fail_reopen:raise RuntimeError('Synthetic ambiguous reopen')
    def close(self):
        for c,s in self.peers:c.close();s.close()
        self.peers.clear()
        if self.listener is not None:self.listener.close();self.listener=None

class TransactionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.world,self.operator,self.state,self.shared=[self.root/n for n in ('world','operator','state','shared')]
        for p in (self.world,self.world/'rooms',self.world/'objmon',self.operator,self.state,self.shared):p.mkdir(mode=0o700)
        self.target='rooms/r00002';self.old=f.room(2);self.new=f.room(2,destination=4)
        self.path=self.world/self.target;self.path.write_bytes(self.old);self.path.chmod(0o640)
        self.sentinel=self.world/'rooms/r00004';self.sentinel.write_bytes(f.room(4))
        self.now=int(time.time())
        self.binding={'review_sha256':'1'*64,'backup_id':'2'*32,'plan_sha256':'3'*64,'artifact_sha256':'4'*64,
                      'target':self.target,'record_id':2,'live_sha256':r.digest(self.old),'candidate_sha256':r.digest(self.new),
                      'expires_at':self.now+600}
        self.gate=LocalGate(self.world);self.addCleanup(self.gate.close)
        self.job='a'*32
    def permit(self,job=None,action='publish',original=None,**changes):
        job=job or self.job
        data={'schema':tx.PERMIT,'id':job,'action':action,'binding':copy.deepcopy(self.binding),'original_job':original,
              'issued_at':self.now,'expires_at':self.now+120,'confirmation':action.upper()+' '+self.binding['target'],**changes}
        path=self.operator/(job+'.json')
        path.write_text(json.dumps(data));path.chmod(0o600);return path
    def run_tx(self,job=None,action='publish',original=None,**changes):
        return tx.execute(job=job or self.job,action=action,evidence=(self.binding,self.old,self.new),original_job=original,
                          operator_dir=self.operator,state_dir=self.state,native_lock_path=self.shared/'native-update.lock',
                          world=self.world,operator_uid=os.geteuid(),target_uid=os.geteuid(),target_gid=os.getegid(),
                          target_mode=0o640,allowlist={self.binding['target']},gate=self.gate,clock=lambda:self.now,
                          revalidate=changes.pop('revalidate',lambda:self.binding),**changes)
    def receipt(self,job=None):
        return json.loads((self.state/(job or self.job)/'journal.json').read_text())
    def test_publish_and_separate_rollback(self):
        self.permit();out=self.run_tx()
        self.assertEqual(out['status'],'complete');self.assertEqual(self.path.read_bytes(),self.new)
        self.assertFalse(self.gate.fenced());self.assertEqual(self.path.stat().st_mode&0o777,0o640)
        self.assertEqual(self.sentinel.read_bytes(),f.room(4))
        self.assertEqual(self.receipt(),out);self.assertEqual((self.state/self.job/'before.bin').read_bytes(),self.old)
        self.assertEqual(self.gate.events,['fence','stop','start-private',('verify',r.digest(self.new)),'reopen'])
        rollback='b'*32
        with self.assertRaises(FileNotFoundError):self.run_tx(rollback,'rollback',self.job)
        self.permit(rollback,'rollback',self.job)
        self.assertEqual(self.run_tx(rollback,'rollback',self.job)['status'],'complete')
        self.assertEqual(self.path.read_bytes(),self.old)
        self.assertEqual((self.state/rollback/'before.bin').read_bytes(),self.new)
        self.permit('c'*32,'rollback',self.job)
        with self.assertRaises(ValueError):self.run_tx('c'*32,'rollback',self.job)
    def test_completed_review_cannot_be_republished_after_rollback(self):
        self.permit();self.run_tx()
        self.permit('b'*32,'rollback',self.job);self.run_tx('b'*32,'rollback',self.job)
        self.permit('c'*32)
        with self.assertRaises(ValueError):self.run_tx('c'*32)
    def test_projection_redacts_private_evidence(self):
        self.permit();out=self.run_tx();projection=tx.maintenance_projection(out)
        self.assertEqual(set(projection),{'schema','id','action','target','status','updated_at'})
        self.assertEqual(projection['status'],'complete')
        self.assertNotIn('permit_sha256',projection);self.assertNotIn('history',projection)
    def test_expiry_after_stop_retains_original(self):
        self.permit();stop=self.gate.stop
        def stop_and_wait():
            stop();self.now+=121
        self.gate.stop=stop_and_wait
        out=self.run_tx()
        self.assertEqual(out['status'],'compensated')
        self.assertEqual(self.path.read_bytes(),self.old);self.assertNotIn('candidate-written',out['history'])
    def test_unknown_connection_count_fails_closed(self):
        self.permit();self.gate.connections=lambda:None
        out=self.run_tx();self.assertEqual(out['status'],'needs-operator')
        self.assertEqual(self.path.read_bytes(),self.old);self.assertNotIn('stop',self.gate.events)
        self.assertTrue(self.gate.fenced())
    def test_failed_original_runtime_retains_fence(self):
        self.permit();self.gate.reject={r.digest(self.old),r.digest(self.new)}
        result=self.run_tx();self.assertEqual(result['status'],'needs-operator')
        self.assertEqual(self.path.read_bytes(),self.old);self.assertTrue(self.gate.fenced())
    def test_real_connection_prevents_stop_and_stays_connected(self):
        client,server=self.gate.connect();self.permit();out=self.run_tx()
        self.assertEqual(out['status'],'deferred-active')
        self.assertNotIn('stop',self.gate.events);self.assertEqual(self.path.read_bytes(),self.old)
        client.sendall(b'active');self.assertEqual(server.recv(6),b'active')
        self.assertFalse(self.gate.fenced())
    def test_late_connection_during_fence(self):
        self.gate.race=True;self.permit()
        self.assertEqual(self.run_tx()['status'],'deferred-active');self.assertNotIn('stop',self.gate.events)
    def test_candidate_runtime_failure_compensates(self):
        self.gate.reject.add(r.digest(self.new));self.permit()
        out=self.run_tx();self.assertEqual(out['status'],'compensated',out)
        self.assertEqual(self.path.read_bytes(),self.old);self.assertFalse(self.gate.fenced())
        self.assertEqual(self.gate.events.count('stop'),2)
        self.assertIn('original-verified',out['history'])
    def test_foreign_edit_keeps_fence_and_blocks_next_release(self):
        def edit(target,sha):
            if sha==r.digest(self.new):self.path.write_bytes(b'foreign synthetic edit')
        self.gate.on_verify=edit;self.permit()
        out=self.run_tx();self.assertEqual(out['status'],'needs-operator')
        self.assertTrue(self.gate.fenced());self.assertEqual(self.path.read_bytes(),b'foreign synthetic edit')
        self.permit('b'*32)
        with self.assertRaises(ValueError):self.run_tx('b'*32)
    def test_durable_interruption_after_swap(self):
        class ProcessLoss(BaseException):pass
        self.gate.on_verify=lambda *a:(_ for _ in ()).throw(ProcessLoss())
        self.permit()
        with self.assertRaises(ProcessLoss):self.run_tx()
        self.assertEqual(self.receipt()['status'],'candidate-written');self.assertTrue(self.gate.fenced())
        self.assertEqual(self.path.read_bytes(),self.new)
        self.permit('b'*32)
        with self.assertRaises(ValueError):self.run_tx('b'*32)
    def test_unknown_stop_or_other_writer_never_swaps(self):
        self.permit();self.gate.writer=True
        out=self.run_tx();self.assertEqual(out['status'],'needs-operator')
        self.assertEqual(self.path.read_bytes(),self.old);self.assertTrue(self.gate.fenced())
    def test_ambiguous_reopen_refences_without_rollback(self):
        self.permit();self.gate.fail_reopen=True
        out=self.run_tx();self.assertEqual(out['status'],'needs-operator')
        self.assertEqual(self.path.read_bytes(),self.new);self.assertTrue(self.gate.fenced())
        self.assertNotIn('compensating',out['history'])
    def test_cancelled_or_expired_after_fence(self):
        self.permit()
        calls=[]
        def check():
            calls.append(1)
            return self.binding if len(calls)==1 else {}
        out=self.run_tx(revalidate=check);self.assertEqual(out['status'],'compensated')
        self.assertEqual(self.path.read_bytes(),self.old);self.assertNotIn('candidate-written',out['history'])
    def test_permit_private_exact_and_stale(self):
        path=self.permit(expires_at=self.now-1)
        with self.assertRaises(ValueError):self.run_tx()
        self.permit(confirmation='REVIEW '+self.target)
        with self.assertRaises(ValueError):self.run_tx()
        self.permit();path.chmod(0o666)
        with self.assertRaises(ValueError):self.run_tx()
        path.unlink();path.symlink_to(self.path)
        with self.assertRaises(OSError):self.run_tx()
        self.assertEqual(self.gate.events,[])
    def test_common_native_update_lock(self):
        self.permit();path=self.shared/'native-update.lock'
        path.touch(mode=0o600)
        with path.open('r+') as handle:
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):self.run_tx()
        self.assertEqual(self.gate.events,[])
    def test_reject_changed_baseline_and_symlink(self):
        self.permit();self.path.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.run_tx()
        self.path.unlink();self.path.symlink_to(self.sentinel)
        with self.assertRaises(OSError):self.run_tx()
        self.assertEqual(self.gate.events,[])
    def test_tampered_rollback_backup(self):
        self.permit();self.assertEqual(self.run_tx()['status'],'complete')
        (self.state/self.job/'before.bin').write_bytes(b'bad')
        self.gate.events.clear();self.permit('b'*32,'rollback',self.job)
        with self.assertRaises(ValueError):self.run_tx('b'*32,'rollback',self.job)
        self.assertEqual(self.gate.events,[]);self.assertEqual(self.path.read_bytes(),self.new)
    def test_full_protected_evidence_chain(self):
        # Integration with the real Recovery Studio and independent proof collector.
        case=proof_tests.PublicationProofTests();self.addCleanup(case.doCleanups);case.setup_chain('monster')
        ev=case.collect();self.binding,self.old,self.new=ev
        self.gate.close();self.gate=LocalGate(case.world);self.addCleanup(self.gate.close)
        self.world=case.world;self.target=self.binding['target'];self.path=self.world/self.target
        self.path.chmod(0o640);self.now=case.now;self.permit()
        self.assertEqual(self.run_tx(revalidate=lambda:case.collect()[0])['status'],'complete')
        self.assertEqual(self.path.read_bytes(),self.new)

if __name__=='__main__':unittest.main()

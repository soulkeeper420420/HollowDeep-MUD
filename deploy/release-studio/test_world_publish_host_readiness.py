"""Pure simulated tests; no production process, socket or filesystem access."""
import unittest
from pathlib import Path
import world_publish_host_readiness as h

class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.sha='a'*64
        self.rows={h.NATIVE:dict(Id=h.NATIVE,LoadState='loaded',ActiveState='active',SubState='running',
             MainPID='101',ControlGroup='/system.slice/'+h.NATIVE,User='game',Group='game'),
             h.BRIDGE:dict(Id=h.BRIDGE,LoadState='loaded',ActiveState='active',SubState='running',
             MainPID='102',ControlGroup='/system.slice/'+h.BRIDGE,User='bridge',Group='bridge')}
        self.procs={101:h.Process(101,999,999,self.rows[h.NATIVE]['ControlGroup'],h.BINARY),
                    102:h.Process(102,998,998,self.rows[h.BRIDGE]['ControlGroup'],Path('/usr/bin/node'))}
        self.socket='LISTEN 0 128 0.0.0.0:4040 0.0.0.0:* users:(("frp.new",pid=101,fd=4))\n'
        self.metadata=lambda path,uid,**kw:(1,2,0o600)
    def runner(self,*args):
        if args==('ss','-Htanp','sport = :4040'):return self.socket
        assert args[:2]==('systemctl','show') and args[2] in self.rows
        assert args[3]=='--property='+','.join(h.FIELDS)
        return '\n'.join(k+'='+v for k,v in self.rows[args[2]].items())
    def collect(self,**overrides):
        args=dict(runner=self.runner,proc=self.procs.__getitem__,hasher=lambda p:self.sha,
                  running_hasher=lambda pid:self.sha,metadata=self.metadata)
        args.update(overrides)
        return h.collect(self.sha,**args)
    def test_empty_is_observation_not_permission(self):
        report=self.collect()
        self.assertTrue(report['empty_at_observation'])
        self.assertFalse(report['writer_quiescence_verified'])
        self.assertFalse(report['exact_target_approved'])
        self.assertFalse(report['publication_authorized'])
    def test_existing_connection_counted(self):
        self.socket+='ESTAB 0 0 127.0.0.1:4040 127.0.0.1:50123 users:(("frp.new",pid=101,fd=5))\n'
        out=self.collect()
        self.assertEqual(out['native_established'],1)
        self.assertFalse(out['empty_at_observation'])
        self.assertNotIn('127.0.0.1',str(out))
    def test_unknown_listener_owner_fails_closed(self):
        self.socket=self.socket.replace('pid=101','pid=999')
        with self.assertRaises(ValueError):self.collect()
    def test_root_bridge_rejected(self):
        self.procs[102]=h.Process(102,0,0,self.rows[h.BRIDGE]['ControlGroup'],Path('/usr/bin/node'))
        with self.assertRaises(ValueError):self.collect()
    def test_unexpected_binary_rejected(self):
        self.procs[101]=h.Process(101,999,999,self.rows[h.NATIVE]['ControlGroup'],Path('/tmp/other'))
        with self.assertRaises(ValueError):self.collect()
    def test_running_image_drift(self):
        with self.assertRaises(ValueError):self.collect(running_hasher=lambda pid:'b'*64)
    def test_service_state_drift(self):
        calls=[]
        def change(*args):
            if args[:3]==('systemctl','show',h.NATIVE):
                calls.append(1)
                if len(calls)>1:self.rows[h.NATIVE]['MainPID']='103'
            return self.runner(*args)
        with self.assertRaises(ValueError):self.collect(runner=change)
    def test_protected_lock_or_directory_failure(self):
        def reject(path,uid,**kw):
            if path==h.LOCK:raise ValueError('lock mismatch')
            return (1,2,0o600)
        with self.assertRaises(ValueError):self.collect(metadata=reject)
    def test_parser_refuses_unknown_or_duplicate_fields(self):
        valid=self.runner('systemctl','show',h.NATIVE,'--property='+','.join(h.FIELDS))
        for extra in ('\nMainPID=111','\nEnvironment=private'):
            with self.assertRaises(ValueError):h.parse_unit(valid+extra,h.NATIVE)

if __name__=='__main__':unittest.main()

import tempfile
import unittest
from pathlib import Path

import world_publish_host_readiness as h
import world_publish_lifecycle_observer as life


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.sha = 'a'*64
        self.units = {}
        self.tokens = {101: 900, 102: 1000}
        self.procs = {}
        self.populate(h.NATIVE, 101, 999, 999, h.BINARY)
        self.populate(h.BRIDGE, 102, 998, 998, Path('/usr/bin/node'))
        self.rows = 'LISTEN 0 128 0.0.0.0:4040 0.0.0.0:* users:(("frp.new",pid=101,fd=4))\n'
        self.empty = True
        self.obs = life.LifecycleObserver(
            expected_sha=self.sha, runner=self.runner, proc=self.procs.__getitem__,
            birth=self.tokens.__getitem__, hasher=lambda p:self.sha,
            running_hasher=lambda pid:self.sha, cgroup_check=lambda p:self.empty)

    def populate(self, name, pid, uid, gid, executable):
        group = '/system.slice/' + name
        self.units[name] = dict(Id=name, LoadState='loaded', ActiveState='active',
            SubState='running', MainPID=str(pid), ControlGroup=group,
            User='native' if name == h.NATIVE else 'bridge',
            Group='native' if name == h.NATIVE else 'bridge')
        self.procs[pid] = h.Process(pid,uid,gid,group,executable)

    def runner(self,*args):
        if args[0] == 'ss':
            return self.rows
        self.assertEqual(args[:2], ('systemctl','show'))
        self.assertEqual(args[3], '--property='+','.join(h.FIELDS))
        return '\n'.join(k+'='+v for k,v in self.units[args[2]].items())

    def stop_fixture(self):
        self.units[h.NATIVE].update(ActiveState='inactive',SubState='dead',MainPID='0',ControlGroup='')
        self.rows='TIME-WAIT 0 0 127.0.0.1:4040 127.0.0.1:60600\n'

    def restart_fixture(self, pid=103):
        self.populate(h.NATIVE,pid,999,999,h.BINARY)
        self.tokens[pid] = 1100
        self.rows=f'LISTEN 0 128 0.0.0.0:4040 0.0.0.0:* users:(("frp.new",pid={pid},fd=4))\n'

    def test_running_stopped_restarted_observations_are_not_authority(self):
        self.assertEqual(self.obs.capture()['nonterminal'], 0)
        self.stop_fixture()
        stopped=self.obs.observe_stopped()
        self.assertTrue(stopped['native_unit_stopped'])
        self.assertFalse(stopped['writer_quiescence_verified'])
        self.assertFalse(stopped['publication_authorized'])
        self.restart_fixture()
        result=self.obs.observe_restarted()
        self.assertTrue(result['native_restarted'])
        self.assertTrue(result['bridge_unchanged'])
        self.assertFalse(result['runtime_content_verified'])
        self.assertFalse(result['publication_authorized'])

    def test_second_restart_requires_a_new_stop_and_new_process(self):
        self.obs.capture();self.stop_fixture();self.obs.observe_stopped()
        self.restart_fixture();self.obs.observe_restarted()
        with self.assertRaisesRegex(ValueError,'stop has not been observed'):
            self.obs.observe_restarted()
        self.stop_fixture();self.obs.observe_stopped()
        self.restart_fixture(pid=104)
        self.tokens[104]=1200
        self.assertTrue(self.obs.observe_restarted()['native_restarted'])

    def test_active_and_half_open_sockets_counted(self):
        self.rows+='ESTAB 0 0 127.0.0.1:4040 127.0.0.1:60600\n'
        self.rows+='SYN-RECV 0 0 127.0.0.1:4040 127.0.0.1:60601\n'
        self.assertEqual(self.obs.capture()['nonterminal'],2)

    def test_not_inactive_or_cgroup_populated_rejected(self):
        self.obs.capture()
        with self.assertRaisesRegex(ValueError,'not verified inactive'):
            self.obs.observe_stopped()
        self.stop_fixture();self.empty=False
        with self.assertRaisesRegex(ValueError,'still populated'):
            self.obs.observe_stopped()

    def test_native_socket_not_drained(self):
        self.obs.capture();self.stop_fixture()
        for state in ('LISTEN','ESTAB','SYN-RECV','CLOSE-WAIT'):
            self.rows=f'{state} 0 0 127.0.0.1:4040 127.0.0.1:60600\n'
            with self.assertRaisesRegex(ValueError,'not drained'):
                self.obs.observe_stopped()

    def test_same_bridge_pid_reuse_is_rejected(self):
        self.obs.capture();self.stop_fixture();self.tokens[102]+=1
        with self.assertRaisesRegex(ValueError,'bridge identity changed'):
            self.obs.observe_stopped()

    def test_changed_bridge_after_restart_rejected(self):
        self.obs.capture();self.stop_fixture();self.obs.observe_stopped();self.restart_fixture()
        self.tokens[102]+=1
        with self.assertRaisesRegex(ValueError,'bridge identity changed'):
            self.obs.observe_restarted()

    def test_native_old_process_and_different_account_rejected(self):
        self.obs.capture()
        with self.assertRaisesRegex(ValueError,'stop has not been observed'):
            self.obs.observe_restarted()
        self.stop_fixture();self.obs.observe_stopped()
        self.populate(h.NATIVE,101,999,999,h.BINARY)
        self.rows='LISTEN 0 128 0.0.0.0:4040 0.0.0.0:* users:(("frp.new",pid=101,fd=4))\n'
        with self.assertRaisesRegex(ValueError,'restart identity'):
            self.obs.observe_restarted()
        self.restart_fixture()
        self.populate(h.NATIVE,103,997,999,h.BINARY)
        with self.assertRaisesRegex(ValueError,'restart identity'):
            self.obs.observe_restarted()

    def test_pid_reuse_with_new_birth_is_a_detectable_restart(self):
        self.obs.capture();self.stop_fixture();self.obs.observe_stopped()
        self.restart_fixture(pid=101)
        self.assertTrue(self.obs.observe_restarted()['native_restarted'])

    def test_wrong_binary_or_listener_owner_rejected(self):
        self.obs.running_hasher=lambda pid:'b'*64
        with self.assertRaisesRegex(ValueError,'Reviewed native process'):
            self.obs.capture()
        self.obs.running_hasher=lambda pid:self.sha
        self.rows=self.rows.replace('pid=101','pid=103')
        with self.assertRaises(ValueError):
            self.obs.capture()

    def test_changed_listener_binding_after_restart_rejected(self):
        self.obs.capture();self.stop_fixture();self.obs.observe_stopped()
        self.restart_fixture()
        self.rows=self.rows.replace('0.0.0.0:4040','127.0.0.1:4040')
        with self.assertRaisesRegex(ValueError,'listener bindings changed'):
            self.obs.observe_restarted()

    def test_unpinned_lifecycle_rejected(self):
        with self.assertRaisesRegex(ValueError,'not pinned'):
            self.obs.observe_stopped()
        with self.assertRaisesRegex(ValueError,'not pinned'):
            self.obs.observe_restarted()


class CgroupTests(unittest.TestCase):
    def test_empty_missing_populated_and_malformed_cgroup(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); parent=root/'system.slice'; parent.mkdir()
            leaf=parent/h.NATIVE; name='/system.slice/'+h.NATIVE
            self.assertTrue(life.cgroup_unpopulated(name,root))
            leaf.mkdir()
            with self.assertRaises(FileNotFoundError):
                life.cgroup_unpopulated(name,root)
            e=leaf/'cgroup.events'
            e.write_text('populated 0\nfrozen 0\n')
            self.assertTrue(life.cgroup_unpopulated(name,root))
            e.write_text('populated 1\nfrozen 0\n')
            self.assertFalse(life.cgroup_unpopulated(name,root))
            for invalid in ('frozen 0\n','populated 0\npopulated 1\n','populated maybe\n'):
                e.write_text(invalid)
                with self.assertRaises(ValueError):
                    life.cgroup_unpopulated(name,root)

    def test_symlinked_cgroup_events_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);parent=root/'system.slice';parent.mkdir()
            leaf=parent/h.NATIVE;leaf.mkdir()
            real=root/'outside';real.write_text('populated 0\n')
            (leaf/'cgroup.events').symlink_to(real)
            with self.assertRaises(OSError):
                life.cgroup_unpopulated('/system.slice/'+h.NATIVE,root)

    def test_proc_stat_birth_parser_uses_last_parenthesis(self):
        fields=['S']+['0']*18+['123456']+['0']*10
        value='101 (native worker ) weird) '+' '.join(fields)
        self.assertEqual(life.parse_birth(value,101),123456)
        with self.assertRaises(ValueError):
            life.parse_birth(value,102)
        with self.assertRaises(ValueError):
            life.parse_birth('101 (native) S 0',101)


if __name__ == '__main__':
    unittest.main()

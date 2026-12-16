import os,tempfile,unittest
from pathlib import Path
from report_pilot import TARGET,HELP,WEB,BACKUPS,pin_path
from publish_help import dirfd
HERE=Path(__file__).resolve().parent
class PilotTests(unittest.TestCase):
    def test_fixed_scope(self):
        self.assertEqual(TARGET,'help.242')
        self.assertEqual(HELP,Path('/srv/hollowdeep/world/help'))
        unit=(HERE/'hollowdeep-report-publisher.service').read_text()
        self.assertIn('ProtectSystem=strict',unit);self.assertIn('PrivateNetwork=yes',unit)
        self.assertIn('NoNewPrivileges=yes',unit)
        self.assertEqual([line for line in unit.splitlines() if line.startswith('ReadWritePaths=')],[
            f'ReadWritePaths={HELP} {WEB}/results {BACKUPS}'])
        self.assertNotIn('ExecStart=/bin/sh',unit)
    def test_symlink_ancestor(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'real').mkdir();(p/'real/child').mkdir();(p/'link').symlink_to(p/'real',target_is_directory=True)
            with self.assertRaises(OSError):dirfd(p/'link/child')
            fd=dirfd(p/'real/child')
            try:self.assertTrue(os.path.samestat(os.fstat(fd),os.stat(p/'real/child')))
            finally:os.close(fd)
    def test_pin_owner_and_mode(self):
        # Running under root in the actual service fixture exercises the strict
        # root-owned ancestor policy; a normal CI user must not pass it for /tmp.
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            with self.assertRaises(ValueError):pin_path(p,{p:os.getuid()})
if __name__=='__main__':unittest.main()

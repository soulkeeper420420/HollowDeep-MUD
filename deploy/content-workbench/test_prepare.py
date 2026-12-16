import unittest,os,tempfile,stat
from pathlib import Path
from unittest.mock import patch
from install import dashboard_update,LINK,configure_private
from prepare import col
class PrepareTest(unittest.TestCase):
    def test_columns(self):
        self.assertEqual([col(x) for x in ['A1','Z4','AA5','AF1']],[0,25,26,31])
    def test_dashboard(self):
        x='<?php require_admin(); page_end();'
        y=dashboard_update(x)
        self.assertIn(LINK,y);self.assertEqual(dashboard_update(y),y)
        for invalid in ['<?php page_end();','<?php require_admin();','<?php require_admin();page_end();page_end();']:
            with self.assertRaises(RuntimeError):dashboard_update(invalid)
    def test_private_mode_under_restrictive_umask(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'private'
            old=os.umask(0o077)
            try:
                with patch('install.safe_directory'),patch('install.os.chown') as chown:
                    configure_private(p,123)
                    chown.assert_called_once_with(p,0,123)
                    self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o750)
            finally:os.umask(old)
if __name__=='__main__':unittest.main()

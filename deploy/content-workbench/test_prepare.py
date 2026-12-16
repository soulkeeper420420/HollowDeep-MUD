import unittest
from install import dashboard_update,LINK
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
if __name__=='__main__':unittest.main()

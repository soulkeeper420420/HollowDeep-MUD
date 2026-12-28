import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from integrate import transform,NAV,TARGETS
class IntegrationTest(unittest.TestCase):
    def test_nav_only(self):
        original=b'prefix\n'+NAV+b'\nsuffix'
        result=transform('common.php',original)
        self.assertIn(original.split(b'\nsuffix')[0],result)
        self.assertIn(b'explorer.php',result)
        self.assertTrue(result.endswith(b'suffix'))
        for bad in [b'',NAV+NAV,result]:
            with self.assertRaises(ValueError):transform('common.php',bad)
    def test_sections(self):
        for name in ['portal.php','hub.php']:
            old=b'<?php ?><section class="page-head"><h1>Existing</h1></section>\n<footer>Existing</footer>'
            result=transform(name,old)
            self.assertTrue(result.startswith(old.split(b'\n')[0]))
            self.assertTrue(result.endswith(b'<footer>Existing</footer>'))
            with self.assertRaises(ValueError):transform(name,result)
    def test_timeline(self):
        old=b'<article class="timeline-item" id="newest">prior release</article><article class="timeline-item" id="older">older</article>'
        result=transform('news.php',old)
        self.assertIn(b'id="explorer-workbench-live"',result)
        self.assertTrue(result.endswith(old))
        with self.assertRaises(ValueError):transform('news.php',result)
if __name__=='__main__':unittest.main()

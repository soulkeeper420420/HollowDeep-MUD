import unittest
from pathlib import Path
from install import ANCHOR,INCLUDE,PATHS,patch_config
class UploadTests(unittest.TestCase):
    def test_exact_scope(self):
        base='server { '+ANCHOR+'\n location ~ \\.php$ { fastcgi_pass unix:/run/php/php8.3-fpm.sock; } }'
        result=patch_config(base)
        wrapped=base.replace('fastcgi_pass unix:', 'fastcgi_pass\n unix:');self.assertIn(INCLUDE,patch_config(wrapped))
        self.assertEqual(result.count(INCLUDE),1);self.assertEqual(patch_config(result),result)
        for bad in ('server {}',base+base,base+' location = /admin/release-studio.php {}'):
            with self.assertRaises(RuntimeError):patch_config(bad)
        snippet=(Path(__file__).parent/'admin-upload-limits.conf').read_text()
        self.assertEqual(snippet.count('location = '),2)
        self.assertEqual(snippet.count('client_max_body_size 16m;'),2)
        self.assertEqual(snippet.count('upload_max_filesize=15M'),2)
        for p in PATHS:self.assertIn('location = '+p,snippet)
if __name__=='__main__':unittest.main()

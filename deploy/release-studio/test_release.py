import io,json,os,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from validator import validate
from publish_help import publish_one,digest
from install import dashboard_update,LINK

class ReleaseTests(unittest.TestCase):
    def test_validation(self):
        self.assertEqual(validate(b'Help page\n','help','help.242')['publication_class'],'existing-help-text')
        self.assertEqual(validate(b'{"rooms":[]}','json')['publication_class'],'review-only')
        self.assertEqual(validate(b'name,id\nfoo,1\n','csv')['rows'],1)
        for payload,kind,target in [(b'bad\x1b[2J','help','help.1'),(b'hello','help','../help.1'),(b'hello','help','spell.1'),(b'{"x":1,"x":2}','json',''),(b'a,b\nx\n','csv',''),(b'abc','source-text','help.1')]:
            with self.assertRaises(ValueError):validate(payload,kind,target)
        for name in ('../escape','/root/fake'):
            s=io.BytesIO()
            with zipfile.ZipFile(s,'w') as z:z.writestr(name,'bad')
            with self.assertRaises(ValueError):validate(s.getvalue(),'zip')
    def test_publisher(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            help_dir=root/'help';staged=root/'stage';backups=root/'backups'
            for p in (help_dir,staged,backups):p.mkdir()
            ident='a'*32;bundle=staged/ident;bundle.mkdir()
            target=help_dir/'help.242';target.write_bytes(b'Old help\n');(bundle/'payload').write_bytes(b'New help\n')
            q={'id':ident,'target':target.name,'sha256':digest(b'New help\n'),'expected_sha256':digest(b'Old help\n')}
            for bad in ({**q,'target':'../help.242'},{**q,'sha256':'0'*64},{**q,'expected_sha256':'0'*64},{**q,'target':'spell.67'}):
                with self.assertRaises(ValueError):publish_one(help_dir,staged,backups,bad,{'help.242'})
            self.assertEqual(target.read_bytes(),b'Old help\n')
            result=publish_one(help_dir,staged,backups,q,{'help.242'})
            self.assertEqual(result['status'],'published');self.assertTrue(result['backup_verified']);self.assertEqual(target.read_bytes(),b'New help\n')
            self.assertEqual((backups/result['backup']).read_bytes(),b'Old help\n')
            with self.assertRaises(ValueError):publish_one(help_dir,staged,backups,q,{'help.242'})
            # No symlink dereference even with an allowed target.
            target.unlink();outside=root/'outside';outside.write_bytes(b'Old help\n');target.symlink_to(outside)
            with self.assertRaises(OSError):publish_one(help_dir,staged,backups,q,{'help.242'})
            self.assertEqual(outside.read_bytes(),b'Old help\n')
    def test_backup_mismatch_stops_publication(self):
        import publish_help
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);h=root/'help';s=root/'stage';b=root/'backup'
            for p in (h,s,b):p.mkdir()
            ident='b'*32;(s/ident).mkdir()
            (h/'help.242').write_bytes(b'Old')
            (s/ident/'payload').write_bytes(b'New')
            original=publish_help.regular_bytes
            def corrupt(directory,name,limit):
                data,st=original(directory,name,limit)
                return (b'corrupt',st) if name.endswith('.bak') else (data,st)
            q={'id':ident,'target':'help.242','sha256':digest(b'New'),'expected_sha256':digest(b'Old')}
            with patch('publish_help.regular_bytes',side_effect=corrupt):
                with self.assertRaises(RuntimeError):publish_one(h,s,b,q,{'help.242'})
            self.assertEqual((h/'help.242').read_bytes(),b'Old')
    def test_dashboard(self):
        a='<?php require_admin(); page_end();'
        b=dashboard_update(a);self.assertIn(LINK,b);self.assertEqual(dashboard_update(b),b)
        with self.assertRaises(RuntimeError):dashboard_update('<?php page_end();')
if __name__=='__main__':unittest.main()

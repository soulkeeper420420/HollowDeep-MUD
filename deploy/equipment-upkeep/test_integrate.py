import pathlib,sys,unittest
from integrate import transform
SOURCE=pathlib.Path(sys.argv.pop())
class Test(unittest.TestCase):
    def test_source(self):
        e,r,m=((SOURCE/n).read_text() for n in ('command3.c','command8.c','Makefile'))
        a,b,c=transform(e,r,m)
        self.assertIn('if(hd_condition_command(crt_ptr,cmnd))return 0;',a)
        self.assertIn('if(hd_maintenance_command(ply_ptr,cmnd,&service_result))return service_result;',b)
        self.assertEqual(b.count('broke = mrand(1,100)'),r.count('broke = mrand(1,100)'))
        self.assertEqual(c.count('native_maintenance.o'),2)
        with self.assertRaises(ValueError):transform(a,b,c)
        with self.assertRaises(ValueError):transform('moved anchor',r,m)
if __name__=='__main__':unittest.main()

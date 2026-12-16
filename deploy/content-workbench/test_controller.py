#!/usr/bin/env python3
"""Exercise admin boundary, CSRF, saved revisions, conflicts, and rollback in an isolated PHP fixture."""
import http.client,json,re,socket,subprocess,tempfile,time,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent

class WorkbenchTest(unittest.TestCase):
    def test_controller(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); private=root/'private';private.mkdir();(private/'revisions').mkdir()
            fixture=root/'bootstrap.php'
            fixture.write_text("""<?php
session_start();
function require_admin() {
 if (($_SERVER['HTTP_X_TEST_ROLE']??'') !== 'admin') {header('Location: /login',true,303);exit;}
}
""")
            src=(HERE/'content-workbench.php').read_text().replace("'/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php'",repr(str(fixture))).replace("'/var/www/hollowdeep/app/hollowdeep-content-workbench/'",repr(str(private)+'/'))
            (root/'content-workbench.php').write_text(src)
            for f in ('editor.js','editor.css'): (private/f).write_bytes((HERE/f).read_bytes())
            (private/'HollowDeep_Content_Workbench.xlsx').write_bytes(b'fixture')
            sheet={'headers':['ID','Power','Note'],'editable':[False,True,True],'numeric':[True,True,False],'rows':[{'id':5,'cells':[7,12,'original']}]}
            (private/'baseline.json').write_text(json.dumps({'sheets':{'Items':sheet}}))
            with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
            proc=subprocess.Popen(['php','-S',f'127.0.0.1:{port}','-t',str(root)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            cookie='';token=''
            def req(q='',method='GET',role='admin',body=None,auth=False):
                nonlocal cookie
                conn=http.client.HTTPConnection('127.0.0.1',port,timeout=4)
                try:
                    headers={'X-Test-Role':role}
                    if cookie:headers['Cookie']=cookie
                    if auth:headers['X-Workbench-CSRF']=token
                    if body is not None:headers['Content-Type']='application/json'
                    conn.request(method,'/content-workbench.php'+q,body=json.dumps(body) if body is not None else None,headers=headers)
                    r=conn.getresponse();h=dict(r.getheaders()); data=r.read()
                    if 'Set-Cookie' in h:cookie=h['Set-Cookie'].split(';',1)[0]
                    return r.status,h,data
                finally:conn.close()
            try:
                for _ in range(80):
                    try:req(role='player');break
                    except OSError:time.sleep(.05)
                else:self.fail('Fixture failed to start')
                for role in ['player','mod','implementor']:
                    for path in ['','?api=sheets','?api=sheet&name=Items','?api=history','?asset=js','?download=baseline','?api=save']:
                        self.assertEqual(req(path,role=role)[0],303)
                code,h,html=req();self.assertEqual(code,200)
                token=re.search(rb'name="workbench-csrf" content="([a-f0-9]+)"',html).group(1).decode()
                self.assertIn('no-store',h['Cache-Control'])
                self.assertEqual(req('?asset=js')[2],(HERE/'editor.js').read_bytes())
                self.assertEqual(req('?download=baseline')[2],b'fixture')
                self.assertEqual(req('?download=baseline',method='HEAD')[2],b'')
                self.assertEqual(req('?asset=../../bootstrap.php')[0],404)
                self.assertEqual(req('?api=sheet&name=bogus')[0],404)
                edit={'revision':0,'sheet':'Items','changes':[{'row':5,'column':1,'value':'19'}],'note':'Balance test'}
                self.assertEqual(req('?api=save','POST',body=edit)[0],403)
                for bad in [{'row':5,'column':0,'value':'19'},{'row':99,'column':1,'value':1},{'row':5,'column':1,'value':'not a number'}]:
                    self.assertEqual(req('?api=save','POST',body={**edit,'changes':[bad]},auth=True)[0],400)
                self.assertEqual(req('?api=save','POST',body=edit,auth=True)[0],200)
                result=json.loads(req('?api=sheet&name=Items')[2])
                self.assertEqual(result['revision'],1);self.assertEqual(result['sheet']['rows'][0]['cells'],[7,19,'original'])
                self.assertEqual(req('?api=save','POST',body=edit,auth=True)[0],409)
                self.assertEqual(req('?api=restore','POST',body={'revision':1,'target':0,'note':'Revert test'},auth=True)[0],200)
                result=json.loads(req('?api=sheet&name=Items')[2])
                self.assertEqual(result['revision'],2);self.assertEqual(result['sheet']['rows'][0]['cells'],[7,12,'original'])
                self.assertEqual(len(json.loads(req('?api=history')[2])['history']),3)
                self.assertEqual(req('?api=save','POST',role='mod',body=edit,auth=True)[0],303)
            finally:proc.terminate();proc.wait(timeout=5)

if __name__=='__main__':unittest.main()

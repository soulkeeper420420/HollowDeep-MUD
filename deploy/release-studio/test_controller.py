import http.client,json,os,re,socket,subprocess,tempfile,time,unittest,urllib.parse
from pathlib import Path
from publish_help import digest,rollback_id
from worker import run
from test_native_validator import fixture_layout,room
from native_catalog import SCHEMA,layout_fingerprint,write
import world_baseline as wb
from test_world_preview import fixture as preview_fixture
HERE=Path(__file__).resolve().parent
class ControllerTests(unittest.TestCase):
 def test_upload_and_gate(self):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);web=root/'web';web.mkdir();private=root/'private';private.mkdir()
        for n in ('staging','requests','results','help','backups','sandbox-inbox','sandbox-state','recovery-inbox','recovery-state','world-approvals','maintenance-status','room-pilot-offer','room-pilot-requests'):(private/n).mkdir()
        target=private/'help/help.242';target.write_bytes(b'Old help\n')
        oldsha=digest(target.read_bytes());newsha=digest(b'good\n')
        cfg={**{k:private/n for k,n in [('help_directory','help'),('staging_directory','staging'),('requests_directory','requests'),('results_directory','results'),('backup_directory','backups')]},'enabled':True,'allowlist':['help.242']}
        fixture=root/'bootstrap.php';fixture.write_text("""<?php session_start(); function require_admin(){if(($_SERVER['HTTP_X_TEST_ROLE']??'')!=='admin'){header('Location: /login',true,303);exit;}}""")
        src=(HERE/'release-studio.php').read_text().replace("'/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php'",repr(str(fixture))).replace("'/var/www/hollowdeep/app/hollowdeep-release-studio/'",repr(str(private)+'/'))
        src=src.replace("'/var/lib/hollowdeep-worldtest-inbox'",repr(str(private/'sandbox-inbox'))).replace("'/var/lib/hollowdeep-worldtest'",repr(str(private/'sandbox-state')))
        src=src.replace("'/var/lib/hollowdeep-recovery-inbox'",repr(str(private/'recovery-inbox'))).replace("'/var/lib/hollowdeep-recovery'",repr(str(private/'recovery-state')))
        src=src.replace("'/var/lib/hollowdeep-world-publish-status/status.json'",repr(str(private/'maintenance-status/status.json'))).replace('$maintenanceStatusOwner=0;',f'$maintenanceStatusOwner={os.getuid()};')
        src=src.replace("'/var/lib/hollowdeep-room1005-offer/offer.json'",repr(str(private/'room-pilot-offer/offer.json'))).replace('$roomPilotOwner=0;',f'$roomPilotOwner={os.getuid()};').replace("'/var/lib/hollowdeep-room1005-requests'",repr(str(private/'room-pilot-requests')))
        (private/'room-pilot-offer').chmod(0o750);(private/'room-pilot-requests').chmod(0o700)
        (web/'release-studio.php').write_text(src)
        for n in ('validator.py','studio.css','native_validator.py','native_catalog.py','world_baseline.py','world_preview.py','world-review-template.json'):(private/n).write_bytes((HERE/n).read_bytes())
        (private/'native-layout.json').write_text(json.dumps(fixture_layout()))
        local_snapshot=private/'fixture-catalog.json'
        catalog_module=private/'native_catalog.py'
        catalog_module.write_text(catalog_module.read_text().replace("'/var/lib/hollowdeep-native-catalog/catalog.json'",repr(str(local_snapshot))))
        write(local_snapshot,{'schema':SCHEMA,'generated_at':int(time.time()),'layout_sha256':layout_fingerprint(fixture_layout()),'ids':{'rooms':[3],'monsters':[],'items':[]},'skipped_files':{'rooms':1,'monsters':0,'items':0}})
        baseline=private/'fixture-baseline.json'
        baseline_module=private/'world_baseline.py'
        baseline_module.write_text(baseline_module.read_text().replace("'/var/lib/hollowdeep-world-preview/baseline.json'",repr(str(baseline))))
        fixtures_dir=root/'preview-fixtures';fixtures_dir.mkdir()
        rooms,objmon=preview_fixture(fixtures_dir,fixture_layout())
        wb.write(baseline,wb.scan(rooms,objmon,fixture_layout()))
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        proc=subprocess.Popen(['php','-S',f'127.0.0.1:{port}','-t',str(web)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        cookie='';token=''
        def request(q='',method='GET',role='admin',body=None,ctype=None):
            nonlocal cookie
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=35)
            try:
                headers={'X-Test-Role':role}
                if cookie:headers['Cookie']=cookie
                if ctype:headers['Content-Type']=ctype
                conn.request(method,'/release-studio.php'+q,body=body,headers=headers)
                r=conn.getresponse();h=dict(r.getheaders());data=r.read()
                if 'Set-Cookie' in h:cookie=h['Set-Cookie'].split(';')[0]
                return r.status,h,data
            finally:conn.close()
        def upload(data,kind='help',target='help.242',csrf=None,role='admin'):
            b='fixture-boundary';parts=[]
            for k,v in {'action':'upload','csrf':token if csrf is None else csrf,'kind':kind,'target':target}.items():
                parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="help.txt"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()+data+b'\r\n')
            return request(method='POST',role=role,body=b''.join(parts)+f'--{b}--\r\n'.encode(),ctype='multipart/form-data; boundary='+b)
        def publish(fields,role='admin'):return request(method='POST',role=role,body=urllib.parse.urlencode({'action':'publish','csrf':token,**fields}),ctype='application/x-www-form-urlencoded')
        try:
            for i in range(80):
                try:request(role='mod');break
                except OSError:time.sleep(.05)
            else:self.fail('Fixture did not start')
            for role in ('player','mod','implementor'):
                for q in ('','?view=uploads','?view=editor','?view=publishing','?view=native','?view=preview','?view=recovery','?view=world-publishing','?view=room-pilot','?view=maintenance','?template=world-review','?asset=css','?download='+'a'*32):self.assertEqual(request(q,role=role)[0],303)
            code,h,html=request();self.assertEqual(code,200);self.assertIn(b'Uploads &amp; Validation</a>',html);self.assertIn(b'name="action" value="upload"',html);self.assertNotIn(b'Publication status',html)
            pub=request('?view=publishing')[2];self.assertIn(b'Live publishing is disabled',pub);self.assertNotIn(b'name="action" value="upload"',pub);self.assertEqual(request('?view=other')[0],404);self.assertEqual(request('?view[]=uploads')[0],404);self.assertEqual(request('?view=uploads&a=1')[0],404)
            token=re.search(rb'name="csrf" value="([a-f0-9]+)"',html).group(1).decode()
            maintenance=request('?view=maintenance')[2]
            self.assertIn(b'Maintenance Monitor',maintenance);self.assertIn(b'Operator status unavailable',maintenance);self.assertNotIn(b'Request publication',maintenance)
            self.assertIn(b'full before/after SHA-256 digests',maintenance);self.assertIn(b'Native world writes remain disabled',maintenance)
            self.assertIn(b'Systemd and browser bridge proof passed',maintenance);self.assertIn(b'/actions/runs/52030006302',maintenance);self.assertIn(b'production service still requires exact-target commissioning',maintenance)
            self.assertEqual(request('?view=maintenance',method='POST',body=urllib.parse.urlencode({'csrf':token,'action':'publish'}),ctype='application/x-www-form-urlencoded')[0],405)
            # Exact Room 1005 request only, separate from native permits.
            page=request('?view=room-pilot')[2];self.assertIn(b'Room pilot intake offline',page);self.assertNotIn(b'<form',page)
            now=int(time.time())
            offer={'schema':'hollowdeep-room1005-operator-offer-v1','id':'a'*32,'action':'publish','target':'rooms/r01005',
                   'original_job':None,'review_sha256':'1'*64,'before_sha256':'2'*64,'after_sha256':'3'*64,'issued_at':now,'expires_at':now+600}
            offer_file=private/'room-pilot-offer/offer.json'
            def save_offer(data):
                offer_file.write_text(json.dumps(data));offer_file.chmod(0o640)
            fields={'action':'room_pilot_request','csrf':token,'id':offer['id'],'review_sha256':offer['review_sha256'],
                    'before_sha256':offer['before_sha256'],'after_sha256':offer['after_sha256'],'confirm':'PUBLISH ROOM 1005','note':'Reviewed'}
            def room_req(overrides=None,role='admin',view='room-pilot'):
                return request('?view='+view,method='POST',role=role,body=urllib.parse.urlencode({**fields,**(overrides or {})}),ctype='application/x-www-form-urlencoded')
            self.assertEqual(room_req()[0],503)
            save_offer(offer)
            self.assertIn(b'Record publish request',request('?view=room-pilot')[2])
            self.assertEqual(room_req(role='mod')[0],303);self.assertEqual(room_req({'csrf':'bad'})[0],403)
            self.assertEqual(room_req({'confirm':'PUBLISH ROOM 1006'})[0],400)
            self.assertEqual(room_req({'before_sha256':'9'*64})[0],409)
            self.assertEqual(room_req({'target':'../players'})[0],400)
            self.assertEqual(room_req(view='publishing')[0],400)
            self.assertEqual(room_req({'action':'publish'})[0],400)
            for bad in ({**offer,'target':'rooms/r01006'},{**offer,'expires_at':now-1},{**offer,'original_job':'b'*32}):
                save_offer(bad);self.assertEqual(room_req()[0],503)
            save_offer(offer);offer_file.chmod(0o666);self.assertEqual(room_req()[0],503);offer_file.chmod(0o640)
            alias=offer_file.with_name('alias');os.link(offer_file,alias);self.assertEqual(room_req()[0],503);alias.unlink()
            self.assertEqual(room_req()[0],303);self.assertEqual(room_req()[0],409)
            qpath=private/'room-pilot-requests'/(offer['id']+'.json');q=json.loads(qpath.read_text())
            self.assertEqual(q['schema'],'hollowdeep-room1005-admin-request-v1');self.assertEqual(q['target'],'rooms/r01005')
            self.assertEqual(q['before_sha256'],offer['before_sha256']);self.assertEqual(qpath.stat().st_mode&0o777,0o600)
            self.assertIn(b'Awaiting independent operator review',request('?view=room-pilot')[2]);self.assertNotIn(b'<form',request('?view=room-pilot')[2])
            self.assertEqual(target.read_bytes(),b'Old help\n')
            rollback_offer={**offer,'id':'b'*32,'action':'rollback','original_job':offer['id'],
                            'before_sha256':offer['after_sha256'],'after_sha256':offer['before_sha256']}
            save_offer(rollback_offer);self.assertIn(b'Record rollback request',request('?view=room-pilot')[2])
            self.assertEqual(room_req({'id':rollback_offer['id'],'before_sha256':rollback_offer['before_sha256'],
                                       'after_sha256':rollback_offer['after_sha256'],'confirm':'PUBLISH ROOM 1005'})[0],400)
            self.assertEqual(room_req({'id':rollback_offer['id'],'before_sha256':rollback_offer['before_sha256'],
                                       'after_sha256':rollback_offer['after_sha256'],'confirm':'ROLLBACK ROOM 1005'})[0],303)
            status_file=private/'maintenance-status/status.json'
            status={'schema':'hollowdeep-world-maintenance-status-v1','id':'7'*32,'action':'publish','target':'rooms/r00002','status':'needs-operator','updated_at':int(time.time())}
            status_file.write_text(json.dumps(status));status_file.chmod(0o640)
            maintenance=request('?view=maintenance')[2]
            self.assertIn(b'Operator reconciliation required',maintenance);self.assertIn(b'rooms/r00002',maintenance);self.assertNotIn(b'<form',maintenance)
            status_file.chmod(0o666)
            self.assertIn(b'Operator status unavailable',request('?view=maintenance')[2]);status_file.chmod(0o640)
            status_file.write_text(json.dumps({**status,'target':'../player'}))
            self.assertIn(b'Operator status unavailable',request('?view=maintenance')[2])
            status_file.write_text(json.dumps({**status,'updated_at':int(time.time())-400}))
            self.assertIn(b'Historical operator receipt',request('?view=maintenance')[2])
            link=private/'maintenance-status/linked.json';os.link(status_file,link)
            self.assertIn(b'Operator status unavailable',request('?view=maintenance')[2]);link.unlink()
            status_file.unlink()

            self.assertEqual(upload(b'good\n',role='mod')[0],303)
            self.assertEqual(upload(b'good\n',csrf='bad')[0],403)
            up=upload(b'good\n');self.assertEqual(up[0],303);self.assertTrue(up[1]['Location'].endswith('?view=uploads'))
            self.assertEqual(upload(b'escape\n',target='../x')[0],303)
            dirs=[p for p in (private/'staging').iterdir() if p.is_dir()]
            meta=[json.loads((p/'meta.json').read_text()) for p in dirs];good=next(x for x in meta if x['valid']);bad=next(x for x in meta if not x['valid'])
            self.assertEqual(request('?download='+good['id'])[2],b'good\n')
            self.assertEqual(request('?download=../../bootstrap.php')[0],404)
            f={'id':good['id'],'expected':oldsha,'note':'reviewed','confirm':'PUBLISH help.242'}
            self.assertEqual(publish(f)[0],409)
            (private/'results/catalog.json').write_text(json.dumps({'enabled':True,'updated_at':1,'targets':{'help.242':oldsha}}))
            self.assertEqual(publish(f)[0],409)
            run(cfg,os.getuid(),os.getgid())
            self.assertIn(b'Approved live targets',request('?view=publishing')[2]);self.assertIn(b'Request publication',request('?view=publishing')[2]);self.assertNotIn(b'Request publication',request('?view=uploads')[2]);self.assertNotIn(b'Rejected:',request('?view=publishing')[2]);self.assertIn(b'Rejected:',request('?view=uploads')[2])
            self.assertEqual(publish({**f,'confirm':'wrong'})[0],400)
            self.assertEqual(publish({**f,'id':bad['id']})[0],400)
            pub=publish(f);self.assertEqual(pub[0],303);self.assertTrue(pub[1]['Location'].endswith('?view=publishing'))
            self.assertEqual(publish(f)[0],409)
            q=json.loads((private/'requests'/(good['id']+'.json')).read_text());self.assertEqual(q['expected_sha256'],oldsha)
            self.assertIn('Publish · queued'.encode(),request('?view=publishing')[2])
            run(cfg,os.getuid(),os.getgid())
            self.assertEqual(target.read_bytes(),b'good\n')
            pub=request('?view=publishing')[2];self.assertIn(b'Release history &amp; recovery',pub);self.assertIn(b'Verified before write',pub);self.assertIn(b'Request rollback',pub)
            undo={'action':'rollback','release_id':good['id'],'expected':newsha,'note':'restore original','confirm':'ROLLBACK help.242'}
            self.assertEqual(publish(undo,role='mod')[0],303)
            self.assertEqual(publish({**undo,'csrf':'wrong'})[0],403)
            self.assertEqual(publish({**undo,'confirm':'wrong'})[0],400)
            self.assertEqual(publish({**undo,'release_id':'../outside'})[0],400)
            self.assertEqual(publish({**undo,'expected':oldsha})[0],409)
            self.assertEqual(publish(undo)[0],303)
            self.assertEqual(publish(undo)[0],409)
            self.assertIn(b'Rollback requested; awaiting worker',request('?view=publishing')[2])
            run(cfg,os.getuid(),os.getgid())
            self.assertEqual(target.read_bytes(),b'Old help\n')
            receipt=json.loads((private/'results'/(rollback_id(good['id'])+'.json')).read_text())
            self.assertEqual(receipt['status'],'rolled-back');self.assertTrue(receipt['backup_verified'])
            self.assertEqual((private/'backups'/receipt['backup']).read_bytes(),b'good\n')
            self.assertIn(b'rolled-back',request('?view=publishing')[2]);self.assertNotIn(b'Request rollback',request('?view=publishing')[2])
            editor=request('?view=editor')[2];self.assertIn(b'Save draft &amp; validate',editor)
            self.assertNotIn(b'Request publication',editor)
            first={'action':'save_help','kind':'help','target':'help.242','text':'REPORT draft & <sample>','parent':''}
            self.assertEqual(publish(first,role='player')[0],303)
            self.assertEqual(publish({**first,'csrf':'bad'})[0],403)
            self.assertEqual(publish({**first,'target':'../help.242'})[0],400)
            self.assertEqual(publish({**first,'kind':'spell-help'})[0],400)
            self.assertEqual(publish({**first,'text':'x'*65537})[0],400)
            self.assertEqual(publish(first)[0],303)
            def metas():return [json.loads((p/'meta.json').read_text()) for p in (private/'staging').iterdir() if p.is_dir()]
            orig=next(m for m in metas() if m.get('sha256')==digest(first['text'].encode()))
            ident=orig['id'];self.assertTrue(orig['valid'])
            self.assertEqual(request('?view=editor&draft='+ident,role='mod')[0],303)
            self.assertIn(b'REPORT draft &amp; &lt;sample&gt;',request('?view=editor&draft='+ident)[2])
            self.assertEqual(request('?view=uploads&draft='+ident)[0],404)
            self.assertEqual(publish({**first,'parent':ident,'target':'help.243'})[0],400)
            updated={**first,'text':'Revised REPORT draft','parent':ident}
            self.assertEqual(publish(updated)[0],303)
            revision=next(m for m in metas() if m.get('parent_id')==ident)
            self.assertTrue(revision['valid']);self.assertNotEqual(revision['id'],ident)
            self.assertEqual(request('?download='+ident)[2],first['text'].encode())
            self.assertEqual(request('?download='+revision['id'])[2],updated['text'].encode())
            self.assertEqual(target.read_bytes(),b'Old help\n')
            self.assertIn(b'Revision of',request('?view=uploads')[2])
            native=request('?view=native')[2];self.assertIn(b'Native game file validator',native)
            self.assertEqual(request('?template=world-review')[0],200)
            self.assertEqual(upload(room(),kind='native-room',target='r00002',role='mod')[0],303)
            result=upload(room(),kind='native-room',target='r00002');self.assertEqual(result[0],303);self.assertTrue(result[1]['Location'].endswith('?view=native'))
            native_meta=next(m for m in metas() if m.get('kind')=='native-room')
            self.assertTrue(native_meta['valid']);self.assertEqual(native_meta['publication_class'],'review-only')
            self.assertEqual(publish({**f,'id':native_meta['id']})[0],400)
            def preview(id,role='admin',token_override=None):
                return request('?view=preview',method='POST',role=role,body=urllib.parse.urlencode({'action':'world_preview','id':id,'csrf':token if token_override is None else token_override}),ctype='application/x-www-form-urlencoded')
            self.assertIn(b'World Change Preview',request('?view=preview')[2])
            self.assertEqual(preview(native_meta['id'],'mod')[0],303)
            self.assertEqual(preview(native_meta['id'],token_override='bad')[0],403)
            self.assertEqual(preview('../payload')[0],400)
            self.assertEqual(preview(good['id'])[0],400)
            code,_,html=preview(native_meta['id']);self.assertEqual(code,200)
            self.assertIn(b'Comparison result',html);self.assertIn(b'Live baseline',html);self.assertIn(b'Proposed removals',html)
            self.assertIn(b'Rooms #2',html);self.assertIn(b'changed',html)
            self.assertNotIn(b'Request publication',html)
            # Fresh synthetic worker heartbeat and strict independent queue.
            sandbox_catalog={'schema':'hollowdeep-world-test-v1','updated_at':int(time.time()),'probe_sha256':'e'*64,'layout_sha256':'d'*64,'engine_commit':'a'*40,'max_checks':128}
            (private/'sandbox-state/catalog.json').write_text(json.dumps(sandbox_catalog))
            def sandbox(id,role='admin',csrf=None):
                return request('?view=sandbox',method='POST',role=role,body=urllib.parse.urlencode({'action':'sandbox_test','id':id,'csrf':token if csrf is None else csrf}),ctype='application/x-www-form-urlencoded')
            self.assertIn(b'World Testing Sandbox',request('?view=sandbox')[2])
            self.assertEqual(request('?view=sandbox',role='mod')[0],303)
            self.assertEqual(sandbox(native_meta['id'],'mod')[0],303)
            self.assertEqual(sandbox(native_meta['id'],csrf='bad')[0],403)
            self.assertEqual(sandbox('../bad')[0],400)
            self.assertEqual(sandbox(good['id'])[0],400)
            self.assertEqual(sandbox(native_meta['id'])[0],303)
            self.assertEqual(sandbox(native_meta['id'])[0],409)
            job=private/'sandbox-inbox'/native_meta['id'];self.assertEqual((job/'payload').read_bytes(),room())
            self.assertIn(b'Queued',request('?view=sandbox')[2])
            receipt={'status':'passed','sha256':native_meta['sha256'],'passed':1,'required':1,'attempted':1,'empty_tables':0,'validation_warnings':0,'probe_sha256':'e'*64,'checks':[{'kind':'r','id':2,'status':'passed'}]}
            (private/'sandbox-state'/(native_meta['id']+'.json')).write_text(json.dumps(receipt))
            html=request('?view=sandbox')[2];self.assertIn(b'1 passed / 1 required',html);self.assertNotIn(b'Request publication',html)
            # Recovery gate: private, Admin/CSRF guarded, checksum-bound and no restore action.
            def recovery(fields,role='admin'):
                return request('?view=recovery',method='POST',role=role,body=urllib.parse.urlencode({'csrf':token,'id':native_meta['id'],**fields}),ctype='application/x-www-form-urlencoded')
            plan_req={'action':'recovery_plan'}
            self.assertIn(b'Recovery worker offline',request('?view=recovery')[2])
            self.assertEqual(recovery(plan_req)[0],503)
            recovery_catalog={**sandbox_catalog,'schema':'hollowdeep-world-recovery-v1'}
            (private/'recovery-state/catalog.json').write_text(json.dumps(recovery_catalog))
            self.assertEqual(recovery(plan_req)[0],409)
            receipt.update(schema='hollowdeep-world-test-receipt-v1',publication_class='review-only',id=native_meta['id'],engine_commit='a'*40,layout_sha256='d'*64)
            (private/'sandbox-state'/(native_meta['id']+'.json')).write_text(json.dumps(receipt))
            self.assertEqual(recovery(plan_req,'mod')[0],303)
            self.assertEqual(recovery({**plan_req,'csrf':'bad'})[0],403)
            self.assertEqual(recovery({**plan_req,'id':'../players'})[0],400)
            self.assertEqual(recovery(plan_req)[0],303)
            self.assertEqual(recovery(plan_req)[0],409)
            rq=next((private/'recovery-inbox').glob('*.json'));rqdoc=json.loads(rq.read_text());pid=rqdoc['id']
            self.assertEqual(rqdoc['sha256'],native_meta['sha256'])
            plan={'artifact':native_meta['id'],'sha256':native_meta['sha256'],'expires_at':int(time.time())+120,'rows':[{'path':'rooms/r00002','operation':'new','live_sha256':None,'candidate_sha256':native_meta['sha256']}]}
            rr={'schema':'hollowdeep-world-recovery-receipt-v1','id':pid,'status':'planned','plan':plan,'plan_sha256':'f'*64}
            rp=private/'recovery-state'/(pid+'.json');rp.write_text(json.dumps(rr))
            recovery_html=request('?view=recovery')[2];self.assertIn(b'Approve private backup and rehearsal',recovery_html);self.assertIn(b'rooms/r00002',recovery_html);self.assertNotIn(b'Request publication',recovery_html)
            backup={'action':'recovery_backup','plan_id':pid,'plan_sha256':'f'*64,'confirm':'BACKUP '+pid[:8]}
            self.assertEqual(recovery({**backup,'confirm':'wrong'})[0],400)
            self.assertEqual(recovery({**backup,'plan_sha256':'c'*64})[0],409)
            rr['plan']['expires_at']=1;rp.write_text(json.dumps(rr));self.assertEqual(recovery(backup)[0],409)
            rr['plan']['expires_at']=int(time.time())+120;rp.write_text(json.dumps(rr))
            self.assertEqual(recovery(backup,'mod')[0],303)
            self.assertEqual(recovery(backup)[0],303);self.assertEqual(recovery(backup)[0],409)
            self.assertEqual(recovery({'action':'restore'})[0],400)
            # A release review is a separate, explicitly confirmed private intent packet.
            from world_recovery import make_plan
            now=int(time.time());pins={k:sandbox_catalog[k] for k in ('probe_sha256','layout_sha256','engine_commit')}
            plan,checksum=make_plan(native_meta['id'],native_meta['sha256'],pins,[{'path':'rooms/r00002','operation':'new','live_sha256':None,'live_bytes':0,'candidate_sha256':native_meta['sha256'],'candidate_bytes':len(room())}],now)
            rr.update(action='plan',publication_class='review-only',artifact=native_meta['id'],sha256=native_meta['sha256'],plan=plan,plan_sha256=checksum)
            rp.write_text(json.dumps(rr))
            bid=next(json.loads(p.read_text())['id'] for p in (private/'recovery-inbox').glob('*.json') if json.loads(p.read_text()).get('action')=='backup')
            b={'schema':'hollowdeep-world-recovery-receipt-v1','id':bid,'status':'backed-up','action':'backup','publication_class':'review-only','artifact':native_meta['id'],'sha256':native_meta['sha256'],'plan_id':pid,'plan_sha256':checksum,'backup_bytes':0,'backup_verified':True,'rehearsal_verified':True,'finished_at':now}
            bp=private/'recovery-state'/(bid+'.json');bp.write_text(json.dumps(b))
            def world_review(fields,role='admin',route='?view=world-publishing'):
                return request(route,method='POST',role=role,body=urllib.parse.urlencode({'csrf':token,**fields}),ctype='application/x-www-form-urlencoded')
            review={'action':'world_review_record','backup_id':bid,'plan_sha256':checksum,'confirm':'REVIEW '+bid[:8],'window':time.strftime('%Y-%m-%dT%H:%M',time.gmtime(now+120)),'duration':'30','note':'Test <private> review'}
            html=request('?view=world-publishing')[2];self.assertIn(b'Record Admin release review',html);self.assertIn(b'not verified by this tab',html);self.assertNotIn(b'Request publication',html);self.assertIn(b'Outside first publishing pilot scope',html);self.assertIn(b'isolated transaction proof is not a live publisher',html)
            self.assertEqual(request('?view=world-publishing',role='mod')[0],303)
            self.assertEqual(world_review(review,'mod')[0],303)
            self.assertEqual(world_review({**review,'csrf':'bad'})[0],403)
            self.assertEqual(world_review({**review,'confirm':'wrong'})[0],400)
            self.assertEqual(world_review({**review,'window':'2026-02-30T04:00'})[0],400)
            self.assertEqual(world_review({**review,'duration':'999'})[0],400)
            self.assertEqual(world_review({**review,'plan_sha256':'0'*64})[0],409)
            self.assertEqual(world_review(review,route='?view=recovery')[0],400)
            bp.write_text(json.dumps({**b,'rehearsal_verified':False}));self.assertEqual(world_review(review)[0],409)
            bp.write_text(json.dumps(b))
            # Altering a trusted plan without the matching canonical hash is rejected.
            rp.write_text(json.dumps({**rr,'plan':{**plan,'rows':[{**plan['rows'][0],'path':'rooms/r00003'}]}}));self.assertEqual(world_review(review)[0],409)
            rp.write_text(json.dumps(rr))
            payload=private/'staging'/native_meta['id']/'payload';payload.write_bytes(b'changed')
            self.assertEqual(world_review(review)[0],409);payload.write_bytes(room())
            self.assertEqual(world_review(review)[0],303)
            self.assertEqual(world_review(review)[0],409)
            packet=json.loads((private/'world-approvals'/(bid+'.json')).read_text())
            self.assertEqual(packet['plan_sha256'],checksum);self.assertFalse(packet['live_publication_authorized'])
            self.assertEqual(packet['status'],'review-only')
            self.assertIn(b'Test &lt;private&gt; review',request('?view=world-publishing')[2])
            cancel={'action':'world_review_cancel','backup_id':bid,'confirm':'CANCEL '+bid[:8]}
            self.assertEqual(world_review(cancel,'mod')[0],303)
            self.assertEqual(world_review(cancel)[0],303);self.assertEqual(world_review(cancel)[0],409)
            self.assertIn(b'Cancelled',request('?view=world-publishing')[2])
            self.assertEqual(world_review({'action':'world_publish','backup_id':bid})[0],400)
            self.assertEqual(world_review({'action':'world_restore','backup_id':bid})[0],400)
            baseline.unlink()
            self.assertIn(b'No fresh, compatible private preview baseline',preview(native_meta['id'])[2])

            self.assertEqual(upload(room(destination=3),kind='native-room',target='r00002')[0],303)
            matched=next(m for m in metas() if m.get('reference_counts',{}).get('catalog')==1)
            self.assertTrue(matched['valid']);self.assertEqual(matched['publication_class'],'review-only')
            self.assertEqual(publish({**f,'id':matched['id']})[0],400)
            native=request('?view=native')[2];self.assertIn(b'Matched recent live ID catalog',native)
            self.assertIn(b'Private ID catalog checked at',native);self.assertIn(b'Partial catalog',native)
            self.assertEqual(request('?view=native',role='mod')[0],303)
            local_snapshot.unlink()
            self.assertEqual(upload(room(destination=3),kind='native-room',target='r00002')[0],303)
            self.assertTrue(any(m.get('reference_counts',{}).get('unresolved')==1 for m in metas()))

            self.assertEqual(upload(room()[:-1],kind='native-room',target='r00002')[0],303)
            native=request('?view=native')[2];self.assertIn(b'Truncated record',native);self.assertNotIn(b'Request publication',native)
            self.assertNotIn(b'native-room',request('?view=publishing')[2])
            self.assertEqual(target.read_bytes(),b'Old help\n')


        finally:proc.terminate();proc.wait(timeout=5)
if __name__=='__main__':unittest.main()

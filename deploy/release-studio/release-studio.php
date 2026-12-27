<?php
declare(strict_types=1);
require '/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php';
require_admin();
header('Cache-Control: private, no-store');
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: same-origin');
header("Content-Security-Policy: default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'");
$base='/var/www/hollowdeep/app/hollowdeep-release-studio/';
$sandboxInbox='/var/lib/hollowdeep-worldtest-inbox';$sandboxState='/var/lib/hollowdeep-worldtest';
$recoveryInbox='/var/lib/hollowdeep-recovery-inbox';$recoveryState='/var/lib/hollowdeep-recovery';
$maintenanceStatus='/var/lib/hollowdeep-world-publish-status/status.json';$maintenanceStatusOwner=0;
$roomPilotOffer='/var/lib/hollowdeep-room1005-offer/offer.json';$roomPilotOwner=0;$roomPilotInbox='/var/lib/hollowdeep-room1005-requests';
$method=$_SERVER['REQUEST_METHOD']??'';
if(!in_array($method,['GET','POST','HEAD'],true)){http_response_code(405);exit;}
if(!isset($_SESSION['release_studio_csrf']))$_SESSION['release_studio_csrf']=bin2hex(random_bytes(32));
$csrf=$_SESSION['release_studio_csrf'];session_write_close();
function h(string $s):string{return htmlspecialchars($s,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
function fail(int $code,string $message):void{http_response_code($code);header('Content-Type: text/plain; charset=utf-8');echo $message;exit;}
function read_meta(string $p):array{
    if(!is_file($p)||is_link($p)||filesize($p)>65536)return [];
    try{$d=json_decode(file_get_contents($p),true,64,JSON_THROW_ON_ERROR);return is_array($d)?$d:[];}catch(Throwable $e){return [];}
}
function put_meta(string $p,array $data):void{
    $tmp=tempnam(dirname($p),'.draft-');if($tmp===false)throw new RuntimeException('Staging unavailable');
    try{$text=json_encode($data,JSON_THROW_ON_ERROR|JSON_INVALID_UTF8_SUBSTITUTE);if(file_put_contents($tmp,$text)!==strlen($text)||!chmod($tmp,0600)||!rename($tmp,$p))throw new RuntimeException('Save failed');}
    finally{if(is_file($tmp))unlink($tmp);}
}
function is_id($v):bool{return is_string($v)&&preg_match('/\A[a-f0-9]{32}\z/',$v)===1;}
function is_digest($v):bool{return is_string($v)&&preg_match('/\A[a-f0-9]{64}\z/',$v)===1;}
function is_target($v):bool{return is_string($v)&&preg_match('/\A(?:help|spell)\.[0-9]{1,4}\z/',$v)===1;}
function rollback_id(string $id):string{return substr(hash('sha256','rollback:'.$id),0,32);}
function catalog_active(array $c):bool{
    $updated=$c['updated_at']??null;
    return ($c['enabled']??null)===true&&is_int($updated)&&$updated<=time()+30&&$updated>=time()-300&&is_array($c['targets']??null);
}
function queue_release(string $base,array $q):void{
    $p=$base.'requests/'.$q['id'].'.json';
    $lock=fopen($base.'requests/lock','c');
    if(!$lock||!flock($lock,LOCK_EX))fail(503,'Request store unavailable');
    try{
        if(is_file($p)||is_link($p)||is_file($base.'results/'.$q['id'].'.json'))fail(409,'Already requested');
        if(count(glob($base.'requests/*.json')?:[])>=1000)fail(507,'Release history limit reached; operator archive required');
        put_meta($p,$q);
    }finally{flock($lock,LOCK_UN);fclose($lock);}
}
function rollback_candidate(array $r,string $id,array $catalog):bool{
    $target=$r['target']??null;
    return catalog_active($catalog)&&($r['id']??null)===$id&&($r['status']??null)==='published'&&
      ($r['backup_verified']??null)===true&&is_target($target)&&($r['backup']??null)===$id.'-'.$target.'.bak'&&
      is_digest($r['sha256']??null)&&is_digest($r['previous_sha256']??null)&&$r['previous_sha256']!==$r['sha256']&&
      ($catalog['targets'][$target]??null)===$r['sha256'];
}
function help_draft(string $base,string $id):array{
    if(!is_id($id))fail(400,'Invalid draft ID');
    $dir=$base.'staging/'.$id;$path=$dir.'/payload';
    if(is_link($dir)||is_link($path)||!is_file($path)||filesize($path)>65536)fail(404,'Help draft unavailable');
    $m=read_meta($dir.'/meta.json');$data=file_get_contents($path);
    if(($m['id']??null)!==$id||($m['valid']??null)!==true||($m['publication_class']??null)!=='existing-help-text'||
       !in_array($m['kind']??null,['help','spell-help'],true)||!is_target($m['target']??null)||!is_digest($m['sha256']??null)||
       !is_string($data)||!hash_equals($m['sha256'],hash('sha256',$data)))fail(409,'Draft validation or checksum no longer matches');
    return [$m,$data];
}
function native_kind(string $kind):bool{return in_array($kind,['native-room','native-monsters','native-items','native-bundle','world-review'],true);}
function preview_kind($kind):bool{return is_string($kind)&&in_array($kind,['native-room','native-monsters','native-items','native-bundle'],true);}
function world_preview(string $base,string $id):array{
    if(!is_id($id))fail(400,'Invalid staged artifact');
    $dir=$base.'staging/'.$id;$payload=$dir.'/payload';$m=read_meta($dir.'/meta.json');
    if(is_link($dir)||is_link($payload)||!is_file($payload)||filesize($payload)>15000000||
       ($m['id']??null)!==$id||($m['valid']??null)!==true||($m['publication_class']??null)!=='review-only'||
       !preview_kind($m['kind']??null)||!is_digest($m['sha256']??null)||!is_string($m['target']??null)||strlen($m['target'])>20)fail(400,'Choose a validated native binary or bundle');
    if(!function_exists('proc_open'))fail(503,'World preview unavailable');
    $proc=proc_open(['/usr/bin/timeout','30s','/usr/bin/python3','-I','-B',$base.'world_preview.py',$m['kind'],$payload,'--target='.$m['target'],'--sha256='.$m['sha256']],
        [0=>['file','/dev/null','r'],1=>['pipe','w'],2=>['file','/dev/null','w']],$pipes);
    if(!is_resource($proc))fail(503,'World preview unavailable');
    $raw=stream_get_contents($pipes[1],200001);fclose($pipes[1]);$exit=proc_close($proc);
    $r=is_string($raw)&&strlen($raw)<=200000?json_decode($raw,true,64):null;
    if(!is_array($r)||($r['publication_class']??null)!=='review-only')return ['valid'=>false,'error'=>'World preview unavailable'];
    if($exit!==0&&($r['valid']??null)!==false)return ['valid'=>false,'error'=>'World preview unavailable'];
    return $r;
}
function sandbox_active(array $c):bool{
    $t=$c['updated_at']??null;
    return ($c['schema']??null)==='hollowdeep-world-test-v1'&&is_int($t)&&$t>=time()-180&&$t<=time()+30&&
      is_digest($c['probe_sha256']??null)&&is_digest($c['layout_sha256']??null)&&is_string($c['engine_commit']??null)&&preg_match('/\A[a-f0-9]{40}\z/',$c['engine_commit'])===1&&($c['max_checks']??null)===128;
}
function sandbox_request(string $base,string $inbox,string $state,string $id):void{
    if(!is_id($id))fail(400,'Invalid staged artifact');
    $dir=$base.'staging/'.$id;$m=read_meta($dir.'/meta.json');$p=$dir.'/payload';
    if(is_link($dir)||is_link($p)||!is_file($p)||filesize($p)<1||filesize($p)>15000000||
       ($m['id']??null)!==$id||($m['valid']??null)!==true||($m['publication_class']??null)!=='review-only'||
       !preview_kind($m['kind']??null)||!is_digest($m['sha256']??null)||!is_string($m['target']??null)||strlen($m['target'])>20)fail(400,'Choose a validated native binary or bundle');
    if(!sandbox_active(read_meta($state.'/catalog.json'))||!is_dir($inbox)||is_link($inbox))fail(503,'World Testing Sandbox is offline');
    $data=file_get_contents($p,false,null,0,15000001);
    if(!is_string($data)||strlen($data)!==filesize($p)||!hash_equals($m['sha256'],hash('sha256',$data)))fail(409,'Staged checksum no longer matches');
    $lock=fopen($inbox.'/lock','c');if(!$lock||!flock($lock,LOCK_EX))fail(503,'Test queue unavailable');
    $tmp=null;
    try{
        $dest=$inbox.'/'.$id;
        if(file_exists($dest)||is_link($dest)||is_file($state.'/'.$id.'.json'))fail(409,'Artifact already has a test request; upload a fresh revision to retest');
        $jobs=array_filter(glob($inbox.'/*',GLOB_ONLYDIR)?:[],fn($d)=>is_id(basename($d)));
        if(count($jobs)>=32)fail(507,'Test history limit reached; operator archive required');
        $pending=0;$used=0;foreach($jobs as $job){if(!is_file($state.'/'.basename($job).'.json'))$pending++;if(is_file($job.'/payload')&&!is_link($job.'/payload'))$used+=filesize($job.'/payload');}
        if($pending>=4||$used+strlen($data)>200000000)fail(507,'Test queue or private storage limit reached');
        $tmp=$inbox.'/.request-'.bin2hex(random_bytes(16));
        if(!mkdir($tmp,0750))throw new RuntimeException('Test queue unavailable');
        $q=['schema'=>'hollowdeep-world-test-v1','id'=>$id,'kind'=>$m['kind'],'target'=>$m['target'],'sha256'=>$m['sha256'],'bytes'=>strlen($data),'submitted'=>time()];
        $raw=json_encode($q,JSON_THROW_ON_ERROR);
        if(file_put_contents($tmp.'/payload',$data)!==strlen($data)||!chmod($tmp.'/payload',0640)||
           file_put_contents($tmp.'/request.json',$raw)!==strlen($raw)||!chmod($tmp.'/request.json',0640)||!chmod($tmp,0750)||!rename($tmp,$dest))throw new RuntimeException('Test request unavailable');
        $tmp=null;
    }catch(Throwable $e){if($tmp!==null){@unlink($tmp.'/payload');@unlink($tmp.'/request.json');@rmdir($tmp);}fail(503,'Could not create private test request');}
    finally{flock($lock,LOCK_UN);fclose($lock);}
}
function recovery_active(array $c,array $test):bool{
    $t=$c['updated_at']??null;
    return sandbox_active($test)&&($c['schema']??null)==='hollowdeep-world-recovery-v1'&&is_int($t)&&$t>=time()-180&&$t<=time()+30&&
      ($c['probe_sha256']??null)===$test['probe_sha256']&&($c['layout_sha256']??null)===$test['layout_sha256']&&($c['engine_commit']??null)===$test['engine_commit'];
}
function recovery_eligible(array $m,array $test,array $r):bool{
    return sandbox_active($test)&&is_id($m['id']??null)&&($m['valid']??null)===true&&($m['publication_class']??null)==='review-only'&&preview_kind($m['kind']??null)&&is_digest($m['sha256']??null)&&
      ($r['schema']??null)==='hollowdeep-world-test-receipt-v1'&&($r['publication_class']??null)==='review-only'&&($r['id']??null)===$m['id']&&($r['status']??null)==='passed'&&($r['sha256']??null)===$m['sha256']&&
      is_int($r['required']??null)&&$r['required']>=1&&$r['required']<=128&&($r['passed']??null)===$r['required']&&($r['attempted']??null)===$r['required']&&
      ($r['probe_sha256']??null)===$test['probe_sha256']&&($r['layout_sha256']??null)===$test['layout_sha256']&&($r['engine_commit']??null)===$test['engine_commit'];
}
function recovery_queue(string $base,string $inbox,string $state,string $testState,string $action):void{
    $id=$_POST['id']??null;if(!is_id($id))fail(400,'Invalid artifact');
    $test=read_meta($testState.'/catalog.json');
    if(!recovery_active(read_meta($state.'/catalog.json'),$test)||!is_dir($inbox)||is_link($inbox))fail(503,'Recovery Studio is offline');
    $dir=$base.'staging/'.$id;$m=read_meta($dir.'/meta.json');$p=$dir.'/payload';
    if(is_link($dir)||is_link($p)||!is_file($p)||filesize($p)<1||filesize($p)>15000000||($m['id']??null)!==$id||
       !recovery_eligible($m,$test,read_meta($testState.'/'.$id.'.json'))||hash_file('sha256',$p)!==$m['sha256'])fail(409,'A matching passed native test and staged checksum are required');
    $job=bin2hex(random_bytes(16));$q=['schema'=>'hollowdeep-world-recovery-v1','id'=>$job,'action'=>$action,'artifact'=>$id,'sha256'=>$m['sha256'],'submitted'=>time()];
    if($action==='backup'){
        $pid=$_POST['plan_id']??null;$sha=$_POST['plan_sha256']??null;$confirm=$_POST['confirm']??null;
        if(!is_id($pid)||!is_digest($sha)||$confirm!=='BACKUP '.substr($pid,0,8))fail(400,'Type the exact backup confirmation');
        $r=read_meta($state.'/'.$pid.'.json');$plan=$r['plan']??[];
        if(($r['schema']??null)!=='hollowdeep-world-recovery-receipt-v1'||($r['status']??null)!=='planned'||($r['id']??null)!==$pid||($r['plan_sha256']??null)!==$sha||
           ($plan['artifact']??null)!==$id||($plan['sha256']??null)!==$m['sha256']||!is_int($plan['expires_at']??null)||$plan['expires_at']<time())fail(409,'Recovery plan changed or expired');
        $q+=['plan_id'=>$pid,'plan_sha256'=>$sha,'confirmation'=>$confirm];
    }
    $lock=fopen($inbox.'/lock','c');if(!$lock||!flock($lock,LOCK_EX))fail(503,'Recovery queue unavailable');
    $tmp=null;
    try{
        $jobs=glob($inbox.'/*.json')?:[];if(count($jobs)>=64)fail(507,'Recovery history limit reached; operator archive required');
        $pending=0;foreach($jobs as $path){
            $old=read_meta($path);$oldId=$old['id']??null;if(!is_id($oldId))continue;
            $receipt=read_meta($state.'/'.$oldId.'.json');$status=$receipt['status']??'queued';
            if(in_array($status,['queued','processing'],true)){
                $pending++;if(($old['artifact']??null)===$id)fail(409,'Recovery request already pending for this artifact');
            }
            if($action==='backup'&&($old['plan_id']??null)===$q['plan_id']&&in_array($status,['queued','processing','backed-up','interrupted'],true))fail(409,'Plan already used');
        }
        if($pending>=4)fail(507,'Recovery queue full');
        $tmp=tempnam($inbox,'.request-');$raw=json_encode($q,JSON_THROW_ON_ERROR);
        if($tmp===false||file_put_contents($tmp,$raw)!==strlen($raw)||!chmod($tmp,0640)||!rename($tmp,$inbox.'/'.$job.'.json'))throw new RuntimeException('Queue unavailable');
        $tmp=null;
    }catch(Throwable $e){if(is_string($tmp))@unlink($tmp);fail(503,'Could not create recovery request');}
    finally{flock($lock,LOCK_UN);fclose($lock);}
}
function world_review_canonical($v){
    if(is_array($v)){
        if(!array_is_list($v))ksort($v,SORT_STRING);
        foreach($v as $k=>$x)$v[$k]=world_review_canonical($x);
    }
    return $v;
}
function world_review_digest(array $doc):string{
    return hash('sha256',json_encode(world_review_canonical($doc),JSON_THROW_ON_ERROR|JSON_UNESCAPED_SLASHES|JSON_UNESCAPED_UNICODE));
}
function world_review_evidence(string $base,string $state,string $testState,string $backupId,bool $checkPayload):array{
    if(!is_id($backupId))return [];
    $test=read_meta($testState.'/catalog.json');
    if(!recovery_active(read_meta($state.'/catalog.json'),$test))return [];
    $b=read_meta($state.'/'.$backupId.'.json');$pid=$b['plan_id']??null;$id=$b['artifact']??null;
    if(($b['schema']??null)!=='hollowdeep-world-recovery-receipt-v1'||($b['id']??null)!==$backupId||
       ($b['status']??null)!=='backed-up'||($b['publication_class']??null)!=='review-only'||($b['action']??null)!=='backup'||
       ($b['backup_verified']??null)!==true||($b['rehearsal_verified']??null)!==true||!is_id($pid)||!is_id($id)||!is_digest($b['sha256']??null)||!is_digest($b['plan_sha256']??null))return [];
    $p=read_meta($state.'/'.$pid.'.json');$plan=$p['plan']??null;
    if(($p['schema']??null)!=='hollowdeep-world-recovery-receipt-v1'||($p['id']??null)!==$pid||($p['status']??null)!=='planned'||($p['publication_class']??null)!=='review-only'||($p['action']??null)!=='plan'||
       ($p['artifact']??null)!==$id||($p['sha256']??null)!==$b['sha256']||($p['plan_sha256']??null)!==$b['plan_sha256']||!is_array($plan)||
       world_review_digest($plan)!==$b['plan_sha256']||($plan['artifact']??null)!==$id||($plan['sha256']??null)!==$b['sha256']||
       !is_int($plan['created_at']??null)||!is_int($plan['expires_at']??null)||$plan['expires_at']-$plan['created_at']!==1800||
       $plan['created_at']>time()+30||$plan['expires_at']<time()||!is_int($b['finished_at']??null)||$b['finished_at']<$plan['created_at']||$b['finished_at']>min(time()+30,$plan['expires_at']))return [];
    foreach(['probe_sha256','layout_sha256','engine_commit'] as $pin)if(($plan['pins'][$pin]??null)!==($test[$pin]??null))return [];
    $rows=$plan['rows']??null;if(!is_array($rows)||!array_is_list($rows)||count($rows)<1||count($rows)>64)return [];
    $seen=[];$changed=0;$copyBytes=0;
    foreach($rows as $r){
        if(!is_array($r)||!is_string($r['path']??null)||!preg_match('/\A(?:rooms\/r[0-9]{5}|objmon\/[mo][0-9]{2})\z/',$r['path'])||isset($seen[$r['path']])||
           !in_array($r['operation']??null,['new','replace','unchanged'],true)||!is_digest($r['candidate_sha256']??null)||
           !is_int($r['candidate_bytes']??null)||$r['candidate_bytes']<1||!is_int($r['live_bytes']??null)||$r['live_bytes']<0)return [];
        $seen[$r['path']]=true;
        if($r['operation']==='new'){if(($r['live_sha256']??null)!==null||$r['live_bytes']!==0)return []; $changed++;}
        else{
            if(!is_digest($r['live_sha256']??null)||$r['live_bytes']<1)return [];
            if($r['operation']==='replace'){if($r['live_sha256']===$r['candidate_sha256'])return [];$changed++;$copyBytes+=$r['live_bytes'];}
            elseif($r['live_sha256']!==$r['candidate_sha256']||$r['live_bytes']!==$r['candidate_bytes'])return [];
        }
    }
    if(!$changed||($b['backup_bytes']??null)!==$copyBytes)return [];
    $dir=$base.'staging/'.$id;$m=read_meta($dir.'/meta.json');$file=$dir.'/payload';
    if(is_link($dir)||is_link($file)||!is_file($file)||filesize($file)<1||filesize($file)>15000000||
       ($m['id']??null)!==$id||($m['sha256']??null)!==$b['sha256']||!recovery_eligible($m,$test,read_meta($testState.'/'.$id.'.json'))||
       ($checkPayload&&hash_file('sha256',$file)!==$b['sha256']))return [];
    return ['backup'=>$b,'plan'=>$plan,'meta'=>$m,'changed'=>$changed];
}
function maintenance_status(string $path,int $owner):array{
    $dir=dirname($path);
    if(is_link($dir)||!is_dir($dir)||is_link($path)||!is_file($path)||
       fileowner($dir)!==$owner||fileowner($path)!==$owner||
       (fileperms($dir)&0022)!==0||(fileperms($path)&0022)!==0||filesize($path)>4096)return [];
    $st=lstat($path);if(!$st||($st['nlink']??0)!==1)return [];
    $m=read_meta($path);$keys=array_keys($m);sort($keys);
    if($keys!==['action','id','schema','status','target','updated_at']||
       ($m['schema']??null)!=='hollowdeep-world-maintenance-status-v1'||!is_id($m['id']??null)||
       !in_array($m['action']??null,['publish','rollback'],true)||
       !is_string($m['target']??null)||!preg_match('/\A(?:rooms\/r[0-9]{5}|objmon\/[mo][0-9]{2})\z/',$m['target'])||
       !in_array($m['status']??null,['intent','backup-verified','fenced','deferred-ready','quiescent','candidate-written','candidate-verified','compensating','original-verified','ready-to-reopen','needs-operator','complete','deferred-active','compensated'],true)||
       !is_int($m['updated_at']??null)||$m['updated_at']<1||$m['updated_at']>time()+30)return [];
    return $m;
}
function room_pilot_offer(string $path,int $owner):array{
    $dir=dirname($path);clearstatcache(true,$path);
    if(is_link($dir)||!is_dir($dir)||realpath($dir)!==$dir||is_link($path)||!is_file($path)||
       fileowner($dir)!==$owner||fileowner($path)!==$owner||
       (fileperms($dir)&0777)!==0750||(fileperms($path)&0777)!==0640||filesize($path)>4096)return [];
    $st=lstat($path);if(!$st||($st['nlink']??0)!==1)return [];
    $m=read_meta($path);$keys=array_keys($m);sort($keys);
    if($keys!==['action','after_sha256','before_sha256','expires_at','id','issued_at','original_job','review_sha256','schema','target']||
       ($m['schema']??null)!=='hollowdeep-room1005-operator-offer-v1'||($m['target']??null)!=='rooms/r01005'||
       !is_id($m['id']??null)||!is_digest($m['review_sha256']??null)||!is_digest($m['before_sha256']??null)||
       !is_digest($m['after_sha256']??null)||$m['before_sha256']===$m['after_sha256']||
       !in_array($m['action']??null,['publish','rollback'],true)||
       ($m['action']==='publish'?$m['original_job']!==null:(!is_id($m['original_job'])||$m['original_job']===$m['id']))||
       !is_int($m['issued_at'])||!is_int($m['expires_at'])||$m['issued_at']<1||
       $m['issued_at']>time()+30||$m['expires_at']<=time()||
       $m['expires_at']-$m['issued_at']<1||$m['expires_at']-$m['issued_at']>3600)return [];
    return $m;
}
function room_pilot_inbox(string $dir):bool{
    return function_exists('posix_geteuid')&&function_exists('fsync')&&
        !is_link($dir)&&is_dir($dir)&&realpath($dir)===$dir&&fileowner($dir)===posix_geteuid()&&
        (fileperms($dir)&0777)===0700;
}
function room_pilot_request(string $path,int $owner,string $inbox):void{
    $fields=array_keys($_POST);sort($fields);
    if($fields!==['action','after_sha256','before_sha256','confirm','csrf','id','note','review_sha256']||
       !is_id($_POST['id']??null)||!is_digest($_POST['review_sha256']??null)||
       !is_digest($_POST['before_sha256']??null)||!is_digest($_POST['after_sha256']??null)||
       !is_string($_POST['confirm']??null)||!is_string($_POST['note']??null)||
       strlen(trim($_POST['note']))<1||strlen($_POST['note'])>300||preg_match('//u',$_POST['note'])!==1)
       fail(400,'Invalid exact-room confirmation');
    $offer=room_pilot_offer($path,$owner);
    if(!$offer||!room_pilot_inbox($inbox))fail(503,'Room pilot request intake is offline');
    foreach(['id','review_sha256','before_sha256','after_sha256'] as $k)
        if(!hash_equals($offer[$k],$_POST[$k]))fail(409,'Protected room offer changed');
    if($_POST['confirm']!==strtoupper($offer['action']).' ROOM 1005')fail(400,'Type the exact room confirmation');
    $dest=$inbox.'/'.$offer['id'].'.json';
    if(file_exists($dest)||is_link($dest))fail(409,'This operator offer already has a request');
    if(count(glob($inbox.'/*.json')?:[])>=32)fail(507,'Private request history limit reached');
    $q=$offer;$q['schema']='hollowdeep-room1005-admin-request-v1';$q['requested_at']=time();
    $q['confirmation']=$_POST['confirm'];$q['note']=trim($_POST['note']);
    if($q['requested_at']<$offer['issued_at']||$q['requested_at']>=$offer['expires_at'])fail(409,'Room offer not current');
    $bytes=json_encode($q,JSON_THROW_ON_ERROR|JSON_UNESCAPED_SLASHES);
    $tmp=$inbox.'/.request-'.bin2hex(random_bytes(16));$fp=@fopen($tmp,'x');
    if(!$fp)fail(503,'Room request store unavailable');
    try{
        if(!chmod($tmp,0600)||fwrite($fp,$bytes)!==strlen($bytes)||!fflush($fp)||!fsync($fp))
            throw new RuntimeException('Room request save failed');
        if(!fclose($fp))throw new RuntimeException('Room request close failed');$fp=null;
        if(room_pilot_offer($path,$owner)!==$offer)throw new RuntimeException('Room offer changed');
        // Exclusive link: no overwriting, even under two simultaneous POSTs.
        if(!@link($tmp,$dest)){if(file_exists($dest)||is_link($dest)){unlink($tmp);fail(409,'This operator offer already has a request');}
            throw new RuntimeException('Room request save failed');}
    }finally{if(is_resource($fp))fclose($fp);if(is_file($tmp))unlink($tmp);}
}
function world_pilot_shape(array $plan):bool{
    $rows=$plan['rows']??null;return is_array($rows)&&array_is_list($rows)&&count($rows)===1&&($rows[0]['operation']??null)==='replace';
}
function world_review_window($value,$duration):array{
    if(!is_string($value)||!preg_match('/\A[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}\z/',$value)||!is_string($duration)||!in_array($duration,['15','30','60','120'],true))return [];
    $start=DateTimeImmutable::createFromFormat('!Y-m-d\TH:i',$value,new DateTimeZone('UTC'));
    if(!$start||$start->format('Y-m-d\TH:i')!==$value)return [];
    $when=$start->getTimestamp();if($when<time()-60||$when>time()+604800)return [];
    return ['window_start'=>$when,'window_end'=>$when+60*(int)$duration];
}
function world_review_request(string $base,string $state,string $testState,string $action):void{
    $bid=$_POST['backup_id']??null;$confirm=$_POST['confirm']??null;
    if(!is_id($bid)||$confirm!==($action==='world_review_record'?'REVIEW ':'CANCEL ').substr($bid,0,8))fail(400,'Type the exact review confirmation');
    $dir=$base.'world-approvals';if(!is_dir($dir)||is_link($dir))fail(503,'Review store unavailable');
    $path=$dir.'/'.$bid.'.json';$cancel=$dir.'/'.$bid.'.cancel.json';
    $q=null;
    if($action==='world_review_record'){
        $e=world_review_evidence($base,$state,$testState,$bid,true);
        $sha=$_POST['plan_sha256']??null;$note=$_POST['note']??null;$window=world_review_window($_POST['window']??null,$_POST['duration']??null);
        if(!is_digest($sha)||!is_string($note)||strlen(trim($note))<1||strlen($note)>300||!$window)fail(400,'Supply a valid UTC maintenance window and review note');
        if(!$e||$sha!==$e['backup']['plan_sha256'])fail(409,'Verified recovery evidence is missing, stale or changed');
        $q=['schema'=>'hollowdeep-world-release-review-v1','status'=>'review-only','backup_id'=>$bid,'plan_id'=>$e['backup']['plan_id'],'artifact'=>$e['backup']['artifact'],
            'sha256'=>$e['backup']['sha256'],'plan_sha256'=>$sha,'pins'=>$e['plan']['pins'],'evidence_expires_at'=>$e['plan']['expires_at'],
            'requested_at'=>time(),'note'=>trim($note),'live_publication_authorized'=>false]+$window;
    }
    $lock=fopen($dir.'/lock','c');if(!$lock||!flock($lock,LOCK_EX))fail(503,'Review store unavailable');
    try{
        if($action==='world_review_record'){
            if(file_exists($path)||is_link($path)||file_exists($cancel)||is_link($cancel))fail(409,'Review already recorded; use a fresh recovery plan and backup');
            if(count(glob($dir.'/*.json')?:[])>=128)fail(507,'Review history limit reached; operator archive required');
            put_meta($path,$q);
        }else{
            $old=read_meta($path);
            if(($old['schema']??null)!=='hollowdeep-world-release-review-v1'||($old['backup_id']??null)!==$bid||file_exists($cancel)||is_link($cancel))fail(409,'Review unavailable or already cancelled');
            put_meta($cancel,['schema'=>'hollowdeep-world-release-review-cancellation-v1','backup_id'=>$bid,'cancelled_at'=>time()]);
        }
    }catch(Throwable $e){fail(503,'Could not save review');}
    finally{flock($lock,LOCK_UN);fclose($lock);}
}
function stage_artifact(string $base,string $kind,string $target,string $filename,int $size,?string $upload,?string $text,?string $parent=null):string{
    if(!function_exists('proc_open'))fail(503,'Validator unavailable');
    $lock=fopen($base.'staging/lock','c');
    if(!$lock||!flock($lock,LOCK_EX))fail(503,'Staging unavailable');
    try{
        $folders=glob($base.'staging/*',GLOB_ONLYDIR)?:[];
        if(count($folders)>=500)fail(507,'Staging limit reached; operator archive required');
        $total=0;foreach($folders as $folder)if(!is_link($folder)&&is_file($folder.'/payload')&&!is_link($folder.'/payload'))$total+=filesize($folder.'/payload');
        if($total+$size>1000000000)fail(507,'Staging storage limit reached');
        $id=bin2hex(random_bytes(16));$dir=$base.'staging/'.$id;
        if(!mkdir($dir,0700))fail(503,'Staging unavailable');
        $payload=$dir.'/payload';
        if($upload!==null){$ok=move_uploaded_file($upload,$payload);}
        else{$ok=is_string($text)&&file_put_contents($payload,$text,LOCK_EX)===$size;}
        if(!$ok||!chmod($payload,0600)||filesize($payload)!==$size)fail(503,'Draft save failed');
        $out=$dir.'/validation.json';$proc=proc_open(['/usr/bin/timeout','30s','/usr/bin/python3','-I',$base.(native_kind($kind)?'native_validator.py':'validator.py'),$kind,$payload,'--target',$target],
            [0=>['file','/dev/null','r'],1=>['file',$out,'w'],2=>['file','/dev/null','w']],$pipes);
        $exit=is_resource($proc)?proc_close($proc):1;$meta=read_meta($out);
        if(($exit!==0||empty($meta['valid']))&&!(native_kind($kind)&&($meta['valid']??null)===false&&isset($meta['errors'])))$meta=['valid'=>false,'kind'=>$kind,'target'=>$target,'error'=>(string)($meta['error']??'Validator failed')];
        $meta['id']=$id;$meta['filename']=substr(basename($filename),0,160);$meta['uploaded']=gmdate('c');
        if($parent!==null)$meta['parent_id']=$parent;
        put_meta($dir.'/meta.json',$meta);return $id;
    }finally{flock($lock,LOCK_UN);fclose($lock);}
}
if(isset($_GET['asset'])){
    if($_GET!==['asset'=>'css']||$method==='POST')fail(404,'Unknown asset');
    $p=$base.'studio.css';if(!is_file($p)||is_link($p))fail(503,'Asset unavailable');
    header('Content-Type: text/css');if($method==='GET')readfile($p);exit;
}
if(isset($_GET['template'])){
    if($_GET!==['template'=>'world-review']||$method==='POST')fail(404,'Unknown template');
    $p=$base.'world-review-template.json';if(!is_file($p)||is_link($p))fail(503,'Template unavailable');
    header('Content-Type: application/json');header('Content-Disposition: attachment; filename="world-review.json"');
    if($method==='GET')readfile($p);exit;
}
if(isset($_GET['download'])){
    $id=$_GET['download'];
    if(count($_GET)!==1||!is_string($id)||!preg_match('/\A[a-f0-9]{32}\z/',$id)||$method==='POST')fail(404,'Unknown download');
    $dir=$base.'staging/'.$id;$p=$dir.'/payload';
    if(is_link($dir)||is_link($p)||!is_file($p)||filesize($p)>15000000)fail(404,'Staged file unavailable');
    header('Content-Type: application/octet-stream');header('Content-Disposition: attachment; filename="staged-'.$id.'.bin"');header('Content-Length: '.filesize($p));
    if($method==='GET')readfile($p);exit;
}
$view=$_GET['view']??'uploads';$draft=$_GET['draft']??null;
if(!is_string($view)||!in_array($view,['uploads','editor','publishing','native','preview','sandbox','recovery','world-publishing','room-pilot','maintenance'],true)||array_diff(array_keys($_GET),['view','draft'])||
   ($_GET!==[]&&!isset($_GET['view']))||(array_key_exists('draft',$_GET)&&($view!=='editor'||!is_id($draft)||$method==='POST')))fail(404,'Unknown request');
$editMeta=[];$editText='';$previewResult=null;$previewId='';
if($draft!==null)[$editMeta,$editText]=help_draft($base,$draft);
$catalog=read_meta($base.'results/catalog.json');$active=catalog_active($catalog);
$kinds=['help'=>'Command help text','spell-help'=>'Spell help text','json'=>'JSON draft / manifest','csv'=>'CSV draft','xlsx'=>'Excel workbook','zip'=>'ZIP package','source-text'=>'Source text (review only)'];
$nativeKinds=['native-room'=>'Native room record','native-monsters'=>'Native monster table','native-items'=>'Native item table','native-bundle'=>'Native world bundle ZIP','world-review'=>'World review JSON (planning)'];
if($method==='POST'){
    if($view==='maintenance')fail(405,'Maintenance Monitor is read only');
    if(!is_string($_POST['csrf']??null)||!hash_equals($csrf,$_POST['csrf']))fail(403,'Invalid request token');
    $action=$_POST['action']??null;
    if($view==='room-pilot'&&$action!=='room_pilot_request')fail(400,'Only exact room pilot requests are accepted here');
    if($action==='room_pilot_request'){
        if($view!=='room-pilot')fail(400,'Use the Room Publishing Pilot');
        room_pilot_request($roomPilotOffer,$roomPilotOwner,$roomPilotInbox);
        header('Location: /admin/release-studio.php?view=room-pilot',true,303);exit;
    }elseif(in_array($action,['world_review_record','world_review_cancel'],true)){
        if($view!=='world-publishing')fail(400,'Use World Publishing Studio');
        world_review_request($base,$recoveryState,$sandboxState,$action);header('Location: /admin/release-studio.php?view=world-publishing',true,303);exit;
    }elseif(in_array($action,['recovery_plan','recovery_backup'],true)){
        if($view!=='recovery')fail(400,'Use Recovery Studio');
        recovery_queue($base,$recoveryInbox,$recoveryState,$sandboxState,$action==='recovery_plan'?'plan':'backup');header('Location: /admin/release-studio.php?view=recovery',true,303);exit;
    }elseif($action==='sandbox_test'){
        if($view!=='sandbox'||!is_id($_POST['id']??null))fail(400,'Choose a validated native artifact');
        sandbox_request($base,$sandboxInbox,$sandboxState,$_POST['id']);header('Location: /admin/release-studio.php?view=sandbox',true,303);exit;
    }elseif($action==='world_preview'){
        if($view!=='preview'||!is_id($_POST['id']??null))fail(400,'Choose a validated native artifact');
        $previewId=$_POST['id'];$previewResult=world_preview($base,$previewId);
    }elseif($action==='upload'){
        $kind=$_POST['kind']??null;$target=$_POST['target']??'';$f=$_FILES['file']??null;
        if(!is_string($kind)||!isset($kinds[$kind])&&!isset($nativeKinds[$kind])||!is_string($target)||strlen($target)>20||!is_array($f)||($f['error']??1)!==UPLOAD_ERR_OK||
           !is_string($f['tmp_name']??null)||!is_uploaded_file($f['tmp_name'])||($f['size']??0)<=0||$f['size']>15000000)fail(400,'Choose a supported file up to 15 MB');
        stage_artifact($base,$kind,$target,(string)($f['name']??'upload'),(int)$f['size'],$f['tmp_name'],null);
        if(native_kind($kind)){header('Location: /admin/release-studio.php?view=native',true,303);exit;}
    }elseif($action==='save_help'){
        $kind=$_POST['kind']??null;$target=$_POST['target']??null;$text=$_POST['text']??null;$parent=$_POST['parent']??'';
        if(!is_string($kind)||!in_array($kind,['help','spell-help'],true)||!is_target($target)||
           !str_starts_with($target,$kind==='help'?'help.':'spell.')||!is_string($text)||strlen($text)<1||strlen($text)>65536||!is_string($parent)||($parent!==''&&!is_id($parent)))fail(400,'Choose a matching numbered help target and text up to 64 KB');
        if($parent!==''){
            [$previous,$old]=help_draft($base,$parent);
            if($previous['target']!==$target||$previous['kind']!==$kind)fail(400,'A revision must keep its original help target and file type');
        }
        stage_artifact($base,$kind,$target,$target.'.txt',strlen($text),null,$text,$parent===''?null:$parent);
    }elseif($action==='publish'){
        $id=$_POST['id']??null;$note=$_POST['note']??null;$confirm=$_POST['confirm']??null;$expected=$_POST['expected']??null;
        if(!is_string($id)||!preg_match('/\A[a-f0-9]{32}\z/',$id)||!is_string($note)||strlen(trim($note))<1||strlen($note)>300||!is_string($confirm)||!is_string($expected))fail(400,'Invalid approval');
        $meta=read_meta($base.'staging/'.$id.'/meta.json');$target=$meta['target']??'';
        if(empty($meta['valid'])||($meta['publication_class']??'')!=='existing-help-text'||!is_string($target)||!preg_match('/\A(?:help|spell)\.[0-9]{1,4}\z/',$target)||$confirm!=='PUBLISH '.$target)fail(400,'Only reviewed numbered help files may be queued');
        if(!$active||($catalog['targets'][$target]??null)!==$expected||!is_digest($expected))fail(409,'Publishing not enabled or baseline changed');
        $sha=$meta['sha256']??'';
        if(!is_string($sha)||!preg_match('/\A[a-f0-9]{64}\z/',$sha))fail(400,'Missing checksum');
        queue_release($base,['action'=>'publish','id'=>$id,'target'=>$target,'sha256'=>$sha,'expected_sha256'=>$expected,'note'=>trim($note),'requested'=>gmdate('c')]);
    }elseif($action==='rollback'){
        $release=$_POST['release_id']??null;$note=$_POST['note']??null;$confirm=$_POST['confirm']??null;$expected=$_POST['expected']??null;
        if(!is_id($release)||!is_string($note)||strlen(trim($note))<1||strlen($note)>300||!is_string($confirm)||!is_digest($expected))fail(400,'Invalid rollback approval');
        $r=read_meta($base.'results/'.$release.'.json');
        if(!rollback_candidate($r,$release,$catalog)||$expected!==$r['sha256'])fail(409,'Rollback unavailable; publication receipt, allowlist or live baseline changed');
        if($confirm!=='ROLLBACK '.$r['target'])fail(400,'Type the exact rollback confirmation');
        queue_release($base,['action'=>'rollback','id'=>rollback_id($release),'release_id'=>$release,'target'=>$r['target'],'sha256'=>$r['previous_sha256'],'expected_sha256'=>$expected,'note'=>trim($note),'requested'=>gmdate('c')]);
    }else fail(400,'Unknown action');
    if($action!=='world_preview'){header('Location: /admin/release-studio.php?view='.(in_array($action,['upload','save_help'],true)?'uploads':'publishing'),true,303);exit;}
}
header('Content-Type: text/html; charset=utf-8');if($method==='HEAD')exit;
$rows=[];foreach(glob($base.'staging/*',GLOB_ONLYDIR)?:[] as $path){$id=basename($path);if(preg_match('/\A[a-f0-9]{32}\z/',$id)&&!is_link($path)){$m=read_meta($path.'/meta.json');if($m)$rows[]=$m;}}
usort($rows,fn($a,$b)=>strcmp((string)$b['uploaded'],(string)$a['uploaded']));$rows=array_slice($rows,0,200);
?>
<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Release Studio | HollowDeep MUD</title><link rel="stylesheet" href="?asset=css"></head><body>
<header><nav><a href="/admin/dashboard.php">Admin Control Center</a><a href="/admin/content-workbench.php">Content Workbench</a><a href="/admin/staff-tools.php">Staff Operations</a></nav><h1>Release Studio</h1><p>Private staging, validation and controlled publishing. Uploaded files never execute.</p></header>
<main><nav class="studio-tabs" aria-label="Release Studio sections"><a href="?view=uploads"<?=($view==='uploads'?' aria-current="page"':'')?>>Uploads &amp; Validation</a><a href="?view=native"<?=($view==='native'?' aria-current="page"':'')?>>Native Game Files</a><a href="?view=preview"<?=($view==='preview'?' aria-current="page"':'')?>>World Change Preview</a><a href="?view=sandbox"<?=($view==='sandbox'?' aria-current="page"':'')?>>World Testing Sandbox</a><a href="?view=recovery"<?=($view==='recovery'?' aria-current="page"':'')?>>Backup &amp; Recovery</a><a href="?view=world-publishing"<?=($view==='world-publishing'?' aria-current="page"':'')?>>World Publishing</a><a href="?view=room-pilot"<?=($view==='room-pilot'?' aria-current="page"':'')?>>Room Publishing Pilot</a><a href="?view=maintenance"<?=($view==='maintenance'?' aria-current="page"':'')?>>Maintenance Monitor</a><a href="?view=editor"<?=($view==='editor'?' aria-current="page"':'')?>>Help Editor</a><a href="?view=publishing"<?=($view==='publishing'?' aria-current="page"':'')?>>Publishing</a></nav>
<?php if($view==='uploads'):?><section><h2>Upload and validate</h2><p>Only numbered help text can become a direct publication candidate. Other uploads need content-specific review, tests or builds before release.</p>
<form method="post" enctype="multipart/form-data"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="upload">
<label>File type<select name="kind"><?php foreach($kinds as $k=>$v):?><option value="<?=h($k)?>"><?=h($v)?></option><?php endforeach;?></select></label>
<label>Numbered help target (help / spell files only)<input name="target" placeholder="help.242 or spell.67" maxlength="20"></label>
<label>File (up to 15 MB)<input type="file" name="file" required></label><button type="submit">Upload and validate</button></form></section>
<?php elseif($view==='native'):?><section><h2>Native game file validator</h2><p>Validate the actual 32-bit world record format using the installed native ABI. Uploads are private, review-only, and never loaded into the running MUD. Where a fresh private ID catalog is available, the validator checks room, monster and item references against it. A catalog match confirms an ID only, not current gameplay behavior or approval.</p>
<form method="post" enctype="multipart/form-data" action="?view=native"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="upload">
<label>Native file type<select name="kind"><?php foreach($nativeKinds as $k=>$v):?><option value="<?=h($k)?>"><?=h($v)?></option><?php endforeach;?></select></label>
<label>Record target (single binary records only)<input name="target" placeholder="r02034, m08, or o08" maxlength="20"></label>
<label>File (up to 15 MB)<input type="file" name="file" required></label><button type="submit">Validate native file</button></form>
<details><summary>Supported formats and planning schema</summary><p>ZIP members: rooms/rNNNNN, objmon/mNN, objmon/oNN and world-review.json. No extraction, scripts, directories or nested archives.</p><p>JSON: schema hollowdeep-world-review-v1; arrays for rooms, monsters, items, spells, spawns, loot, quests and merchants; each row has a numeric ID. Spell status: live, planned or unlocated; acquisition references use room_id, scroll_id, merchant_id, quest_id or monster_id. External IDs are declarations; only supplied records or recent catalog matches are confirmed. Spell, quest and merchant IDs are not covered by the live ID catalog.</p><p><a href="?template=world-review">Download world review JSON template</a></p></details></section>
<?php elseif($view==='preview'):?><section><h2>World Change Preview</h2><p>Compare a validated native file with the recent private selected-field baseline. Only numeric exits, spawn IDs, monster statistics, carry IDs, item statistics and scroll references are compared. Unchanged selected fields do not imply identical binary files. This is review-only.</p>
<form method="post" action="?view=preview"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="world_preview"><label>Validated native artifact<select name="id" required><option value="">Select staged native file</option><?php foreach($rows as $m):if(($m['valid']??null)!==true||($m['publication_class']??null)!=='review-only'||!preview_kind($m['kind']??null)||!is_id($m['id']??null))continue;?><option value="<?=h($m['id'])?>"<?=$previewId===$m['id']?' selected':''?>><?=h((string)($m['filename']??'Native package'))?> · <?=h((string)($m['target']??''))?> · <?=h((string)($m['uploaded']??''))?></option><?php endforeach;?></select></label><button type="submit">Compare staged with live baseline</button></form>
<p>Omitted rooms are never treated as deletions. A replacement table can omit existing occupied slots; those are proposed removals, not live changes. Planning JSON is never treated as a binary change.</p></section>
<?php if(is_array($previewResult)):?><section><h2>Comparison result</h2><?php if(empty($previewResult['valid'])):?><p class="error"><?=h((string)($previewResult['error']??'World preview unavailable'))?></p><?php foreach(($previewResult['errors']??[]) as $err):?><p><?=h((string)$err)?></p><?php endforeach;?><?php else:?>
<p>Review only · Baseline time <?=h(gmdate('Y-m-d H:i:s',(int)$previewResult['baseline_generated_at']))?> UTC · No publishing approval</p>
<?php $skips=array_sum($previewResult['skipped_files']??[]);$unknown=array_sum($previewResult['unknown_slots']??[]);if($skips||$unknown):?><p class="error">Partial baseline: <?=h((string)$skips)?> unsupported files, <?=h((string)$unknown)?> unsupported occupied slots. Reverse-dependency coverage is incomplete. Missing records are not proof of absence.</p><?php endif;?>
<div class="table-wrap"><table><thead><tr><th>Records</th><th>Added candidates</th><th>Changed</th><th>Proposed removals</th><th>Unverified</th><th>Same selected fields</th></tr></thead><tbody><?php foreach(['rooms','monsters','items'] as $k):$sum=$previewResult['summary'][$k]??[];?><tr><th><?=h(ucfirst($k))?></th><?php foreach(['added','changed','removed','unverified','same_selected'] as $status):?><td><?=h((string)($sum[$status]??0))?></td><?php endforeach;?></tr><?php endforeach;?></tbody></table></div>
<?php if(!empty($previewResult['unverified_groups'])):?><p class="error"><?=h((string)$previewResult['unverified_groups'])?> supplied table groups have an unsupported live baseline; removals cannot be determined for those groups.</p><?php endif;?>
<h3>Selected field changes</h3><p>Showing <?=h((string)$previewResult['detail_shown'])?> of <?=h((string)$previewResult['detail_total'])?> differing or unverified records. Lists longer than 20 entries are abbreviated.</p>
<?php foreach(($previewResult['rows']??[]) as $row):?><details><summary><?=h(ucfirst((string)$row['section']))?> #<?=h((string)$row['id'])?> · <?=h(str_replace('_',' ',(string)$row['status']))?></summary><?php if(!$row['fields']):?><p>No comparable selected fields.</p><?php else:?><div class="table-wrap"><table><thead><tr><th>Selected field</th><th>Live baseline</th><th>Staged</th></tr></thead><tbody><?php foreach($row['fields'] as $f):?><tr><th><?=h(str_replace('_',' ',(string)$f['field']))?></th><td><?=h((string)$f['before'])?></td><td><?=h((string)$f['after'])?></td></tr><?php endforeach;?></tbody></table></div><?php endif;?></details><?php endforeach;?>
<h3>Reverse dependency warnings</h3><p><?=h((string)$previewResult['impact_total'])?> known references would point to proposed removed IDs if these tables replaced live files. This checks selected exits, room spawn references, monster carry, and item scroll references, not complete quest, merchant, loot or player data.</p><?php if(!empty($previewResult['impacts'])):?><ul><?php foreach($previewResult['impacts'] as $impact):?><li><?=h((string)$impact['from_section'])?> #<?=h((string)$impact['from_id'])?> · <?=h(str_replace('_',' ',(string)$impact['field']))?> → <?=h((string)$impact['to_section'])?> #<?=h((string)$impact['to_id'])?></li><?php endforeach;?></ul><?php endif;?>
<?php if(!empty($previewResult['manifest_planning_only'])):?><p>The bundle includes planning JSON; those declarations do not count as binary additions or removals.</p><?php endif;?>
<?php if(!empty($previewResult['warnings'])):?><details><summary>Native validation reference warnings</summary><ul><?php foreach($previewResult['warnings'] as $warning):?><li><?=h((string)$warning)?></li><?php endforeach;?></ul></details><?php endif;?>
<?php endif;?></section><?php endif;?>
<?php elseif($view==='sandbox'): $testCatalog=read_meta($sandboxState.'/catalog.json');$testActive=sandbox_active($testCatalog);?><section><h2>World Testing Sandbox</h2>
<p>Run actual native ELF32 room, monster and item loader checks in a disposable filesystem containing only your staged native records. No production world, player saves, public port, combat simulation, or publishing. A passing loader test is advisory, not approval.</p>
<p class="<?=$testActive?'ok':'error'?>"><?=$testActive?'Test worker online':'Test worker offline or awaiting refresh'?></p>
<?php if($testActive):?><p>Reviewed engine source <code><?=h(substr($testCatalog['engine_commit'],0,12))?></code> · Limit 128 loadable records · One request per staged revision</p>
<form method="post" action="?view=sandbox"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="sandbox_test"><label>Validated native artifact<select name="id" required><option value="">Select staged native file</option><?php foreach($rows as $m):if(($m['valid']??null)!==true||($m['publication_class']??null)!=='review-only'||!preview_kind($m['kind']??null)||!is_id($m['id']??null)||is_dir($sandboxInbox.'/'.$m['id']))continue;?><option value="<?=h($m['id'])?>"><?=h((string)($m['filename']??'Native package'))?> · <?=h((string)($m['target']??''))?> · <?=h((string)($m['uploaded']??''))?></option><?php endforeach;?></select></label><button type="submit">Queue native loader test</button></form><?php endif;?>
<p>Refresh this page for test receipts. Planning JSON, empty tables, and unresolved external dependencies are not runtime-tested. Split larger packages into smaller tests.</p><p><a href="?view=sandbox">Refresh test status</a></p></section>
<section><h2>Test receipts</h2><?php $shown=0;foreach($rows as $m):$id=$m['id']??null;if(!is_id($id)||!is_dir($sandboxInbox.'/'.$id)||is_link($sandboxInbox.'/'.$id))continue;$shown++;$q=read_meta($sandboxInbox.'/'.$id.'/request.json');$r=read_meta($sandboxState.'/'.$id.'.json');$status=$r['status']??'queued';if(!in_array($status,['queued','processing','passed','failed','rejected','interrupted'],true))$status='unavailable';if(($q['sha256']??null)!==($m['sha256']??'')||($r&&($r['sha256']??null)!==($m['sha256']??'')&&$status!=='rejected'))$status='checksum mismatch';?>
<article><h3><?=h((string)$m['filename'])?></h3><p class="<?=$status==='passed'?'ok':(in_array($status,['failed','rejected','interrupted','checksum mismatch'],true)?'error':'')?>"><?=h(ucfirst($status))?> · Review only</p>
<p>Artifact SHA-256 <code><?=h((string)($q['sha256']??''))?></code></p>
<?php if(in_array($status,['passed','failed'],true)):?><p><?=h((string)($r['passed']??0))?> passed / <?=h((string)($r['required']??0))?> required · <?=h((string)($r['attempted']??0))?> attempted · <?=h((string)($r['empty_tables']??0))?> empty tables (not loaded) · <?=h((string)($r['validation_warnings']??0))?> offline validation warnings</p>
<p>Loader build <code><?=h((string)($r['probe_sha256']??''))?></code></p><details><summary>Individual native loader checks</summary><ul><?php foreach(($r['checks']??[]) as $row):?><li><?=h((string)($row['kind']??''))?> #<?=h((string)($row['id']??''))?> · <?=h((string)($row['status']??''))?></li><?php endforeach;?></ul></details><?php endif;?>
<?php if($status==='rejected'&&!empty($r['error'])):?><p class="error"><?=h((string)$r['error'])?></p><?php endif;?></article><?php endforeach;if(!$shown):?><p>No test requests yet.</p><?php endif;?></section>
<?php elseif($view==='recovery'):
$test=read_meta($sandboxState.'/catalog.json');$recoveryOnline=recovery_active(read_meta($recoveryState.'/catalog.json'),$test);?>
<section><h2>Backup &amp; Recovery Studio</h2>
<p>Generate an exact-file recovery plan for a staged native package that passed the World Testing Sandbox. Approve a separate private backup and checksum rehearsal before a future publication. No live restore or world publishing is available.</p>
<p class="<?=$recoveryOnline?'ok':'error'?>"><?=$recoveryOnline?'Recovery worker online':'Recovery worker offline or awaiting commissioning'?></p>
<?php if($recoveryOnline):?><form method="post" action="?view=recovery"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="recovery_plan">
<label>Passed native artifact<select name="id" required><option value="">Select tested native package</option><?php foreach($rows as $m):if(!is_id($m['id']??null)||!recovery_eligible($m,$test,read_meta($sandboxState.'/'.$m['id'].'.json')))continue;?><option value="<?=h($m['id'])?>"><?=h((string)($m['filename']??'Native package'))?> · <?=h((string)($m['target']??''))?></option><?php endforeach;?></select></label>
<button type="submit">Generate recovery plan</button></form><?php endif;?>
<p><a href="?view=recovery">Refresh recovery status</a> · Plans expire after 30 minutes. Backups stay private on the server; there is no download or restore action.</p></section>
<section><h2>Recovery plans and receipts</h2>
<?php $jobs=glob($recoveryInbox.'/*.json')?:[];rsort($jobs);$usedPlans=[];foreach($jobs as $path){$q=read_meta($path);if(!is_id($q['id']??null)||!is_id($q['plan_id']??null))continue;$rr=read_meta($recoveryState.'/'.$q['id'].'.json');if(in_array($rr['status']??'queued',['queued','processing','backed-up','interrupted'],true))$usedPlans[$q['plan_id']]=true;}
foreach($jobs as $path):$q=read_meta($path);$job=$q['id']??null;if(!is_id($job)||!is_id($q['artifact']??null))continue;$r=read_meta($recoveryState.'/'.$job.'.json');$status=$r['status']??'queued';$plan=$r['plan']??[];?>
<article><h3><?=h(($q['action']??'')==='backup'?'Private backup':'Recovery plan')?> · <?=h(substr($job,0,8))?></h3>
<p class="<?=$status==='backed-up'?'ok':(in_array($status,['rejected','interrupted'],true)?'error':'')?>"><?=h(ucfirst((string)$status))?> · Review only</p>
<p>Artifact <code><?=h($q['artifact'])?></code> · SHA-256 <code><?=h((string)($q['sha256']??''))?></code></p>
<?php if($status==='planned'&&is_array($plan['rows']??null)):?><p>Expires <?=h(gmdate('Y-m-d H:i:s',(int)($plan['expires_at']??0)))?> UTC · Plan SHA-256 <code><?=h((string)($r['plan_sha256']??''))?></code></p>
<div class="table-scroll"><table><thead><tr><th>Native file</th><th>Change</th><th>Live SHA-256</th><th>Candidate SHA-256</th></tr></thead><tbody><?php foreach($plan['rows'] as $row):?><tr><td><code><?=h((string)($row['path']??''))?></code></td><td><?=h((string)($row['operation']??''))?></td><td><code><?=h((string)($row['live_sha256']??'Absent'))?></code></td><td><code><?=h((string)($row['candidate_sha256']??''))?></code></td></tr><?php endforeach;?></tbody></table></div>
<?php if($recoveryOnline&&($plan['expires_at']??0)>=time()&&!isset($usedPlans[$job])&&array_filter($plan['rows'],fn($x)=>($x['operation']??null)!=='unchanged')):?>
<form method="post" action="?view=recovery"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="recovery_backup"><input type="hidden" name="id" value="<?=h($q['artifact'])?>"><input type="hidden" name="plan_id" value="<?=h($job)?>"><input type="hidden" name="plan_sha256" value="<?=h((string)$r['plan_sha256'])?>"><label>Type BACKUP <?=h(substr($job,0,8))?><input name="confirm" required maxlength="15" autocomplete="off"></label><button type="submit">Approve private backup and rehearsal</button></form><?php endif;?>
<?php elseif($status==='backed-up'):?><p>Backup verified: <?=($r['backup_verified']??false)===true?'Yes':'No'?> · Disposable rehearsal verified: <?=($r['rehearsal_verified']??false)===true?'Yes':'No'?> · <?=h((string)($r['backup_bytes']??0))?> bytes copied. Live files were not written.</p>
<?php elseif($status==='rejected'):?><p><?=h((string)($r['error']??'Request rejected'))?></p><?php endif;?></article><?php endforeach;?>
<?php if(!$jobs):?><p>No recovery requests yet.</p><?php endif;?></section>
<?php elseif($view==='world-publishing'):
$reviewDir=$base.'world-approvals';$test=read_meta($sandboxState.'/catalog.json');$online=recovery_active(read_meta($recoveryState.'/catalog.json'),$test);?>
<section><h2>World Publishing Studio</h2>
<p>Prepare a release review with the validated upload, passed native test, exact recovery plan and verified backup rehearsal. This tab records review intent only. It cannot publish, restart, shut down, log out players or restore the live world.</p>
<p class="<?=$online?'ok':'error'?>"><?=$online?'Testing and recovery workers online':'Waiting for testing and recovery workers'?></p>
<ul><li>Native content: current test and staged checksum required.</li><li>Recovery: exact-file backup and rehearsal required.</li><li>Live player count and connection fence: not verified by this tab.</li><li>Live publication and rollback: disabled until separate operator commissioning.</li></ul>
<p>First publishing pilot scope: replacement of one existing room or exactly one occupied monster/item record in a single table. Additions, removals and multi-file changes remain review-only. The isolated transaction proof is not a live publisher.</p>
<p>The staged checksum is rechecked when recording a review. The maintenance time is a proposed UTC window, not a scheduled server action. Recheck all files and verify the realm is empty at that time.</p></section>
<section><h2>Packages ready for review</h2>
<?php $available=0;if($online):foreach(glob($recoveryState.'/*.json')?:[] as $path):
$bid=basename($path,'.json');if(!is_id($bid)||file_exists($reviewDir.'/'.$bid.'.json'))continue;
$e=world_review_evidence($base,$recoveryState,$sandboxState,$bid,false);if(!$e)continue;$available++;$b=$e['backup'];$plan=$e['plan'];?>
<article><h3><?=h((string)($e['meta']['filename']??'Native package'))?></h3><p class="ok">Validated · Loader passed · Backup and rehearsal verified</p>
<p><?=h((string)$e['changed'])?> changed files · <?=h((string)$b['backup_bytes'])?> bytes backed up</p>
<p><?=world_pilot_shape($plan)?'Single-file replacement shape — independent record-level verification still required.':'Outside first publishing pilot scope — review only.'?></p>
<p>Artifact <code><?=h($b['artifact'])?></code> · SHA-256 <code><?=h($b['sha256'])?></code></p>
<p>Plan SHA-256 <code><?=h($b['plan_sha256'])?></code> · Evidence expires <?=h(gmdate('Y-m-d H:i',$plan['expires_at']))?> UTC</p>
<div class="table-scroll"><table><thead><tr><th>Native record</th><th>Change</th><th>Live SHA-256</th><th>Candidate SHA-256</th></tr></thead><tbody><?php foreach($plan['rows'] as $row):?><tr><td><code><?=h($row['path'])?></code></td><td><?=h($row['operation'])?></td><td><code><?=h((string)($row['live_sha256']??'Absent'))?></code></td><td><code><?=h($row['candidate_sha256'])?></code></td></tr><?php endforeach;?></tbody></table></div>
<form method="post" action="?view=world-publishing"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="world_review_record"><input type="hidden" name="backup_id" value="<?=h($bid)?>"><input type="hidden" name="plan_sha256" value="<?=h($b['plan_sha256'])?>">
<label>Proposed maintenance start (UTC)<input type="datetime-local" name="window" required min="<?=h(gmdate('Y-m-d\TH:i'))?>" max="<?=h(gmdate('Y-m-d\TH:i',time()+604800))?>"></label>
<label>Proposed duration<select name="duration"><option value="15">15 minutes</option><option value="30" selected>30 minutes</option><option value="60">60 minutes</option><option value="120">120 minutes</option></select></label>
<label>Review note<textarea name="note" required maxlength="300" rows="3"></textarea></label>
<label>Type REVIEW <?=h(substr($bid,0,8))?><input name="confirm" required maxlength="15" autocomplete="off"></label><button type="submit">Record Admin release review</button></form>
</article><?php endforeach;endif;if(!$available):?><p>No packages currently have fresh matching test, plan and backup evidence. <a href="?view=recovery">Open Backup &amp; Recovery</a>.</p><?php endif;?></section>
<section><h2>Release review history</h2>
<?php $shown=0;foreach(array_reverse(glob($reviewDir.'/*.json')?:[]) as $path):$bid=basename($path,'.json');if(!is_id($bid))continue;$q=read_meta($path);if(($q['schema']??null)!=='hollowdeep-world-release-review-v1'||($q['backup_id']??null)!==$bid)continue;$shown++;
$cancelled=read_meta($reviewDir.'/'.$bid.'.cancel.json');$isCancelled=($cancelled['backup_id']??null)===$bid;
$expired=($q['evidence_expires_at']??0)<time();?>
<article><h3>Release review <?=h(substr($bid,0,8))?></h3><p><?=h($isCancelled?'Cancelled':($expired?'Evidence expired — repeat recovery review':'Recorded — not authorized for live publishing'))?></p>
<p>Proposed window <?=h(gmdate('Y-m-d H:i',(int)($q['window_start']??0)))?> – <?=h(gmdate('Y-m-d H:i',(int)($q['window_end']??0)))?> UTC</p>
<p>Artifact SHA-256 <code><?=h((string)($q['sha256']??''))?></code> · Plan SHA-256 <code><?=h((string)($q['plan_sha256']??''))?></code></p>
<p><?=h((string)($q['note']??''))?></p>
<?php if(!$isCancelled):?><form method="post" action="?view=world-publishing"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="world_review_cancel"><input type="hidden" name="backup_id" value="<?=h($bid)?>"><label>Type CANCEL <?=h(substr($bid,0,8))?><input required name="confirm" maxlength="15" autocomplete="off"></label><button type="submit">Cancel review</button></form><?php endif;?></article>
<?php endforeach;if(!$shown):?><p>No release reviews recorded.</p><?php endif;?></section>
<?php elseif($view==='room-pilot'):
$o=room_pilot_offer($roomPilotOffer,$roomPilotOwner);$intake=room_pilot_inbox($roomPilotInbox);?>
<section><h2>Room Publishing Pilot</h2>
<p>One existing room only: Main Street, Oceancrest (#1005). The proposed change adds a sentence to the long description. Exits, flags, spawns, items and all other rooms remain unchanged.</p>
<blockquote>The worn paving stones bear the marks of many footsteps.</blockquote>
<p>The website records an exact Admin request only. It cannot issue a native permit, restart the game, write a world record, or restore a backup. An independently authorized operator must approve the exact before/after SHA-256 values, verify a backup, and use the empty-realm maintenance gate.</p>
<?php if(!$o||!$intake):?><p class="error">Room pilot intake offline — no current protected operator offer.</p>
<?php else:$queued=file_exists($roomPilotInbox.'/'.$o['id'].'.json')||is_link($roomPilotInbox.'/'.$o['id'].'.json');?>
<dl><dt>Offered action</dt><dd><?=h(ucfirst($o['action']))?> (request only)</dd><dt>Exact target</dt><dd><code><?=h($o['target'])?></code></dd>
<dt>Current checksum</dt><dd><code><?=h($o['before_sha256'])?></code></dd><dt>Replacement checksum</dt><dd><code><?=h($o['after_sha256'])?></code></dd>
<dt>Request deadline (UTC)</dt><dd><?=h(gmdate('Y-m-d H:i:s',$o['expires_at']))?></dd></dl>
<?php if($queued):?><p class="ok">Admin request recorded. Awaiting independent operator review; no native permit issued by this website.</p>
<?php else:?><form method="post" action="?view=room-pilot">
<input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="room_pilot_request">
<?php foreach(['id','review_sha256','before_sha256','after_sha256'] as $k):?><input type="hidden" name="<?=h($k)?>" value="<?=h($o[$k])?>"><?php endforeach;?>
<label>Approval note<input name="note" maxlength="300" required></label>
<label>Type <?=h(strtoupper($o['action']).' ROOM 1005')?> to confirm<input name="confirm" maxlength="32" required autocomplete="off"></label>
<button type="submit">Record <?=h($o['action'])?> request</button></form><?php endif;?>
<?php endif;?>
<p><a href="?view=maintenance">Maintenance Monitor</a> shows separately verified operator receipts. Rollback will require its own fresh operator offer and Admin request.</p></section>
<?php elseif($view==='maintenance'):
$m=maintenance_status($maintenanceStatus,$maintenanceStatusOwner);?>
<section><h2>Maintenance Monitor</h2>
<p>Read-only status for the separately commissioned native world publishing coordinator. This tab cannot start or stop the MUD, write world files, authorize publication, disconnect players or restore backups.</p>
<?php if(!$m):?><p class="error">Operator status unavailable — native publication is not confirmed as commissioned.</p>
<?php else:$historical=$m['updated_at']<time()-300;?>
<p class="<?=(in_array($m['status'],['needs-operator'],true)?'error':'')?>"><?=h($historical?'Historical operator receipt': 'Latest operator receipt')?>: <strong><?=h($m['status'])?></strong></p>
<dl><dt>Operation</dt><dd><?=h($m['action'])?></dd><dt>Release</dt><dd><code><?=h($m['id'])?></code></dd><dt>Exact native target</dt><dd><code><?=h($m['target'])?></code></dd><dt>Recorded UTC</dt><dd><?=h(gmdate('Y-m-d H:i:s',$m['updated_at']))?></dd></dl>
<?php if($m['status']==='needs-operator'):?><p class="error">Operator reconciliation required; do not retry or reopen manually without verifying the durable journal and native state.</p><?php endif;?>
<?php endif;?>
<p>A recorded status does not establish current connection count, service availability, or authorization. Live maintenance must verify the connection fence and zero established native connections independently.</p>
<h3>Isolated lifecycle proof</h3>
<p class="ok">Systemd and browser bridge proof passed. <a href="https://github.com/soulkeeper420420/HollowDeep-MUD/actions/runs/52030006302">View the recorded CI test</a>.</p>
<p>The test used disposable services, synthetic room bytes and the real browser bridge to verify occupied-session deferral, maintenance fencing, private restart, compensation, publish and rollback. The production service still requires exact-target commissioning and independent operator approval.</p>
<h3>Before a native release</h3>
<ol><li><a href="?view=native">Validate the exact native file</a> and <a href="?view=preview">review its changes</a>.</li><li><a href="?view=sandbox">Run the isolated native engine test</a> and <a href="?view=recovery">create a verified backup</a>.</li><li><a href="?view=world-publishing">Record an Admin release review</a> for one existing record and its maintenance window.</li><li>A separate operator must confirm the exact target and full before/after SHA-256 digests and issue a short-lived protected permit. The website review does not grant that permit.</li><li>The commissioned operator must verify empty ingress, the installed bytes and runtime before reopening. Rollback requires its own independent approval.</li></ol>
<p>Native world writes remain disabled from this website. The REPORT help-file pilot is separate.</p></section>
<?php elseif($view==='editor'):?><section><h2><?=$draft===null?'Create help draft':'Revise staged help draft'?></h2>
<p>Write command or spell help directly in your browser. Saving creates a new private staged file and runs the same validator as an upload. It does not publish anything.</p>
<?php if($draft!==null):?><p>Based on draft <code><?=h($draft)?></code>. The original stays unchanged. <a href="?view=editor">Create a new draft instead</a></p><?php endif;?>
<form method="post" action="?view=editor"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="save_help"><input type="hidden" name="parent" value="<?=h((string)$draft)?>">
<label>File type<select name="kind"><option value="help"<?=($editMeta['kind']??'help')==='help'?' selected':''?>>Command help</option><option value="spell-help"<?=($editMeta['kind']??'')==='spell-help'?' selected':''?>>Spell help</option></select></label>
<label>Numbered target<input name="target" required maxlength="20" placeholder="help.242 or spell.67" value="<?=h((string)($editMeta['target']??''))?>"></label>
<label>Help text<textarea class="help-editor" name="text" rows="20" maxlength="65536" required>
<?=h($editText)?></textarea></label>
<button type="submit">Save draft &amp; validate</button></form></section>
<?php else:?><section><h2>Publication status</h2><p><?=$active?'Controlled help publishing is enabled for the operator-approved targets.':'Live publishing is disabled or the operator-controlled worker is offline. A fresh worker catalog and allowlist are required.'?></p><?php if($active):?><h3>Approved live targets</h3><dl><?php foreach($catalog['targets'] as $t=>$hash):if(!is_target($t)||!is_digest($hash))continue;?><dt><?=h($t)?></dt><dd><code><?=h($hash)?></code></dd><?php endforeach;?></dl><?php endif;?><p><a href="?view=uploads">Upload and validate a file</a> before requesting publication.</p></section><?php endif;?>
<?php if(!in_array($view,['editor','preview','sandbox','recovery','world-publishing','room-pilot','maintenance'],true)):?>
<?php if($view==='native')$rows=array_values(array_filter($rows,fn($m)=>native_kind((string)($m['kind']??''))));
if($view==='uploads')$rows=array_values(array_filter($rows,fn($m)=>!native_kind((string)($m['kind']??''))));
if($view==='publishing')$rows=array_values(array_filter($rows,fn($m)=>!empty($m['valid'])&&($m['publication_class']??'')==='existing-help-text'));?>
<section><h2><?=$view==='uploads'?'Staged files':($view==='native'?'Native validation results':'Publication candidates')?></h2><div class="cards"><?php foreach($rows as $m):$id=(string)$m['id'];$result=read_meta($base.'results/'.$id.'.json');$q=read_meta($base.'requests/'.$id.'.json');$target=(string)($m['target']??'');$expected=$catalog['targets'][$target]??null;?>
<article><h3><?=h((string)$m['filename'])?></h3><p><?=h((string)$m['kind'])?> · <?=h((string)$m['uploaded'])?></p>
<p><a href="?download=<?=h($id)?>">Download staged file</a><?php if(!empty($m['valid'])&&($m['publication_class']??'')==='review-only'&&preview_kind($m['kind']??null)):?> · <a href="?view=preview">Compare world changes</a><?php endif;?><?php if(!empty($m['valid'])&&($m['publication_class']??'')==='existing-help-text'):?> · <a href="?view=editor&amp;draft=<?=h($id)?>">Edit as new draft</a><?php endif;?></p>
<?php if(is_id($m['parent_id']??null)):?><p>Revision of <a href="?view=editor&amp;draft=<?=h($m['parent_id'])?>"><?=h($m['parent_id'])?></a></p><?php endif;?>
<p class="<?=empty($m['valid'])?'error':'ok'?>"><?=empty($m['valid'])?'Rejected: '.h((string)($m['error']??'Validation failed')):'Validated for '.h((string)$m['publication_class'])?></p>
<?php if($view==='native'):?><p>Review only. Errors: <?=h((string)($m['error_count']??0))?> · Warnings: <?=h((string)($m['warning_count']??0))?></p>
<?php if(is_array($m['reference_counts']??null)):?><h4>Reference checks</h4><p><?=is_int($m['catalog_generated_at']??null)?'Private ID catalog checked at '.h(gmdate('Y-m-d H:i:s',(int)$m['catalog_generated_at'])).' UTC.':'No fresh catalog available when reviewed; external references remain unresolved.'?></p><?php if(is_array($m['catalog_skipped_files']??null)&&array_sum($m['catalog_skipped_files'])>0):?><p>Partial catalog: <?=h((string)array_sum($m['catalog_skipped_files']))?> unsupported record files were skipped. A missing match is not proof that a record does not exist.</p><?php endif;?><dl><?php foreach(['package'=>'In supplied package','catalog'=>'Matched recent live ID catalog','missing_catalog'=>'Not found in catalog','unresolved'=>'Unresolved other references','missing_package'=>'Missing in supplied table'] as $k=>$label):?><dt><?=h($label)?></dt><dd><?=h((string)($m['reference_counts'][$k]??0))?></dd><?php endforeach;?></dl><?php endif;?>
<?php if(is_array($m['counts']??null)):?><dl><?php foreach($m['counts'] as $key=>$count):?><dt><?=h(str_replace('_',' ',(string)$key))?></dt><dd><?=h((string)$count)?></dd><?php endforeach;?></dl><?php endif;?>
<?php foreach(['errors','warnings'] as $group):if(!empty($m[$group])&&is_array($m[$group])):?><details open><summary><?=h(ucfirst($group))?> (first 40)</summary><ul><?php foreach($m[$group] as $message):?><li><?=h((string)$message)?></li><?php endforeach;?></ul></details><?php endif;endforeach;endif;?>
<?php if(!empty($m['valid'])):?><dl><dt>SHA-256</dt><dd><?=h((string)$m['sha256'])?></dd><dt>Bytes</dt><dd><?=h((string)$m['bytes'])?></dd><?php if($target!==''):?><dt>Target</dt><dd><?=h($target)?></dd><?php endif;?></dl><?php endif;?>
<?php if(!empty($m['valid'])&&($m['publication_class']??'')==='existing-help-text'):
$preview=$base.'staging/'.$id.'/payload';if(is_file($preview)&&!is_link($preview)&&filesize($preview)<=65536):?>
<details><summary>Preview proposed help text</summary><pre><?=h((string)file_get_contents($preview))?></pre></details><?php endif;endif;?>
<?php if($view==='publishing'):?><?php if($result):?><p>Publication: <?=h((string)($result['status']??'Unknown'))?></p><?php elseif($q):?><p>Publication requested; awaiting independent worker validation.</p>
<?php elseif(!empty($m['valid'])&&($m['publication_class']??'')==='existing-help-text'&&is_digest($expected)&&$active):?>
<form method="post"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="publish"><input type="hidden" name="id" value="<?=h($id)?>"><input type="hidden" name="expected" value="<?=h($expected)?>"><p>Live baseline SHA-256: <code><?=h($expected)?></code></p><label>Approval note<input name="note" maxlength="300" required></label><label>Type PUBLISH <?=h($target)?> to confirm<input name="confirm" autocomplete="off" required></label><button>Request publication</button></form>
<?php endif;?><?php elseif(!empty($m['valid'])&&($m['publication_class']??'')==='existing-help-text'):?><p><a href="?view=publishing">Review in Publishing</a></p><?php endif;?></article><?php endforeach;?><?php if(!$rows):?><p><?=$view==='uploads'?'No uploads yet.':($view==='native'?'No native reviews yet.':'No validated help publication candidates yet.')?></p><?php endif;?></div></section>
<?php endif;?>
<?php if($view==='publishing'):
$history=[];
foreach(glob($base.'results/*.json')?:[] as $p){
    $rid=basename($p,'.json');if(!is_id($rid))continue;
    $r=read_meta($p);if($r)$history[$rid]=['receipt'=>$r,'request'=>[],'date'=>(string)($r['completed']??'')];
}
foreach(glob($base.'requests/*.json')?:[] as $p){
    $rid=basename($p,'.json');if(!is_id($rid)||isset($history[$rid]))continue;
    $q=read_meta($p);if($q)$history[$rid]=['receipt'=>[],'request'=>$q,'date'=>(string)($q['requested']??'')];
}
uasort($history,fn($a,$b)=>strcmp($b['date'],$a['date']));$history=array_slice($history,0,200,true);
?>
<section id="release-history"><h2>Release history &amp; recovery</h2>
<p>Verified backup receipts are retained independently of uploads. Each rollback needs its own administrator approval and backs up the current version first. Queued approvals expire after 15 minutes.</p>
<?php if(!$history):?><p>No publication or rollback requests yet.</p><?php endif;?>
<div class="cards"><?php foreach($history as $rid=>$entry):
$r=$entry['receipt'];$q=$entry['request'];$target=(string)($r['target']??$q['target']??'Unknown target');$status=(string)($r['status']??'queued');$action=(string)($r['action']??$q['action']??'publish');$rollback=rollback_id($rid);
$undo=read_meta($base.'results/'.$rollback.'.json');$undoQueued=is_file($base.'requests/'.$rollback.'.json');?>
<article><h3><?=h($target)?></h3>
<p class="<?=in_array($status,['published','rolled-back'],true)?'ok':(in_array($status,['needs-review','rejected'],true)?'error':'')?>"><?=h(ucfirst($action).' · '.$status)?></p>
<dl><dt>Release ID</dt><dd><?=h($rid)?></dd><dt>Timestamp</dt><dd><?=h($entry['date'])?></dd>
<?php if(isset($r['release_id'])||isset($q['release_id'])):?><dt>Original release</dt><dd><?=h((string)($r['release_id']??$q['release_id']))?></dd><?php endif;?>
<?php if(is_digest($r['sha256']??null)):?><dt>Result SHA-256</dt><dd><?=h($r['sha256'])?></dd><?php endif;?>
<?php if(($r['backup_verified']??null)===true&&is_digest($r['previous_sha256']??null)):?><dt>Backup</dt><dd class="ok">Verified before write</dd><dt>Backup SHA-256</dt><dd><?=h($r['previous_sha256'])?></dd><?php endif;?>
<?php if(isset($r['note'])||isset($q['note'])):?><dt>Approval note</dt><dd><?=h((string)($r['note']??$q['note']))?></dd><?php endif;?></dl>
<?php if(isset($r['message'])):?><p><?=h((string)$r['message'])?></p><?php endif;?>
<?php if($undo):?><p>Rollback: <?=h((string)($undo['status']??'Unknown'))?></p>
<?php elseif($undoQueued):?><p>Rollback requested; awaiting worker.</p>
<?php elseif(rollback_candidate($r,$rid,$catalog)):?>
<details><summary>Review rollback</summary><p>Restore backup SHA-256 <code><?=h($r['previous_sha256'])?></code>. Current expected SHA-256: <code><?=h($r['sha256'])?></code>.</p>
<form method="post"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="rollback"><input type="hidden" name="release_id" value="<?=h($rid)?>"><input type="hidden" name="expected" value="<?=h($r['sha256'])?>"><label>Rollback approval note<input name="note" maxlength="300" required></label><label>Type ROLLBACK <?=h($target)?> to confirm<input name="confirm" autocomplete="off" required></label><button>Request rollback</button></form></details>
<?php elseif($status==='published'):?><p>Rollback unavailable: publishing is offline, target is no longer allowlisted, or live content has changed.</p><?php endif;?>
</article><?php endforeach;?></div>
</section><?php endif;?></main></body></html>

<?php
declare(strict_types=1);
require '/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php';
require_admin();
header('Cache-Control: private, no-store');
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: same-origin');
header("Content-Security-Policy: default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'");
$base='/var/www/hollowdeep/app/hollowdeep-release-studio/';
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
if(isset($_GET['asset'])){
    if($_GET!==['asset'=>'css']||$method==='POST')fail(404,'Unknown asset');
    $p=$base.'studio.css';if(!is_file($p)||is_link($p))fail(503,'Asset unavailable');
    header('Content-Type: text/css');if($method==='GET')readfile($p);exit;
}
if(isset($_GET['download'])){
    $id=$_GET['download'];
    if(count($_GET)!==1||!is_string($id)||!preg_match('/\A[a-f0-9]{32}\z/',$id)||$method==='POST')fail(404,'Unknown download');
    $dir=$base.'staging/'.$id;$p=$dir.'/payload';
    if(is_link($dir)||is_link($p)||!is_file($p)||filesize($p)>15000000)fail(404,'Staged file unavailable');
    header('Content-Type: application/octet-stream');header('Content-Disposition: attachment; filename="staged-'.$id.'.bin"');header('Content-Length: '.filesize($p));
    if($method==='GET')readfile($p);exit;
}
$view=$_GET['view']??'uploads';
if(($_GET!==[] && count($_GET)!==1)||!is_string($view)||!in_array($view,['uploads','publishing'],true)||($_GET!==[]&&!isset($_GET['view'])))fail(404,'Unknown request');
$catalog=read_meta($base.'results/catalog.json');$active=catalog_active($catalog);
$kinds=['help'=>'Command help text','spell-help'=>'Spell help text','json'=>'JSON draft / manifest','csv'=>'CSV draft','xlsx'=>'Excel workbook','zip'=>'ZIP package','source-text'=>'Source text (review only)'];
if($method==='POST'){
    if(!is_string($_POST['csrf']??null)||!hash_equals($csrf,$_POST['csrf']))fail(403,'Invalid request token');
    $action=$_POST['action']??null;
    if($action==='upload'){
        $kind=$_POST['kind']??null;$target=$_POST['target']??'';$f=$_FILES['file']??null;
        if(!is_string($kind)||!isset($kinds[$kind])||!is_string($target)||strlen($target)>20||!is_array($f)||($f['error']??1)!==UPLOAD_ERR_OK||
           !is_string($f['tmp_name']??null)||!is_uploaded_file($f['tmp_name'])||($f['size']??0)<=0||$f['size']>15000000)fail(400,'Choose a supported file up to 15 MB');
        if(!function_exists('proc_open'))fail(503,'Validator unavailable');
        $uploadLock=fopen($base.'staging/lock','c');
        if(!$uploadLock||!flock($uploadLock,LOCK_EX))fail(503,'Staging unavailable');
        $folders=glob($base.'staging/*',GLOB_ONLYDIR)?:[];
        if(count($folders)>=500)fail(507,'Staging limit reached; operator archive required');
        $total=0;foreach($folders as $folder)if(!is_link($folder)&&is_file($folder.'/payload')&&!is_link($folder.'/payload'))$total+=filesize($folder.'/payload');
        if($total+$f['size']>1000000000)fail(507,'Staging storage limit reached');
        $id=bin2hex(random_bytes(16));$dir=$base.'staging/'.$id;
        if(!mkdir($dir,0700))fail(503,'Staging unavailable');
        $payload=$dir.'/payload';
        if(!move_uploaded_file($f['tmp_name'],$payload)||!chmod($payload,0600))fail(503,'Upload failed');
        $out=$dir.'/validation.json';$proc=proc_open(['/usr/bin/timeout','30s','/usr/bin/python3','-I',$base.'validator.py',$kind,$payload,'--target',$target],
             [0=>['file','/dev/null','r'],1=>['file',$out,'w'],2=>['file','/dev/null','w']],$pipes);
        $exit=is_resource($proc)?proc_close($proc):1;
        $meta=read_meta($out);
        if($exit!==0||empty($meta['valid']))$meta=['valid'=>false,'kind'=>$kind,'target'=>$target,'error'=>(string)($meta['error']??'Validator failed')];
        $meta['id']=$id;$meta['filename']=substr(basename((string)($f['name']??'upload')),0,160);$meta['uploaded']=gmdate('c');
        put_meta($dir.'/meta.json',$meta);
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
    header('Location: /admin/release-studio.php?view='.($action==='upload'?'uploads':'publishing'),true,303);exit;
}
header('Content-Type: text/html; charset=utf-8');if($method==='HEAD')exit;
$rows=[];foreach(glob($base.'staging/*',GLOB_ONLYDIR)?:[] as $path){$id=basename($path);if(preg_match('/\A[a-f0-9]{32}\z/',$id)&&!is_link($path)){$m=read_meta($path.'/meta.json');if($m)$rows[]=$m;}}
usort($rows,fn($a,$b)=>strcmp((string)$b['uploaded'],(string)$a['uploaded']));$rows=array_slice($rows,0,200);
?>
<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Release Studio | HollowDeep MUD</title><link rel="stylesheet" href="?asset=css"></head><body>
<header><nav><a href="/admin/dashboard.php">Admin Control Center</a><a href="/admin/content-workbench.php">Content Workbench</a><a href="/admin/staff-tools.php">Staff Operations</a></nav><h1>Release Studio</h1><p>Private staging, validation and controlled publishing. Uploaded files never execute.</p></header>
<main><nav class="studio-tabs" aria-label="Release Studio sections"><a href="?view=uploads"<?=($view==='uploads'?' aria-current="page"':'')?>>Uploads &amp; Validation</a><a href="?view=publishing"<?=($view==='publishing'?' aria-current="page"':'')?>>Publishing</a></nav>
<?php if($view==='uploads'):?><section><h2>Upload and validate</h2><p>Only numbered help text can become a direct publication candidate. Other uploads need content-specific review, tests or builds before release.</p>
<form method="post" enctype="multipart/form-data"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="upload">
<label>File type<select name="kind"><?php foreach($kinds as $k=>$v):?><option value="<?=h($k)?>"><?=h($v)?></option><?php endforeach;?></select></label>
<label>Numbered help target (help / spell files only)<input name="target" placeholder="help.242 or spell.67" maxlength="20"></label>
<label>File (up to 15 MB)<input type="file" name="file" required></label><button type="submit">Upload and validate</button></form></section>
<?php else:?><section><h2>Publication status</h2><p><?=$active?'Controlled help publishing is enabled for the operator-approved targets.':'Live publishing is disabled or the operator-controlled worker is offline. A fresh worker catalog and allowlist are required.'?></p><?php if($active):?><h3>Approved live targets</h3><dl><?php foreach($catalog['targets'] as $t=>$hash):if(!is_target($t)||!is_digest($hash))continue;?><dt><?=h($t)?></dt><dd><code><?=h($hash)?></code></dd><?php endforeach;?></dl><?php endif;?><p><a href="?view=uploads">Upload and validate a file</a> before requesting publication.</p></section><?php endif;?>
<?php if($view==='publishing')$rows=array_values(array_filter($rows,fn($m)=>!empty($m['valid'])&&($m['publication_class']??'')==='existing-help-text'));?>
<section><h2><?=$view==='uploads'?'Staged files':'Publication candidates'?></h2><div class="cards"><?php foreach($rows as $m):$id=(string)$m['id'];$result=read_meta($base.'results/'.$id.'.json');$q=read_meta($base.'requests/'.$id.'.json');$target=(string)($m['target']??'');$expected=$catalog['targets'][$target]??null;?>
<article><h3><?=h((string)$m['filename'])?></h3><p><?=h((string)$m['kind'])?> · <?=h((string)$m['uploaded'])?></p>
<p><a href="?download=<?=h($id)?>">Download staged file</a></p>
<p class="<?=empty($m['valid'])?'error':'ok'?>"><?=empty($m['valid'])?'Rejected: '.h((string)($m['error']??'Validation failed')):'Validated for '.h((string)$m['publication_class'])?></p>
<?php if(!empty($m['valid'])):?><dl><dt>SHA-256</dt><dd><?=h((string)$m['sha256'])?></dd><dt>Bytes</dt><dd><?=h((string)$m['bytes'])?></dd><?php if($target!==''):?><dt>Target</dt><dd><?=h($target)?></dd><?php endif;?></dl><?php endif;?>
<?php if(!empty($m['valid'])&&($m['publication_class']??'')==='existing-help-text'):
$preview=$base.'staging/'.$id.'/payload';if(is_file($preview)&&!is_link($preview)&&filesize($preview)<=65536):?>
<details><summary>Preview proposed help text</summary><pre><?=h((string)file_get_contents($preview))?></pre></details><?php endif;endif;?>
<?php if($view==='publishing'):?><?php if($result):?><p>Publication: <?=h((string)($result['status']??'Unknown'))?></p><?php elseif($q):?><p>Publication requested; awaiting independent worker validation.</p>
<?php elseif(!empty($m['valid'])&&($m['publication_class']??'')==='existing-help-text'&&is_digest($expected)&&$active):?>
<form method="post"><input type="hidden" name="csrf" value="<?=h($csrf)?>"><input type="hidden" name="action" value="publish"><input type="hidden" name="id" value="<?=h($id)?>"><input type="hidden" name="expected" value="<?=h($expected)?>"><p>Live baseline SHA-256: <code><?=h($expected)?></code></p><label>Approval note<input name="note" maxlength="300" required></label><label>Type PUBLISH <?=h($target)?> to confirm<input name="confirm" autocomplete="off" required></label><button>Request publication</button></form>
<?php endif;?><?php elseif(!empty($m['valid'])&&($m['publication_class']??'')==='existing-help-text'):?><p><a href="?view=publishing">Review in Publishing</a></p><?php endif;?></article><?php endforeach;?><?php if(!$rows):?><p><?=$view==='uploads'?'No uploads yet.':'No validated help publication candidates yet.'?></p><?php endif;?></div></section>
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

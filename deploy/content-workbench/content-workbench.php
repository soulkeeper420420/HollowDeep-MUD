<?php
declare(strict_types=1);
require '/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php';
require_admin();
header('Cache-Control: private, no-store');
header('Referrer-Policy: same-origin');
header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'");
$base = '/var/www/hollowdeep/app/hollowdeep-content-workbench/';
$dataDir = $base.'incoming/active/';
$method = $_SERVER['REQUEST_METHOD'] ?? '';
if (!in_array($method, ['GET','HEAD','POST'], true)) { header('Allow: GET, HEAD, POST'); http_response_code(405); exit; }
if (!isset($_SESSION['workbench_csrf'])) $_SESSION['workbench_csrf'] = bin2hex(random_bytes(32));
$csrf = $_SESSION['workbench_csrf'];
session_write_close();
function fail(int $status, string $message): void {
    http_response_code($status); header('Content-Type: application/json; charset=utf-8');
    echo json_encode(['error'=>$message]); exit;
}
function jsonout(array $data): void {
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($data, JSON_INVALID_UTF8_SUBSTITUTE|JSON_THROW_ON_ERROR); exit;
}
function read_json(string $file): array {
    if (!is_file($file) || is_link($file) || filesize($file)>25000000) throw new RuntimeException('Private workbench file unavailable');
    $v=json_decode(file_get_contents($file),true,512,JSON_THROW_ON_ERROR);
    if (!is_array($v)) throw new RuntimeException('Invalid workbench file');
    return $v;
}
function atomic_json(string $file,array $data): void {
    $encoded=json_encode($data,JSON_THROW_ON_ERROR | JSON_INVALID_UTF8_SUBSTITUTE);
    if(strlen($encoded)>25000000) throw new RuntimeException('Revision exceeds size limit');
    $tmp=tempnam(dirname($file),'.draft-');
    try {
        if ($tmp===false || file_put_contents($tmp,$encoded)!==strlen($encoded) || !chmod($tmp,0600) || !rename($tmp,$file))
            throw new RuntimeException('Revision storage failed');
    } finally { if($tmp!==false && is_file($tmp)) unlink($tmp); }
}
function revision(string $dir,int $n): array {
    return $n===0 ? ['revision'=>0,'time'=>null,'note'=>'Original workbook','edits'=>[]] : read_json($dir.'/rev-'.$n.'.json');
}
function public_revision(array $r): array { unset($r['edits']);return $r; }
function apply_edits(array $sheet,array $edits): array {
    foreach($sheet['rows'] as &$row) {
        foreach($edits[(string)$row['id']]??[] as $c=>$v) $row['cells'][(int)$c]=$v;
        $ix=array_flip($sheet['headers']);
        if(isset($ix['Dice count'],$ix['Dice sides'],$ix['Dice bonus'],$ix['Damage min'],$ix['Damage max'],$ix['Damage avg'])) {
            $n=$row['cells'][$ix['Dice count']];$s=$row['cells'][$ix['Dice sides']];$b=$row['cells'][$ix['Dice bonus']]??0;
            if(is_numeric($n)&&is_numeric($s)&&is_numeric($b)&&$n>0&&$s>0) {
                $row['cells'][$ix['Damage min']]=$n+$b;
                $row['cells'][$ix['Damage max']]=$n*$s+$b;
                $row['cells'][$ix['Damage avg']]=$n*($s+1)/2+$b;
            } else foreach(['Damage min','Damage max','Damage avg'] as $h) $row['cells'][$ix[$h]]=null;
        }
    } unset($row);
    return $sheet;
}
function validate_edits(array $sheet,array $changes): array {
    if(count($changes)>2000) fail(400,'Save no more than 2,000 cells at once.');
    $ids=array_fill_keys(array_column($sheet['rows'],'id'),true); $result=[];
    foreach($changes as $e) {
        if (!is_array($e) || !isset($e['row'],$e['column']) || !array_key_exists('value',$e) || !is_int($e['row']) || !is_int($e['column']) ||
            !isset($ids[$e['row']]) || empty($sheet['editable'][$e['column']])) fail(400,'Unknown or read-only cell.');
        $v=$e['value']; $c=$e['column'];
        if($v==='') $v=null;
        if($v!==null && !is_string($v) && !is_int($v) && !is_float($v)) fail(400,'Invalid cell value.');
        if($v!==null && !empty($sheet['numeric'][$c])) {
            if (!is_numeric($v) || !is_finite((float)$v) || abs((float)$v)>1e12) fail(400,'Enter a valid number.');
            $v=(float)$v; if(floor($v)===$v) $v=(int)$v;
        } elseif($v!==null) {
            $v=(string)$v; if(strlen($v)>8000 || str_contains($v,"\0")) fail(400,'Text is too long or invalid.');
        }
        $result[(string)$e['row']][(string)$c]=$v;
    }
    return $result;
}
$api=$_GET['api']??null;
if(isset($_GET['asset'])) {
    $kind=$_GET['asset'];
    $assets=['js'=>['editor.js','text/javascript; charset=utf-8'],'css'=>['editor.css','text/css; charset=utf-8']];
    if(count($_GET)!==1 || !is_string($kind) || !isset($assets[$kind]) || $method==='POST') fail(404,'Unknown asset.');
    [$name,$type]=$assets[$kind]; $p=$base.$name;
    if(!is_file($p)||is_link($p)) fail(503,'Workbench asset unavailable.');
    header('Content-Type: '.$type); if($method==='GET') readfile($p); exit;
}
if(isset($_GET['download'])) {
    if(count($_GET)!==1 || $_GET['download']!=='baseline' || $method==='POST') fail(404,'Unknown download.');
    $p=$dataDir.'HollowDeep_Content_Workbench.xlsx';
    if(!is_file($p)||is_link($p)) fail(503,'Original workbook unavailable.');
    header('Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
    header('Content-Disposition: attachment; filename="HollowDeep_Content_Workbench.xlsx"');
    header('Content-Length: '.filesize($p));
    if($method==='GET') readfile($p); exit;
}
if($api==='initialize') {
    if($method!=='POST') fail(405,'POST required.');
    if(!hash_equals($csrf,$_SERVER['HTTP_X_WORKBENCH_CSRF']??'')) fail(403,'Invalid request token.');
    if(is_dir($dataDir)||is_link(rtrim($dataDir,'/'))) fail(409,'Workbench is already initialized.');
    $incoming=$base.'incoming';$file=$_FILES['workbook']??null;
    if(!is_dir($incoming)||is_link($incoming)||!is_array($file)||($file['error']??1)!==UPLOAD_ERR_OK||
        !is_string($file['tmp_name']??null)||!is_uploaded_file($file['tmp_name'])||
        !is_string($file['name']??null)||strtolower(pathinfo($file['name'],PATHINFO_EXTENSION))!=='xlsx'||
        ($file['size']??0)<=0||$file['size']>15000000) fail(400,'Upload a valid XLSX file under 15 MB.');
    $lock=fopen($incoming.'/initialize.lock','c');
    if(!$lock||!flock($lock,LOCK_EX)) fail(503,'Initialization unavailable.');
    if(is_dir($dataDir)||is_link(rtrim($dataDir,'/'))) fail(409,'Workbench is already initialized.');
    if(!function_exists('proc_open')) fail(503,'Workbook validation is unavailable on this server.');
    $stage=$incoming.'/.stage-'.bin2hex(random_bytes(16));
    try {
        if(!mkdir($stage,0700)) throw new RuntimeException('Staging unavailable');
        $xlsx=$stage.'/HollowDeep_Content_Workbench.xlsx';$json=$stage.'/baseline.json';
        if(!move_uploaded_file($file['tmp_name'],$xlsx)||!chmod($xlsx,0600)) throw new RuntimeException('Workbook staging failed');
        $proc=proc_open(['/usr/bin/timeout','20s','/usr/bin/python3','-I',$base.'prepare.py',$xlsx,$json],
            [0=>['file','/dev/null','r'],1=>['file','/dev/null','w'],2=>['file','/dev/null','w']],$pipes);
        if(!is_resource($proc)||proc_close($proc)!==0||!is_file($json)||is_link($json)||filesize($json)>25000000) {
            throw new RuntimeException('Workbook validation failed');
        }
        if(!chmod($json,0600)||!rename($stage,rtrim($dataDir,'/'))) throw new RuntimeException('Initialization failed');
        jsonout(['initialized'=>true]);
    } catch(Throwable $e) {
        foreach(['HollowDeep_Content_Workbench.xlsx','baseline.json'] as $f) if(is_file($stage.'/'.$f)) unlink($stage.'/'.$f);
        if(is_dir($stage)) rmdir($stage);
        fail(400,'Workbook validation failed. Upload the original HollowDeep Content Workbench XLSX.');
    }
}
if($api!==null) {
    if(!is_string($api) || !in_array($api,['sheets','sheet','history','save','restore'],true)) fail(404,'Unknown action.');
    try {
        if (!is_file($dataDir.'baseline.json')) fail(503,'Initialize the private workbook first.');
        $baseline=read_json($dataDir.'baseline.json')['sheets'];
        $dir=$base.'revisions';
        if(!is_dir($dir)||is_link($dir)) fail(503,'Revision storage unavailable.');
        $lock=fopen($dir.'/lock','c');
        if(!$lock || !flock($lock,LOCK_EX)) fail(503,'Revision storage unavailable.');
        $head=is_file($dir.'/head.json') ? read_json($dir.'/head.json')['revision'] : 0;
        if(!is_int($head)||$head<0) throw new RuntimeException('Invalid revision');
        $current=revision($dir,$head);
        if($method==='HEAD') { header('Content-Type: application/json'); exit; }
        if($method==='GET'){
            if($api==='sheets') jsonout(['revision'=>$head,'sheets'=>array_map(fn($s)=>count($s['rows']),$baseline)]);
            if($api==='sheet') {
                $n=$_GET['name']??null;
                if(!is_string($n)||!isset($baseline[$n])) fail(404,'Unknown worksheet.');
                jsonout(['revision'=>$head,'sheet'=>apply_edits($baseline[$n],$current['edits'][$n]??[])]);
            }
            if($api==='history') {
                $list=[]; for($n=$head;$n>=max(0,$head-99);$n--) $list[]=public_revision(revision($dir,$n));
                jsonout(['revision'=>$head,'history'=>$list]);
            }
            fail(405,'POST required.');
        }
        if(!in_array($api,['save','restore'],true)) fail(405,'GET required.');
        if(!hash_equals($csrf,$_SERVER['HTTP_X_WORKBENCH_CSRF']??'')) fail(403,'Invalid request token.');
        if((int)($_SERVER['CONTENT_LENGTH']??0)>1000000) fail(413,'Request too large.');
        $raw=file_get_contents('php://input',false,null,0,1000001);
        if(strlen($raw)>1000000) fail(413,'Request too large.');
        try { $input=json_decode($raw,true,128,JSON_THROW_ON_ERROR); } catch(Throwable $e) { fail(400,'Invalid JSON.'); }
        if(!is_array($input)||($input['revision']??null)!==$head) fail(409,'Another administrator saved a revision. Reload before editing.');
        $note=$input['note']??'';
        if(!is_string($note)||trim($note)===''||strlen($note)>300) fail(400,'Enter a revision note (1–300 characters).');
        $edits=$current['edits'];
        if($api==='save') {
            $name=$input['sheet']??null;$changes=$input['changes']??null;
            if(!is_string($name)||!isset($baseline[$name])||!is_array($changes)||!$changes) fail(400,'Select a worksheet and edit cells.');
            foreach(validate_edits($baseline[$name],$changes) as $row=>$cells) foreach($cells as $column=>$value)
                $edits[$name][$row][$column]=$value;
        } else {
            $target=$input['target']??null;
            if(!is_int($target)||$target<0||$target>$head) fail(400,'Invalid revision.');
            $edits=revision($dir,$target)['edits']; $note="Restore revision ".$target.": ".$note;
        }
        if($head>=1000000) fail(507,'Revision limit reached.');
        $next=['revision'=>$head+1,'time'=>gmdate('c'),'note'=>$note,'edits'=>$edits];
        atomic_json($dir.'/rev-'.($head+1).'.json',$next);
        atomic_json($dir.'/head.json',['revision'=>$head+1]);
        jsonout(public_revision($next));
    } catch(Throwable $e) { error_log('Content Workbench storage/validation failure'); fail(503,'Private workbench temporarily unavailable.'); }
}
if($_GET!==[] || $method==='POST') fail(404,'Unknown request.');
header('Content-Type: text/html; charset=utf-8');
if($method==='HEAD') exit;
?>
<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="workbench-csrf" content="<?=htmlspecialchars($csrf,ENT_QUOTES,'UTF-8')?>">
<title>Content Workbench | HollowDeep MUD</title><link rel="stylesheet" href="?asset=css"><script type="module" src="?asset=js"></script></head>
<body><header><nav><a href="/admin/dashboard.php">Admin Control Center</a><a href="/admin/staff-tools.php">Staff Operations</a><a href="/admin/world-atlas.php">World Atlas</a></nav><h1>Content Workbench</h1><p>Edit game-content drafts; the live MUD is not modified. Original stats and source references remain in the downloadable baseline.</p></header>
<main>
<?php if (!is_file($dataDir.'baseline.json')): ?>
<section id="setup"><h2>Initialize private workbench</h2><p>Upload the HollowDeep Content Workbench XLSX once. It will be validated and stored outside the public website, creating revision zero. Only an administrator can upload it.</p>
<label>Workbook <input type="file" id="workbook" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"></label><button id="initialize">Initialize workbook</button><p id="setup-status" role="status"></p></section>
<?php else: ?>
<div class="toolbar"><label>Worksheet <select id="sheet"></select></label><label>Filter rows <input id="search" type="search" placeholder="Name, ID, room or text"></label><span id="revision">Loading…</span><a href="?download=baseline">Download original XLSX</a><button id="export">Export edited CSV</button></div>
<div class="toolbar"><button id="prev">Previous</button><span id="page"></span><button id="next">Next</button><span id="pending"></span></div>
<p id="status" role="status" aria-live="polite"></p><div class="table-wrap"><table id="grid"><thead></thead><tbody></tbody></table></div>
<section><h2>Save draft revision</h2><p>Blue cells are editable. Native catalog IDs, sources and formula results are protected. Use the New Items, New Monsters and New Spells worksheets for additions. CSV contains saved or pending display values, not Excel formulas.</p>
<div class="toolbar"><label>Revision note <input id="note" maxlength="300" placeholder="Describe the change"></label><button id="save" disabled>Save revision</button><button id="discard" disabled>Discard pending edits</button></div>
</section><section><h2>Revision history</h2><p>Restoring a prior revision creates a new revision. Review and test drafts before separately applying changes to the MUD.</p><div id="history"></div></section><?php endif; ?></main></body></html>

<?php
declare(strict_types=1);
require '/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php';
require_admin();
require '/var/www/hollowdeep/app/hollowdeep-appearance/appearance-lib.php';
header('Cache-Control: private, no-store');
header('Referrer-Policy: same-origin');
header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'none'; style-src 'self' 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'");
if(!isset($_SESSION['appearance_csrf']))$_SESSION['appearance_csrf']=bin2hex(random_bytes(32));
$csrf=$_SESSION['appearance_csrf'];session_write_close();
$method=$_SERVER['REQUEST_METHOD']??'';
if(!in_array($method,['GET','HEAD','POST'],true)){http_response_code(405);exit;}
function hd_app_esc(string $value): string {return htmlspecialchars($value,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
$error='';
if($method==='POST'){
    if(!isset($_POST['csrf'],$_POST['revision'])||!is_string($_POST['csrf'])||!is_string($_POST['revision'])||!hash_equals($csrf,$_POST['csrf'])||
       !in_array($_SERVER['HTTP_ORIGIN']??'', ['https://www.hollowdeepmud.com','https://hollowdeepmud.com'],true)||
       (int)($_SERVER['CONTENT_LENGTH']??0)>4096){http_response_code(403);exit;}
    try{
        $fields=$_POST;$revision=$fields['revision'];unset($fields['csrf'],$fields['revision']);
        hd_appearance_save($fields,$revision);header('Location: /admin/site-appearance.php',true,303);exit;
    }catch(InvalidArgumentException $e){http_response_code(400);$error='Settings were not saved. Use valid appearance choices.';}
    catch(LogicException $e){http_response_code(409);$error='Settings changed. Review the current choices and save again.';}
    catch(Throwable $e){http_response_code(400);$error='Settings were not saved. Use valid appearance choices.';}
}
try{$p=hd_appearance_read()??hd_appearance_default();$revision=hd_appearance_revision();}
catch(Throwable $e){http_response_code(503);exit('Appearance settings temporarily unavailable.');}
page_start('Site appearance');
echo '<main><p><a href="/admin/">Return to Admin</a></p><h1>Website appearance</h1><p>Shared defaults for the public website and player accounts. Personal player choices remain private. The game data, permissions and undiscovered rooms are not changed.</p>';
if($error!=='')echo '<p role="alert">'.hd_app_esc($error).'</p>';
echo '<form method="post"><input type="hidden" name="csrf" value="'.hd_app_esc($csrf).'"><input type="hidden" name="revision" value="'.hd_app_esc($revision).'">';
echo '<fieldset><legend>Branding</legend>';
foreach(['site_title'=>'Site title','site_tagline'=>'Site tagline'] as $key=>$label)echo '<label>'.hd_app_esc($label).'<input name="'.$key.'" maxlength="'.($key==='site_title'?48:72).'" value="'.hd_app_esc($p[$key]).'"></label>';
echo '</fieldset><fieldset><legend>Shared styling and dashboard defaults</legend>';
foreach(HD_APPEARANCE_OPTIONS as $key=>$options){
    echo '<label>'.hd_app_esc(ucwords(str_replace('_',' ',$key))).'<select name="'.$key.'">';
    foreach($options as $option)echo '<option value="'.$option.'"'.($p[$key]===$option?' selected':'').'>'.hd_app_esc(ucfirst($option)).'</option>';
    echo '</select></label>';
}
foreach(['background','surface','text','accent'] as $key)echo '<label>'.ucfirst($key).' (custom theme)<input type="color" name="'.$key.'" value="'.hd_app_esc($p[$key]).'"></label>';
echo '</fieldset><button>Save website defaults</button></form></main>';
page_end();

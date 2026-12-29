<?php
declare(strict_types=1);
require __DIR__.'/appearance-lib.php';
function check(bool $condition): void {if(!$condition)throw new RuntimeException('Test assertion failed');}
$dir=$argv[1]??'';if(!is_dir($dir)||!str_starts_with(basename($dir),'hd-appearance-test.'))exit(1);
$p=hd_appearance_default();$zero=str_repeat('0',64);
check(hd_appearance_read($dir)===null);
$p['site_title']='HollowDeep <test>';$p['theme']='ocean';$p['map_depth']='4';
hd_appearance_save($p,$zero,$dir);check(hd_appearance_read($dir)===$p);
$revision=hd_appearance_revision($dir);check($revision!==$zero);
check(str_contains(hd_appearance_css($p),'#102334')&&!str_contains(hd_appearance_css($p),'<test>'));
foreach(['theme'=>'javascript:evil','background'=>'#000000;display:none','site_title'=>"bad\ntext",'map_depth'=>'12'] as $k=>$v){
    $bad=$p;$bad[$k]=$v;try{hd_appearance_save($bad,$revision,$dir);throw new RuntimeException('Accepted bad setting');}catch(InvalidArgumentException $e){}
}
try{hd_appearance_save($p,$zero,$dir);throw new RuntimeException('Accepted stale revision');}catch(LogicException $e){}
check(hd_appearance_revision($dir)===$revision&&hd_appearance_read($dir)===$p);
echo "SITE_APPEARANCE_VALIDATION_AND_ATOMIC_REVISION_OK\n";

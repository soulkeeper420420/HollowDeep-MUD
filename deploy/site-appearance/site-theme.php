<?php
declare(strict_types=1);
require '/var/www/hollowdeep/app/hollowdeep-appearance/appearance-lib.php';
header('Content-Type: text/css; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
$method=$_SERVER['REQUEST_METHOD']??'';
if(!in_array($method,['GET','HEAD'],true)){http_response_code(405);exit;}
$p=hd_appearance_read();
if($p!==null&&$method==='GET')echo hd_appearance_css($p);

<?php
declare(strict_types=1);

require '/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php';
header('Cache-Control: private, no-store');
header('Referrer-Policy: same-origin');
header('X-Content-Type-Options: nosniff');
require_admin();
session_write_close();

$method = $_SERVER['REQUEST_METHOD'] ?? '';
if ($method !== 'GET' && $method !== 'HEAD') {
    header('Allow: GET, HEAD');
    http_response_code(405);
    exit;
}

$root = '/var/www/hollowdeep/app/hollowdeep-admin-atlas';
if (array_key_exists('asset', $_GET)) {
    $asset = $_GET['asset'];
    $types = ['js' => 'text/javascript; charset=utf-8', 'css' => 'text/css; charset=utf-8'];
    if (count($_GET) !== 1 || !is_string($asset) || !isset($types[$asset])) {
        http_response_code(404);
        exit;
    }
    $path = $root . '/atlas.' . $asset;
    if (!is_file($path)) {
        http_response_code(404);
        exit;
    }
    header('Content-Type: ' . $types[$asset]);
    if ($method === 'GET') {
        readfile($path);
    }
    exit;
}

if ($_GET !== [] && (!isset($_GET['room']) || count($_GET) !== 1 ||
    !is_string($_GET['room']) || !preg_match('/\A[0-9]{1,5}\z/', $_GET['room']))) {
    http_response_code(404);
    exit;
}
header("Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'");
header('Content-Type: text/html; charset=utf-8');
$raw = @file_get_contents('/var/lib/hollowdeep-atlas/world.json');
if ($raw === false || !is_file($root . '/atlas-view.php')) {
    http_response_code(503);
    if ($method === 'GET') {
        echo 'The world atlas is temporarily unavailable. <a href="/admin/dashboard.php">Return to Admin Control Center</a>.';
    }
    exit;
}
if ($method === 'GET') {
    // Native room names are text and cannot terminate the inert JSON element.
    $snapshot = str_replace('<', '\u003c', $raw);
    require $root . '/atlas-view.php';
}

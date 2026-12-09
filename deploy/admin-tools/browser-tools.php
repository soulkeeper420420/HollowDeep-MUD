<?php
declare(strict_types=1);

require '/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php';
header('Cache-Control: private, no-store');
header('Referrer-Policy: same-origin');
header('X-Content-Type-Options: nosniff');
$user = require_admin();
$root = '/var/www/hollowdeep/app/hollowdeep-admin-browser-tools';

$method = $_SERVER['REQUEST_METHOD'] ?? '';
if (array_key_exists('workflow', $_GET)) {
    if ($_GET !== ['workflow' => 'kista']) {
        http_response_code(404);
        exit;
    }
    $csrf = token();
    session_write_close();
    require $root . '/workflow/area-workflow.php';
    handle_area_workflow($user, $method, $csrf, $root, '/var/www/hollowdeep/app/area-workflow-data');
    exit;
}
session_write_close();
if ($method !== 'GET' && $method !== 'HEAD') {
    header('Allow: GET, HEAD');
    http_response_code(405);
    exit;
}

$asset = $_GET['asset'] ?? null;
$file = $_GET['file'] ?? null;
$files = [
    'index.json' => 'application/json',
    'hollowdeep-server-kit.tar.gz' => 'application/gzip',
    'hollowdeep-server-kit.sha256' => 'text/plain; charset=utf-8',
];

if ($asset !== null || $file !== null) {
    if ($file === null && is_string($asset) && preg_match('/\A((?:index|style)-[A-Za-z0-9_-]+)\.(js|css)\z/D', $asset, $match)) {
        $path = $root . '/assets/' . $asset;
        $type = $match[2] === 'js' ? 'text/javascript; charset=utf-8' : 'text/css; charset=utf-8';
    } elseif ($asset === null && is_string($file) && isset($files[$file])) {
        $path = $root . '/kit/' . $file;
        $type = $files[$file];
    } else {
        http_response_code(404);
        exit;
    }

    if (!is_file($path) || is_link($path)) {
        http_response_code(404);
        exit;
    }
    header('Content-Type: ' . $type);
    if ($file !== null && $file !== 'index.json') {
        header('Content-Disposition: attachment; filename="' . $file . '"');
    }
    if ($method === 'GET') readfile($path);
    exit;
}

$html = @file_get_contents($root . '/index.html');
if ($html === false) {
    http_response_code(503);
    exit('Builder tools are temporarily unavailable.');
}
$html = preg_replace_callback('~\./assets/((?:index|style)-[A-Za-z0-9_-]+\.(?:js|css))~D',
    static fn(array $match): string => '/admin/browser-tools.php?asset=' . $match[1], $html, -1, $count);
if ($html === null || $count !== 2) {
    http_response_code(503);
    exit('Builder tools are temporarily unavailable.');
}
header('Content-Type: text/html; charset=utf-8');
if ($method === 'GET') echo $html;

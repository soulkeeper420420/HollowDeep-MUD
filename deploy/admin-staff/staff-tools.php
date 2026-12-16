<?php
declare(strict_types=1);

require '/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php';
header('Cache-Control: private, no-store');
header('Referrer-Policy: same-origin');
header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; connect-src 'none'");
require_admin();
session_write_close();

$method = $_SERVER['REQUEST_METHOD'] ?? '';
if ($method !== 'GET' && $method !== 'HEAD') {
    header('Allow: GET, HEAD');
    http_response_code(405);
    exit;
}
if ($_GET !== []) {
    $asset = $_GET['asset'] ?? null;
    $files = ['js' => ['staff-tools.mjs', 'text/javascript; charset=utf-8'],
              'css' => ['staff-tools.css', 'text/css; charset=utf-8']];
    if (count($_GET) !== 1 || !is_string($asset) || !isset($files[$asset])) {
        http_response_code(404);
        exit;
    }
    [$name, $type] = $files[$asset];
    $path = '/var/www/hollowdeep/app/hollowdeep-admin-staff/' . $name;
    if (!is_file($path) || is_link($path)) {
        http_response_code(503);
        exit;
    }
    header('Content-Type: ' . $type);
    if ($method === 'GET') readfile($path);
    exit;
}
header('Content-Type: text/html; charset=utf-8');
if ($method === 'HEAD') exit;
?>
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Staff Operations | HollowDeep MUD</title>
<link rel="stylesheet" href="/admin/staff-tools.php?asset=css">
<script type="module" src="/admin/staff-tools.php?asset=js"></script>
</head>
<body>
<header class="masthead">
<div class="shell">
<nav aria-label="Admin navigation"><a href="/admin/dashboard.php">Admin Control Center</a><a href="/admin/world-atlas.php">World Atlas</a><a href="/admin/browser-tools.php">Area Studio</a><a href="/admin/browser-tools.php?view=code">Server Workshop</a></nav>
<p class="brand">HOLLOWDEEP / STAFF WORKSPACE</p>
<h1>Staff Operations</h1>
<p>Moderation, staff assignments, reward events and assigned-world building in one place.</p>
</div>
</header>
<main class="shell">
<aside class="notice">
<strong>Website administrator access is required.</strong>
<p>This workspace prepares native commands locally; it does not execute them. Website login does not prove an in-game staff role. Sign into the MUD with your own staff character, check <code>hstaff whoami</code>, and use only commands allowed by the native engine. The role selector is a planning filter, not a permission grant. No player saves, passwords, raw logs or server credentials are read here.</p>
</aside>

<section aria-labelledby="quick-title">
<h2 id="quick-title">Operations shortcuts</h2>
<div class="quick-grid">
<a class="tile" href="/browser-play/"><strong>Open game terminal</strong><span>Authenticate as your native staff character.</span></a>
<a class="tile" href="/admin/operations-overview.php"><strong>Operations Overview</strong><span>Existing investigation review and audit tools.</span></a>
<a class="tile" href="/admin/live-gm-console-v4.php"><strong>GM command reference</strong><span>Existing read-only native command inventory.</span></a>
<a class="tile" href="/admin/world-atlas.php"><strong>World Atlas</strong><span>Room lookup, exits and navigation.</span></a>
<a class="tile" href="/admin/browser-tools.php"><strong>Area Studio</strong><span>Build, preview and review area drafts.</span></a>
<a class="tile" href="/admin/browser-tools.php?view=code"><strong>Server Workshop</strong><span>Review source and prepare tested patches.</span></a>
</div>
</section>

<section class="panel" aria-labelledby="prepare-title">
<div class="section-head"><h2 id="prepare-title">Prepare a staff command</h2><span class="tag">Copy only</span></div>
<p>Choose the role of the character you intend to use and the action you want to prepare. The expanded Admin and Implementor permission policy requires the corresponding native release; older builds may deny these commands. Moderation targets, saved-account existence, staff hierarchy and audit availability are checked by the MUD, not this page.</p>
<noscript><p>Enable JavaScript to prepare commands. The reference tables and existing tools remain available.</p></noscript>
<div class="fields">
<label><span>Planning role</span><select id="planning-role"><option value="mod">Moderator</option><option value="implementor">Implementor</option><option value="admin">Admin</option><option value="owner">Owner</option></select></label>
<label><span>Action</span><select id="action" aria-label="Staff action"></select></label>
</div>
<div class="fields" id="fields"></div>
<p class="muted" id="action-note"></p>
<div class="buttons"><button type="button" id="prepare-command" disabled>Prepare command</button></div>
<label class="output"><span>Prepared command</span><textarea id="command-output" readonly rows="2" spellcheck="false" placeholder="No command prepared"></textarea></label>
<div class="buttons"><button type="button" id="copy-command" disabled>Copy command</button><a href="/browser-play/" target="_blank" rel="noopener noreferrer">Open game terminal</a></div>
<p id="status" role="status" aria-live="polite"></p>
</section>

<section aria-labelledby="matrix-title">
<h2 id="matrix-title">Staff responsibility matrix</h2>
<div class="table-wrap"><table>
<thead><tr><th scope="col">Role</th><th scope="col">Tools</th><th scope="col">Limits</th></tr></thead>
<tbody>
<tr><th scope="row">Moderator</th><td>Roster, announcements, review, mute, unmute, kick, game log, reward events.</td><td>Lower roles only; x1–5 events, 1–60 min.</td></tr>
<tr><th scope="row">Implementor</th><td>Moderator tools plus game logs, staff audit and builder range assignments.</td><td>Peers cannot moderate one another. Range management does not grant general world editing or staff role assignment.</td></tr>
<tr><th scope="row">Admin</th><td>All operational staff tools: role management, audit, range assignments, full-world building, targeted teleport/restore and events.</td><td>May appoint Admins; existing Admin/Owner roles and founder remain protected. x1–20 events, 1–1440 min.</td></tr>
<tr><th scope="row">Owner</th><td>All Admin operational tools; protected owner identity and owner-role management.</td><td>Founder/self protections; x1–20 events, 1–1440 min.</td></tr>
<tr><th scope="row">Native DM</th><td>Native world inspection and class-gated commands.</td><td>A staff role alone does not grant native class powers. Template edits additionally require Admin or Owner.</td></tr>
</tbody>
</table></div>
</section>

<section class="panel" aria-labelledby="native-title">
<h2 id="native-title">DM toolbox reference</h2>
<p>Check the running game with <code>*dm all</code> and <code>*dmhelp &lt;command&gt;</code>. A source change does not mean that the live engine has been upgraded.</p>
<div class="table-wrap"><table>
<thead><tr><th scope="col">Area</th><th scope="col">Commands</th></tr></thead>
<tbody>
<tr><th scope="row">Native inspection</th><td><code>*rcheck</code>, <code>*mcheck</code>, <code>*ocheck</code>, <code>*activec</code>, <code>*activeo</code>, <code>*cflags</code></td></tr>
<tr><th scope="row">Role-based aliases</th><td><code>*rbuild</code>, <code>*rset</code>, <code>*rdescribe</code>, <code>*link</code>, <code>*blist</code>, <code>*boot</code>, <code>*mute</code>, <code>*unmute</code></td></tr>
</tbody>
</table></div>
<details>
<summary>Development-candidate toolbox (not confirmed live)</summary>
<p>These later commands are listed for release planning only. Do not use them until the corresponding native build is installed and its help is available.</p>
<div class="table-wrap"><table>
<tbody>
<tr><th scope="row">Room building and spawns</th><td><code>*rname</code>, <code>*runlink</code>, <code>*rtraffic</code>, <code>*rspawn</code>, <code>*rperm</code>, <code>*rrespawn</code>, <code>*rpermobj</code>, <code>*rorespawn</code>, <code>*rlevels</code>, <code>*rflagset</code></td></tr>
<tr><th scope="row">Doors</th><td><code>*xdoor</code>, <code>*xflagset</code></td></tr>
<tr><th scope="row">Template and reference inspection</th><td><code>*rspawns</code>, <code>*mtemplate</code>, <code>*otemplate</code>, <code>*mrefs</code>, <code>*orefs</code></td></tr>
<tr><th scope="row">Native DM + Admin/Owner edits</th><td><code>*mset</code>, <code>*oset</code>, <code>*mcreate</code>, <code>*ocreate</code>, <code>*mcopy</code>, <code>*ocopy</code>, <code>*mloot</code>, <code>*mdescribe</code>, <code>*odescribe</code>, <code>*mbehavior</code>, <code>*owearslot</code></td></tr>
</tbody>
</table></div>
</details>
</section>
<section class="panel" aria-labelledby="routine-title">
<h2 id="routine-title">Staff shift checklist</h2>
<ol>
<li>Confirm your native character role and review the staff roster.</li>
<li>Review relevant moderation history before applying any sanction.</li>
<li>Check the current XP/gold event before changing it.</li>
<li>Verify assigned rooms, back up changes and test world edits in staging.</li>
<li>Confirm the command response; an audited attempt does not prove a successful change.</li>
</ol>
</section>
</main>
<footer class="shell">HollowDeep MUD · Staff Operations · Native game authority remains authoritative.</footer>
</body>
</html>

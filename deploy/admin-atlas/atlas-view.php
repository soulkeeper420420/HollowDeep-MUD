<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#111b18">
<title>HollowDeep World Atlas</title>
<link rel="stylesheet" href="/admin/world-atlas.php?asset=css">
</head>
<body>
<header><div class="shell"><nav aria-label="Admin navigation" class="admin-nav"><a href="/admin/dashboard.php">Admin Control Center</a><a href="/admin/browser-tools.php">Area Studio</a><a href="/admin/browser-tools.php?view=code">Server Workshop</a></nav><p class="brand">HollowDeep MUD</p><h1>World Atlas</h1><p id="stats" role="status"></p><noscript>The interactive atlas requires JavaScript.</noscript></div></header>
<main class="shell">
<section class="surface" aria-label="Map">
<div class="toolbar"><div class="mode"><button type="button" id="worldMode" aria-pressed="true">World map</button><button type="button" id="roomMode" aria-pressed="false">Nearby rooms</button></div>
<div class="tools"><label class="depth" id="depthControl" hidden>Range <select id="depth"><option value="1">1 exit</option><option value="2" selected>2 exits</option><option value="3">3 exits</option></select></label><button id="zoomOut" type="button" aria-label="Zoom out">−</button><button id="zoomIn" type="button" aria-label="Zoom in">+</button><button id="fit" type="button">Fit map</button></div></div>
<div class="stage"><p id="mapTooltip" hidden></p><canvas id="map" tabindex="0" aria-label="Interactive map. Use arrow keys to pan and plus or minus to zoom. Pick a room using search or the room list."></canvas><p id="mapHint"></p></div>
<div class="legend"><span><i class="dot gold"></i> Selected</span><span><i class="dot"></i> <span id="nodeLabel">Room group</span></span><span><i class="segment"></i> Recorded exit</span><span id="dashed" hidden><i class="segment dashed"></i> Conditional or hidden exit</span></div>
</section>
<aside>
<section class="surface card" aria-label="Find rooms">
<form id="searchForm"><label class="label" for="search">Find a room by name or number</label><div class="row"><input id="search" placeholder="Try Allakaren Circle" type="search" autocomplete="off"><button type="submit">Go</button></div></form>
<div id="results"></div>
<div class="jump" aria-label="Bookmarks"><button data-room="2002">Kista Stables</button><button data-room="8940">Expedition</button><button data-room="10000">Lyanden Trail</button></div>
<label class="label browse-label" for="group">Browse by room-number group</label><select id="group" class="group"></select>
<label class="label browse-label" for="roomList">Rooms in this group</label><select id="roomList" class="group"></select>
</section>
<section class="surface card" aria-label="Room details">
<div class="room-links history" aria-label="Room history"><button type="button" id="roomBack" aria-label="Previous room">← Back</button><button type="button" id="roomForward" aria-label="Next room">Forward →</button></div>
<p class="label" id="roomNumber"></p><h2 id="roomTitle" aria-live="polite"></h2>
<details id="description" class="description"><summary>Room description</summary><p id="roomDescription"></p></details>
<h3>Exits from this room</h3><div class="exits" id="exits"></div>
<details id="incomingDetails"><summary id="incomingSummary">Entrances to this room</summary><div class="exits" id="incoming"></div></details>
<div class="room-links"><button type="button" id="setStart">Set as start</button><button type="button" id="setEnd">Set as destination</button></div>
<label class="check"><input type="checkbox" id="spoilers"> Reveal hidden and invisible exits</label>
</section>
<details class="surface card" id="planner" open><summary>Route planner</summary>
<form class="route" id="routeForm">
<label><span class="label">Start room #</span><input id="start" inputmode="numeric" required placeholder="2002"></label>
<label><span class="label">Destination room #</span><input id="end" inputmode="numeric" required placeholder="8946"></label>
<button class="primary" type="submit">Find route</button>
</form><div id="directions" aria-live="polite"></div>
<div class="room-links" id="routeActions" hidden><button type="button" id="copyRoute">Copy MUD commands</button><span id="copyStatus" role="status"></span></div>
</details>
</aside>
</main>
<footer class="shell">Schematic positions show connections. Room groups use number ranges. Routes use recorded exits and may require keys, permissions, or other in-game conditions. Scripted travel may be missing. Only rooms with readable records appear in the atlas.</footer>
<script type="application/json" id="worldData"><?= $snapshot ?></script>
<script src="/admin/world-atlas.php?asset=js" defer></script>
</body>
</html>

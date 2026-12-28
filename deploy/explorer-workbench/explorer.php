<?php
declare(strict_types=1);
require __DIR__.'/common.php';
hd_header('Explorer’s Workbench','explorer');
?>
<link rel="stylesheet" href="assets/explorer.css">
<script src="assets/explorer-core.js" defer></script>
<script src="assets/explorer.js" defer></script>
<section class="hdx" id="hd-explorer" aria-labelledby="hdx-title">
  <header class="hdx-hero">
    <div>
      <div class="hdx-kicker">HOLLOWDEEP · PLAYER TOOLS</div>
      <h1 id="hdx-title">Explorer’s Workbench</h1>
      <p>Chart your own discoveries, keep directions close, and prepare for the next adventure.</p>
    </div>
    <div class="hdx-backup">
      <button type="button" id="hdx-export" class="hdx-button">Export backup</button>
      <button type="button" id="hdx-import" class="hdx-button">Import backup</button>
      <input id="hdx-file" type="file" accept=".json,application/json" hidden>
    </div>
  </header>
  <div class="hdx-local" id="hdx-storage"><span class="hdx-dot"></span><span>Saved in this browser, not linked to your MUD account. Export a backup before clearing browser data.</span></div>
  <p class="hdx-message" id="hdx-message" role="status" aria-live="polite"></p>
  <noscript><p class="hdx-message">Enable JavaScript to use the local notebook, map maker and calculators.</p></noscript>
  <nav class="hdx-tabs" aria-label="Explorer tools">
    <button type="button" data-panel="routes" aria-pressed="true">Saved directions <span id="hdx-route-count">0</span></button>
    <button type="button" data-panel="maps" aria-pressed="false">Map maker <span id="hdx-map-count">0</span></button>
    <button type="button" data-panel="notes" aria-pressed="false">Field notes &amp; checklist</button>
    <button type="button" data-panel="tools" aria-pressed="false">Quick tools</button>
  </nav>
  <section class="hdx-panel" id="hdx-routes" data-section="routes">
    <div class="hdx-section-head"><div><h2>Saved directions</h2><p>Build a route step by step. Check off each direction as you travel.</p></div><button class="hdx-button hdx-primary" type="button" id="hdx-new-route">+ New route</button></div>
    <div class="hdx-split">
      <aside class="hdx-card hdx-sidebar"><label for="hdx-route-search">Find a saved route</label><input id="hdx-route-search" type="search" placeholder="Search title or destination"><div id="hdx-route-list" class="hdx-stack"></div></aside>
      <div class="hdx-card hdx-main">
        <h3 id="hdx-route-heading">Create a route</h3>
        <form id="hdx-route-form">
          <label>Route name<input id="hdx-route-title" maxlength="80" required placeholder="e.g. Fountain to fishing spot"></label>
          <div class="hdx-fields"><label>Starting point<input id="hdx-route-from" maxlength="80" placeholder="Starting room"></label><label>Destination<input id="hdx-route-to" maxlength="80" placeholder="Destination room"></label></div>
          <label>Directions <span class="hdx-muted">(one per line, or comma separated)</span><textarea id="hdx-route-steps" rows="5" required maxlength="8100" placeholder="east&#10;north&#10;go hunttrail"></textarea></label>
          <label>Route notes<textarea id="hdx-route-notes" rows="2" maxlength="1000" placeholder="Landmarks, doors or warnings"></textarea></label>
          <div class="hdx-actions"><button class="hdx-button hdx-primary" type="submit">Save route</button><button class="hdx-button" type="button" id="hdx-route-copy" disabled>Copy directions</button><button class="hdx-button" type="button" id="hdx-route-reverse" disabled>Create reverse route</button><button class="hdx-button hdx-danger" type="button" id="hdx-route-delete" disabled>Delete</button></div>
        </form>
        <div id="hdx-route-progress-box" class="hdx-progress-box" hidden><div class="hdx-line"><h3>Travel progress</h3><span id="hdx-route-progress"></span></div><div class="hdx-meter"><progress id="hdx-route-meter" value="0" max="1"></progress></div><div id="hdx-route-checks" class="hdx-stack"></div><div class="hdx-actions"><button class="hdx-button" id="hdx-route-next" type="button">Copy next step</button><button class="hdx-button" id="hdx-route-reset" type="button">Reset progress</button></div></div>
      </div>
    </div>
  </section>
  <section class="hdx-panel" id="hdx-maps" data-section="maps" hidden>
    <div class="hdx-section-head"><div><h2>Personal map maker</h2><p>Only your manually recorded rooms and connections are shown. No unrevealed game rooms are exposed.</p></div></div>
    <div class="hdx-card hdx-map-toolbar">
      <form id="hdx-map-new" class="hdx-inline"><label>New map name<input id="hdx-map-title-new" maxlength="80" placeholder="e.g. Oceancrest streets" required></label><button type="submit" class="hdx-button hdx-primary">+ Create map</button></form>
      <label>Saved maps<select id="hdx-map-choose"><option value="">No saved maps</option></select></label>
    </div>
    <div id="hdx-map-empty" class="hdx-card hdx-empty"><h3>Start a blank map</h3><p>Create a named map, then add rooms and connect them with the exact directions you learned.</p></div>
    <div id="hdx-map-workspace" hidden>
      <div class="hdx-card hdx-map-board">
        <form id="hdx-map-rename" class="hdx-inline"><label>Map name<input id="hdx-map-title" maxlength="80" required></label><button class="hdx-button" type="submit">Rename</button><button class="hdx-button hdx-danger" type="button" id="hdx-map-delete">Delete map</button></form>
        <div class="hdx-map-scroll"><canvas id="hdx-canvas" width="1080" height="680" aria-label="Personal room map grid. Use room list or coordinate controls to edit the map."></canvas></div>
        <div class="hdx-map-key" id="hdx-map-key"><span>Click an empty cell to set room coordinates, or a room to edit it.</span><span id="hdx-map-stats"></span></div>
      </div>
      <div class="hdx-map-editors">
        <section class="hdx-card"><div class="hdx-line"><h3 id="hdx-room-heading">Add room</h3><button class="hdx-button" type="button" id="hdx-room-new">+ New</button></div>
          <form id="hdx-room-form">
            <label>Room name<input id="hdx-room-name" maxlength="60" required placeholder="Room or landmark"></label>
            <div class="hdx-fields"><label>Column (1–10)<input id="hdx-room-x" type="number" min="1" max="10" value="5" required></label><label>Row (1–8)<input id="hdx-room-y" type="number" min="1" max="8" value="4" required></label></div>
            <label>Marker<select id="hdx-room-kind"><option value="landmark">Landmark</option><option value="town">Town</option><option value="shop">Shop / smithy</option><option value="healer">Healer</option><option value="danger">Danger</option><option value="treasure">Treasure</option><option value="camp">Camp</option><option value="other">Other</option></select></label>
            <label>Room notes<textarea id="hdx-room-notes" maxlength="650" rows="3" placeholder="Exits, creatures, supplies, observations"></textarea></label>
            <div class="hdx-actions"><button class="hdx-button hdx-primary" type="submit">Save room</button><button class="hdx-button hdx-danger" id="hdx-room-delete" type="button" disabled>Delete room</button></div>
          </form>
          <h3 class="hdx-subhead">Rooms</h3><div class="hdx-stack" id="hdx-room-list"></div>
        </section>
        <section class="hdx-card"><h3>Connect rooms</h3><p class="hdx-muted">Enter the actual command for each exit. Leave the return blank for a one-way connection.</p>
          <form id="hdx-link-form">
            <div class="hdx-fields"><label>From<select id="hdx-link-from" required></select></label><label>To<select id="hdx-link-to" required></select></label></div>
            <label>Forward direction<input id="hdx-link-go" maxlength="100" required placeholder="e.g. east"></label><label>Return direction (optional)<input id="hdx-link-back" maxlength="100" placeholder="e.g. west"></label>
            <button class="hdx-button hdx-primary" id="hdx-link-submit" type="submit">+ Connect</button>
          </form>
          <h3 class="hdx-subhead">Recorded connections</h3><div class="hdx-stack" id="hdx-link-list"></div>
        </section>
        <section class="hdx-card"><h3>Plan a route</h3><p class="hdx-muted">Find a shortest path using only connections you recorded. It does not check live exits, hazards or locks.</p>
          <form id="hdx-path-form"><label>Starting room<select id="hdx-path-from" required></select></label><label>Destination<select id="hdx-path-to" required></select></label><button type="submit" class="hdx-button hdx-primary" id="hdx-path-find">Find path</button></form>
          <div id="hdx-path-output" class="hdx-path" aria-live="polite"></div>
          <div class="hdx-actions"><button type="button" id="hdx-path-save" class="hdx-button" disabled>Save as route</button><button type="button" id="hdx-path-copy" class="hdx-button" disabled>Copy steps</button></div>
        </section>
      </div>
    </div>
  </section>
  <section class="hdx-panel" id="hdx-notes" data-section="notes" hidden>
    <div class="hdx-section-head"><div><h2>Field notes &amp; expedition checklist</h2><p>Keep your own discoveries, hunting plans, recipes and preparation tasks.</p></div></div>
    <div class="hdx-notes-grid">
      <section class="hdx-card"><div class="hdx-line"><h3>Field notes</h3><button type="button" class="hdx-button" id="hdx-note-new">+ New note</button></div>
        <form id="hdx-note-form"><label>Title<input id="hdx-note-title" maxlength="80" required></label><label>Category<select id="hdx-note-kind"><option value="general">General</option><option value="quest">Quest</option><option value="hunting">Hunting</option><option value="crafting">Crafting</option><option value="gear">Gear</option><option value="travel">Travel</option></select></label><label>Note<textarea id="hdx-note-body" required maxlength="1200" rows="4"></textarea></label><div class="hdx-actions"><button type="submit" class="hdx-button hdx-primary">Save note</button><button type="button" id="hdx-note-delete" class="hdx-button hdx-danger" disabled>Delete</button></div></form>
        <label class="hdx-subhead">Search notes<input type="search" id="hdx-note-search" placeholder="Title, category or text"></label><div class="hdx-stack" id="hdx-note-list"></div>
      </section>
      <section class="hdx-card"><div class="hdx-line"><h3>Expedition checklist</h3><span id="hdx-task-count"></span></div>
        <form class="hdx-inline" id="hdx-task-form"><label>New task<input id="hdx-task-text" required maxlength="180" placeholder="Pack rations, fill water, buy rod…"></label><button type="submit" class="hdx-button hdx-primary">Add</button></form><div id="hdx-task-list" class="hdx-stack"></div>
        <div class="hdx-actions"><button type="button" class="hdx-button" id="hdx-task-clear">Clear completed</button></div>
      </section>
    </div>
  </section>
  <section class="hdx-panel" id="hdx-tools" data-section="tools" hidden>
    <div class="hdx-section-head"><div><h2>Quick tools</h2><p>Estimate costs, plan a gold split, and copy useful commands for the MUD.</p></div></div>
    <div class="hdx-notes-grid">
      <section class="hdx-card"><h3>Safe maintenance estimate</h3><p class="hdx-muted">Matches the safe smithy formula for repairable gear. Confirm the actual price using <code>repair quote</code> in game.</p>
        <form id="hdx-repair-form"><label>Item base value (gold)<input id="hdx-repair-value" type="number" min="0" max="2147483647" value="200" required></label><div class="hdx-fields"><label>Current condition<input id="hdx-repair-current" type="number" min="0" max="32767" value="20" required></label><label>Maximum condition<input id="hdx-repair-max" type="number" min="1" max="32767" value="100" required></label></div><button class="hdx-button hdx-primary" type="submit">Calculate</button></form><div class="hdx-result" id="hdx-repair-result" aria-live="polite">80 gold</div>
      </section>
      <section class="hdx-card"><h3>Party gold planner</h3><p class="hdx-muted">Estimate an equal share and leftover gold. No transaction is sent to the game.</p>
        <form id="hdx-split-form"><label>Total gold<input id="hdx-split-gold" type="number" min="0" max="2147483647" value="500" required></label><label>Members<input id="hdx-split-members" type="number" min="1" max="20" value="3" required></label><button class="hdx-button hdx-primary" type="submit">Calculate</button></form><div id="hdx-split-result" class="hdx-result" aria-live="polite">166 gold each · 2 leftover</div>
      </section>
    </div>
    <section class="hdx-card hdx-command-card"><h3>Useful commands</h3><label>Find a command<input id="hdx-cmd-search" type="search" placeholder="Try healer, gear, compass or cooking"></label><div id="hdx-commands" class="hdx-command-grid"></div><p class="hdx-muted">Copy and review commands before typing them in the MUD. Replace any placeholder with your own item or topic.</p></section>
  </section>
  <footer class="hdx-footer"><a href="/browser-play/">Open the MUD terminal →</a><a href="portal.php">Adventurer’s Journal →</a><a href="codex.php">Browse the Codex →</a></footer>
</section>
<?php hd_footer(); ?>

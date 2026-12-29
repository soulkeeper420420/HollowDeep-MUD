<?php
declare(strict_types=1);
require __DIR__.'/common.php';
$catalog=json_decode((string)file_get_contents(__DIR__.'/pack-catalog.json'),true,16,JSON_THROW_ON_ERROR);
function pack_e(string $s): string { return htmlspecialchars($s,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8'); }
hd_header('Expedition Pack Planner','field-guide');
?>
<link rel="stylesheet" href="assets/pack-planner.css">
<section class="hdpack" aria-labelledby="pack-title">
  <header><a href="field-guide.php#topic-survival">Back to the Field Guide</a><h1 id="pack-title">Expedition Pack Planner</h1>
  <p>Plan provisions for your HollowDeep adventure. Use <code>pack supplies</code>, <code>pack load</code>, and <code>provisions</code> to check your character in game. This checklist does not access or change your character.</p></header>
  <noscript><p>JavaScript is needed for calculations and saved checklists.</p></noscript>
  <div class="hdpack-totals" aria-live="polite">
    <div><span>Food reserve</span><strong id="pack-food">0 min 00 sec</strong></div>
    <div><span>Drink reserve</span><strong id="pack-drink">0 min 00 sec</strong></div>
    <div><span>Supply weight</span><strong id="pack-weight">0 lb</strong></div>
    <div><span>Merchant total</span><strong id="pack-gold">0 gold</strong></div>
  </div>
  <p>Raw restoration estimates, not guaranteed travel time. Actual restoration is capped by your in-game hunger and thirst meters. Gathered or crafted items are not counted in merchant cost.</p>
  <div class="hdpack-controls">
    <label>Available carrying capacity (lb)<input type="number" min="0" max="100000" step="1" id="pack-capacity" placeholder="Optional"></label>
    <label>Available gold<input type="number" min="0" max="1000000000" step="1" id="pack-budget" placeholder="Optional"></label>
    <label>Find supplies<input type="search" id="pack-search" maxlength="60" placeholder="Search by name"></label>
  </div>
  <p id="pack-limits" role="status"></p>
  <div class="hdpack-table">
  <table><thead><tr><th scope="col">Supply</th><th scope="col">Reserve</th><th scope="col">Weight</th><th scope="col">Source/cost</th><th scope="col">Quantity</th></tr></thead><tbody>
  <?php foreach ($catalog as $item): ?>
  <tr data-key="<?=pack_e($item['key'])?>" data-kind="<?=pack_e($item['kind'])?>" data-seconds="<?= (int)$item['seconds']?>" data-gold="<?= (int)$item['gold']?>" data-weight="<?= (int)$item['weight']?>">
    <th scope="row"><?=pack_e($item['name'])?><small><?=pack_e($item['kind'])?></small></th>
    <td><?= $item['seconds'] ? intdiv($item['seconds'],60).' min '.sprintf('%02d',$item['seconds']%60).' sec' : '—' ?></td>
    <td><?= (int)$item['weight']?> lb</td>
    <td><?= $item['gold'] ? (int)$item['gold'].' gold' : 'Gather / craft' ?></td>
    <td><input type="number" class="pack-qty" aria-label="<?=pack_e('Quantity of '.$item['name'])?>" min="0" max="99" step="1" value="0"></td>
  </tr>
  <?php endforeach; ?>
  </tbody></table></div>
  <p>Save a checklist to this browser, or clear it. No account or character inventory is connected.</p>
  <div class="hdpack-actions"><button type="button" id="pack-save">Save checklist</button><button type="button" id="pack-load">Load saved checklist</button><button type="button" id="pack-reset">Clear checklist</button></div>
  <p id="pack-status" role="status"></p>
</section>
<script src="assets/pack-planner.js" defer></script>
<?php hd_footer(); ?>

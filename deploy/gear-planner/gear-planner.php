<?php
declare(strict_types=1);
require __DIR__.'/common.php';
hd_header('Equipment Planner','field-guide');
$fields=[
    ['protection','Protection (AC)',-128,127,'number'],
    ['adjustment','Modifier',-128,127,'number'],
    ['weight','Weight (lb)',0,32767,'number'],
    ['value','Base value (gold)',0,2147483647,'number'],
    ['current','Current condition',0,32767,'number'],
    ['maximum','Maximum condition',1,32767,'number'],
    ['dice','Damage dice count',0,32767,'weapon'],
    ['sides','Die sides',0,32767,'weapon'],
    ['bonus','Damage dice bonus',-32768,32767,'weapon']
];
?>
<link rel="stylesheet" href="assets/gear-planner.css">
<section class="hdgear" aria-labelledby="hdgear-title">
  <header class="hdgear-head">
    <a href="field-guide.php#topic-equipment">Back to Equipment Guide</a>
    <h1 id="hdgear-title">Equipment Planner</h1>
    <p>Compare two items using the raw values from <code>id</code> or <code>compare</code> in HollowDeep. Enter values to plan your next loadout. Nothing is sent to the game or stored.</p>
  </header>
  <noscript><p>This planner needs JavaScript for the local calculation. In game, use <code>compare &lt;item&gt; with &lt;reference&gt;</code>.</p></noscript>
  <form id="hdgear-form" action="" method="get">
    <div class="hdgear-toolbar">
      <label for="gear-kind">Compare gear of the same slot
        <select id="gear-kind"><option value="weapon">Weapons</option><option value="armor">Armor</option></select>
      </label>
      <button type="button" id="gear-example">Load example</button>
      <button type="reset">Clear</button>
    </div>
    <div class="hdgear-grid">
    <?php foreach(['reference'=>'Reference item','candidate'=>'Candidate item'] as $key=>$title): ?>
      <fieldset class="hdgear-item" id="gear-<?=$key?>">
        <legend><?=$title?></legend>
        <label for="<?=$key?>-name">Item name (optional)<input type="text" id="<?=$key?>-name" maxlength="60" placeholder="<?=$title?>" autocomplete="off"></label>
        <div class="hdgear-fields">
          <?php foreach($fields as [$id,$label,$min,$max,$type]): ?>
          <label class="<?=$type==='weapon'?'hdgear-weapon':''?>" for="<?=$key?>-<?=$id?>"><?=$label?><input type="number" id="<?=$key?>-<?=$id?>" min="<?=$min?>" max="<?=$max?>" step="1" inputmode="numeric" required autocomplete="off"></label>
          <?php endforeach; ?>
        </div>
      </fieldset>
    <?php endforeach; ?>
    </div>
    <div class="hdgear-actions"><button type="button" id="gear-run">Compare items</button><p id="gear-error" role="status" aria-live="polite"></p></div>
  </form>
  <section id="gear-result" hidden aria-labelledby="gear-result-title">
    <h2 id="gear-result-title">Raw stat comparison</h2>
    <p id="gear-comparison-name"></p>
    <div class="hdgear-table-wrap">
      <table class="hdgear-table"><thead><tr><th scope="col">Stat</th><th scope="col">Reference</th><th scope="col">Candidate</th><th scope="col">Change</th></tr></thead><tbody id="gear-rows"></tbody></table>
    </div>
    <p>Change = candidate minus reference. An increase is not always better. The base damage roll is mathematical only; skill, attack speed, class restrictions, enchantments, set effects and final combat stats are not simulated.</p>
  </section>
  <p class="hdgear-note">Try in game: <code>compare &lt;item&gt;</code> for equipped slots, or <code>compare &lt;item&gt; with &lt;reference&gt;</code> for two owned items. Use <code>id</code> for restrictions.</p>
</section>
<script src="assets/gear-planner.js" defer></script>
<?php hd_footer(); ?>

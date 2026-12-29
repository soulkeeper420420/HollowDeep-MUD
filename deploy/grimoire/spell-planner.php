<?php
declare(strict_types=1);
require __DIR__.'/common.php';
$catalog=json_decode((string)file_get_contents(__DIR__.'/spell-catalog.json'),true,16,JSON_THROW_ON_ERROR);
function hds_e(string $s):string{return htmlspecialchars($s,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
hd_header('Spellcraft Planner','field-guide');
?>
<link rel="stylesheet" href="assets/spell-planner.css">
<section class="hdspell" aria-labelledby="spell-title">
  <header><a href="field-guide.php#topic-progress">Back to the Field Guide</a><h1 id="spell-title">Spellcraft Planner</h1>
  <p>Plan elemental spell combinations using HollowDeep's verified base mana costs. Run <code>grimoire</code> in game to see your known spells and <code>grimoire mana</code> to check known spells with enough current mana.</p></header>
  <noscript><p>JavaScript is required to calculate your proposed spell sequence.</p></noscript>
  <div class="hdspell-stats" aria-live="polite">
    <div><span>Planned casts</span><strong id="spell-casts">0</strong></div>
    <div><span>Base mana required</span><strong id="spell-total">0 MP</strong></div>
    <div><span>Mana after plan</span><strong id="spell-remaining">—</strong></div>
  </div>
  <p>Base mana only: this does not predict damage, refunds, class or level eligibility, target restrictions, effects, or actual casting success. Other spells may have different or conditional costs. Check <code>help magic &lt;spell&gt;</code> in game. The planner does not access or change your character.</p>
  <div class="hdspell-controls">
    <label>Current mana (optional)<input type="number" id="spell-budget" min="0" max="32767" step="1" placeholder="Enter MP from your character"></label>
    <label>Realm<select id="spell-realm"><option value="">All realms</option><?php foreach(['earth','wind','fire','water','void'] as $realm):?><option value="<?=hds_e($realm)?>"><?=hds_e(ucfirst($realm))?></option><?php endforeach;?></select></label>
    <label>Find spell<input type="search" id="spell-search" maxlength="40" placeholder="Search spells"></label>
  </div>
  <p id="spell-status" role="status"></p>
  <div class="hdspell-table"><table><thead><tr><th scope="col">Spell</th><th scope="col">Realm</th><th scope="col">Base MP</th><th scope="col">Planned casts</th></tr></thead><tbody>
  <?php foreach($catalog as $item): ?>
    <tr data-name="<?=hds_e($item['name'])?>" data-realm="<?=hds_e($item['realm'])?>" data-mana="<?=(int)$item['mana']?>">
      <th scope="row"><?=hds_e($item['name'])?></th><td><span class="spell-realm spell-<?=hds_e($item['realm'])?>"><?=hds_e(ucfirst($item['realm']))?></span></td><td><?=(int)$item['mana']?> MP</td><td><input type="number" class="spell-count" aria-label="<?=hds_e('Planned casts of '.$item['name'])?>" value="0" min="0" max="99" step="1"></td>
    </tr>
  <?php endforeach;?>
  </tbody></table></div>
  <div class="hdspell-actions"><button type="button" id="spell-save">Save plan on this browser</button><button type="button" id="spell-load">Load saved plan</button><button type="button" id="spell-clear">Clear plan</button></div>
  <p id="spell-message" role="status"></p>
</section>
<script src="assets/spell-planner.js" defer></script>
<?php hd_footer();?>

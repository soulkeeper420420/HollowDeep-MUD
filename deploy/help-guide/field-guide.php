<?php
declare(strict_types=1);
// The only data source is this checked-in, public, original HollowDeep topic set.
require __DIR__ . '/common.php';
require __DIR__ . '/field-guide-search.php';
$topics = hd_field_topics(__DIR__ . '/field-guide-topics.json');
$q = hd_field_query($_GET['q'] ?? '');
$group = $_GET['category'] ?? '';
$categories = array_values(array_unique(array_column($topics, 'category')));
sort($categories, SORT_STRING);
if (!is_string($group) || !in_array($group, $categories, true)) $group = '';
$matches = $q === null ? [] : hd_field_find($topics, $q, $group);
function hd_field_e(string $s): string { return htmlspecialchars($s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8'); }
hd_header('Adventurer’s Field Guide','field-guide');
?>
<link rel="stylesheet" href="assets/field-guide.css">
<section class="hdf-guide" aria-labelledby="hdf-title">
  <header class="hdf-head">
    <h1 id="hdf-title">Adventurer’s Field Guide</h1>
    <p>Find HollowDeep commands and practical guidance for your next adventure. In game, use <code>help guide</code> or <code>help suggest &lt;word&gt;</code>.</p>
    <form class="hdf-filters" action="field-guide.php" method="get" role="search">
      <label for="hdf-q">Find a topic<input id="hdf-q" name="q" type="search" maxlength="64" value="<?=hd_field_e($q ?? '')?>" placeholder="e.g. fishing, compass, gear"></label>
      <label for="hdf-category">Category<select id="hdf-category" name="category"><option value="">All topics</option><?php foreach($categories as $category): ?><option value="<?=hd_field_e($category)?>"<?=$group===$category?' selected':''?>><?=hd_field_e($category)?></option><?php endforeach; ?></select></label>
      <button type="submit">Search</button>
      <a href="field-guide.php">Clear</a>
    </form>
  </header>
  <nav class="hdf-quick" aria-label="Related player tools">
    <a href="/website-account/profile">Character dashboard</a>
    <a href="/website-account/map">Character atlas</a>
    <a href="explorer.php">Explorer’s Workbench</a>
    <a href="gear-planner.php">Equipment Planner</a>
    <a href="pack-planner.php">Expedition Pack Planner</a>
    <a href="spell-planner.php">Spellcraft Planner</a>
  </nav>
  <p class="hdf-count" role="status"><?php if($q===null): ?>Enter up to 64 letters, numbers or spaces to search.<?php elseif(count($matches)===0): ?>No close topics found. Try a different term or clear filters.<?php else: ?><?=count($matches)?> <?=count($matches)===1?'topic':'topics'?><?=($q!=='')?' matching “'.hd_field_e($q).'”':''?><?php endif; ?></p>
  <div class="hdf-grid">
    <?php foreach($matches as $r): ?>
    <article class="hdf-card" id="topic-<?=hd_field_e($r['id'])?>">
      <span class="hdf-category"><?=hd_field_e($r['category'])?></span>
      <h2><?=hd_field_e($r['title'])?></h2>
      <p><?=hd_field_e($r['summary'])?></p>
      <dl><?php foreach($r['steps'] as $pair): ?><div><dt><code><?=hd_field_e($pair[0])?></code></dt><dd><?=hd_field_e($pair[1])?></dd></div><?php endforeach;?></dl>
      <p class="hdf-in-game">In game: <code>help guide <?=hd_field_e($r['id'])?></code></p>
    </article>
    <?php endforeach;?>
  </div>
</section>
<?php hd_footer(); ?>

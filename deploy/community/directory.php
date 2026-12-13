<section class="content-section" id="guilds">
<div class="section-heading">
<div class="eyebrow">GUILD DIRECTORY</div>
<h2>Guilds and members</h2>
<p>Membership comes from the MUD and refreshes about once a minute. Names include offline characters.</p>
</div>
<?php
$guildFile = '/run/hollowdeep-directory/guilds.json';
$guildTime = @filemtime($guildFile);
$guilds = $guildTime && $guildTime >= time()-180 ? json_decode((string)@file_get_contents($guildFile, false, null, 0, 32768), true) : null;
$guildEscape = static fn(string $value): string => htmlspecialchars($value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
if (!is_array($guilds)): ?>
<p>The guild directory is temporarily offline. Try <code>hclan rankings</code> in the game.</p>
<?php elseif (!$guilds): ?>
<p>No guilds have been founded yet. Type <code>help hclan</code> in the game to learn how to start one.</p>
<?php else: ?>
<div class="v5-choice-grid">
<?php foreach ($guilds as $guild): ?>
<article class="v5-choice">
<h3><?= $guildEscape($guild['tag']) ?></h3>
<p>Leader · <?= $guildEscape($guild['leader']) ?></p>
<details open><summary>Members (<?= count($guild['members']) ?>)</summary>
<ul><?php foreach ($guild['members'] as $member): ?><li><?= $guildEscape($member) ?></li><?php endforeach; ?></ul>
</details></article>
<?php endforeach; ?>
</div>
<?php endif; ?>
<div class="actions"><a class="btn primary" href="account.php">Log in or register</a></div>
</section>

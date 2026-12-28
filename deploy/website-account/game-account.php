<?php
declare(strict_types=1);
require __DIR__.'/common.php';
hd_header('Browser game accounts','game-account');
?>
<section class="page-head"><div class="eyebrow">HOLLOWDEEP MUD · BROWSER GAME</div>
<h1>Enter the realm</h1><p>Use the same character name and password as your native MUD client. You do not need a website account to play.</p></section>
<section class="content-section"><div class="v5-choice-grid" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr))">
<article class="v5-choice"><div class="eyebrow">RETURNING ADVENTURERS</div><h2>Character login</h2><p>Continue with your character, equipment and discoveries.</p><a class="btn primary" href="/browser-play/?account=login">Log in and play</a></article>
<article class="v5-choice"><div class="eyebrow">NEW ADVENTURERS</div><h2>Character signup</h2><p>Choose a new name at the native game prompt and follow the character creation questions.</p><a class="btn secondary" href="/browser-play/?account=register">Create a character</a></article>
</div><p>Looking for your website account? <a href="account.php">Website sign in and signup</a>.</p></section>
<?php hd_footer(); ?>

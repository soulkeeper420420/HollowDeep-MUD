<?php
declare(strict_types=1);
require __DIR__.'/common.php';
hd_header('Login and registration','account');
?>
<section class="page-head">
<div class="eyebrow">HOLLOWDEEP MUD</div>
<h1>Enter the realm</h1>
<p>Your character is your account. Use the same name and password in the browser and your MUD client.</p>
</section>
<section class="content-section">
<div class="v5-choice-grid" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr))">
<article class="v5-choice">
<div class="eyebrow">RETURNING PLAYERS</div>
<h2>Log in</h2>
<p>Continue with your existing character, equipment and clan membership.</p>
<a class="btn primary" href="/browser-play/?account=login">Log in and play</a>
</article>
<article class="v5-choice">
<div class="eyebrow">NEW PLAYERS</div>
<h2>Register</h2>
<p>Choose a new name at the game prompt and follow the character creation steps. Use a unique password.</p>
<a class="btn secondary" href="/browser-play/?account=register">Register a character</a>
</article>
</div>
<p>Completing sign-in connects you to the live game. Website stamps and journal notes stay in this browser.</p>
<a href="community.php#guilds">Browse guilds and members →</a>
</section>
<?php hd_footer(); ?>

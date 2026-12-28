<?php
declare(strict_types=1);
require __DIR__.'/common.php';
hd_header('Website account','account');
?>
<section class="page-head"><div class="eyebrow">HOLLOWDEEP MUD · WEBSITE</div>
<h1>Website account</h1><p>Sign in to the website without entering the game. Create a separate website account and securely link your own MUD character later.</p></section>
<section class="content-section"><div class="v5-choice-grid" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr))">
<article class="v5-choice"><h2>Website sign in</h2><p>Sign in to your website account and manage your linked character.</p><a class="btn primary" href="/website-account/login">Website sign in</a></article>
<article class="v5-choice"><h2>Website signup</h2><p>Create a website account with a different password from your MUD character.</p><a class="btn secondary" href="/website-account/register">Create website account</a></article>
</div><p>Want to play instead? <a href="game-account.php">Browser game login and character signup</a>.</p></section>
<?php hd_footer(); ?>

"""Stage in a private working directory containing the release files."""
from pathlib import Path
import shutil
import subprocess
site = Path('/var/www/hollowdeep/public/hollowdeep-site')
assert not (site/'account.php').exists()
backup = Path('original')
backup.mkdir()
stage = Path('pages')
stage.mkdir()
shutil.copy('account.php', stage/'account.php')
for file in ['common.php','community.php','portal.php','play.php']:
    shutil.copy2(site/file, backup/file)
    text = (backup/file).read_text()
    if file == 'common.php':
        pos = text.index('\n', text.index('<a href="portal.php"'))
        add = """
<a href="account.php" <?= $active==='account'?'aria-current="page"':'' ?>>Login / Register</a>"""
    else:
        pos = text.index('</section>',text.index('<section class="page-head">')) + len('</section>')
        add = Path('directory.php').read_text() if file == 'community.php' else """
<section class="v6-beginner-link"><span>Use your MUD character or create one in the game.</span>
<a href="account.php">Log in or register →</a></section>"""
    (stage/file).write_text(text[:pos]+add+text[pos:])
for page in stage.glob('*.php'):
    subprocess.run(['php','-l',page],check=True)

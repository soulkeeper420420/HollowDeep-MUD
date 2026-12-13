"""Stage with python3 refresh-community.py SITE BACKUP, add --publish to install."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

site, backup = map(Path, sys.argv[1:3])
backup.mkdir(mode=0o700)
cards = """<section class="page-head">
<div class="eyebrow">THE HOLLOWDEEP COMMUNITY</div>
<h1>Find your party</h1>
<p>Meet at the Brownhaven board for a hunt, join a clan by invitation or give your members a home in Oceancrest.</p>
<div class="actions"><a class="btn primary" href="play.php">Play HollowDeep</a>
<a class="btn secondary" href="#boards">Find a bounty board</a></div>
</section>
<section class="content-section">
<div class="v5-choice-grid">
<article class="v5-choice"><span class="v5-choice-icon" aria-hidden="true">⚔</span>
<h2>Join a clan</h2><p>Joining by invitation is free. To found a clan, reach saved level 5 and leave any current clan. A Clan Deed costs 100,000 gold. Read <code>help hclan</code> before buying.</p>
<p>Hunt with a clanmate in your party and check monthly standings with <code>hclan rankings</code>.</p></article>
<article class="v5-choice"><span class="v5-choice-icon" aria-hidden="true">✧</span>
<h2>Oceancrest halls</h2><p>At the north rim of Oceancrest Circle, use <code>go guildhall</code>. Leaders can claim an available hall for free with <code>hclan hall claim</code>. Members use <code>hclan hall enter</code>.</p>
<a href="news.php#oceancrest-guild-halls">Visit the registry →</a></article>
<article class="v5-choice"><span class="v5-choice-icon" aria-hidden="true">⚒</span>
<h2>Improve your hall</h2><p>Check <code>hclan hall upgrades</code> in the commons. A Workshop cuts repair prices by 15%. A Sanctuary restores HP, MP and Breath in the meeting room once per hour outside combat.</p>
<a href="news.php#guild-hall-amenities">Review costs and renown →</a></article>
</div></section>
<section class="content-section" id="boards">
<div class="section-heading"><div class="eyebrow">REGIONAL BOUNTIES</div><h2>Pick a meeting place</h2>
<p>Each hunter accepts a contract at the board. Deal damage and earn kill XP together in the target’s room. Check <code>bounty active</code> and return to claim. Daily claims earn local standing. Weekly hunts earn global reputation only.</p></div>
<div class="v5-choice-grid">
"""
for town, place, armor, ring in [
    ('Brownhaven', 'Town Square', 'Lantern Cloak', 'Watch Ring'),
    ('Oceancrest', 'Memorial Fountain', 'Saltwatch Mantle', 'Tide Ring'),
    ('Kista', 'Stables and Exercise Yard', 'Trailguard Cloak', 'Ridge Ring'),
]:
    cards += f'<article class="v5-choice"><h2>{town}</h2><p>{place}</p><p>10 standing · {armor}<br>20 standing · {ring}</p></article>\n'
cards += """</div><p>Check <code>bounty rank</code> and <code>bounty merchant</code>. At the issuing board, use <code>bounty redeem &lt;key&gt;</code> once per reward. You keep your standing.</p>
<a href="news.php#regional-reputation">Read the reward rules →</a></section>
"""
notes = {
    'portal': ('Check your character’s regional standing in the MUD with <code>bounty rank</code>.', 'View rewards'),
    'hub': ('Choose a meeting place for your next party hunt.', 'Find a board'),
    'play': ('Once connected, type <code>bounty</code> for contracts or <code>help hclan</code> for clans.', 'Meet the community'),
    'codex': ('Use <code>bounty merchant</code> to see redemption keys for all six regional rewards.', 'Compare rewards'),
    'start': ('Meet other hunters at Town Square in Brownhaven. Type <code>bounty</code> to read the board.', 'Plan a first hunt'),
    'tavern': ('For a group challenge in the MUD, meet your party at a bounty board.', 'Explore party hunts'),
    'daily': ('The Daily Chronicle is a website activity. Earn regional standing separately by claiming daily bounties in the MUD.', 'See in-game bounties'),
}
original = {}
for name in ['community', 'index', *notes]:
    path = site / (name + '.php')
    if path.is_symlink():
        raise ValueError(path)
    original[path] = path.read_bytes()
    shutil.copy2(path, backup / path.name)
    page = original[path].decode()
    if name == 'community':
        a = page.index('<section class="page-head">')
        b = page.index('</section>', page.index('Clans and Guilds Are Coming')) + len('</section>')
        page = page[:a] + cards + page[b:]
        a = page.index('<p class="v3-disclaimer">')
        b = page.index('</p>', a)
        if 'Guild creation' not in page[a:b]:
            raise ValueError(name)
        page = page[:a] + page[b+4:]
    elif name == 'index':
        a = page.index('<span>Remort and Bard training')
        b = page.index('</section>', page.index('news.php#character-save-reliability', a))
        page = page[:a] + '<span>Earn regional standing and collect rewards in three towns.</span> <a href="community.php#boards">Find a board →</a> <a href="news.php">Latest updates →</a>\n' + page[b:]
    else:
        message, label = notes[name]
        target = 'community.php' if name == 'play' else 'community.php#boards'
        a = page.index('</section>', page.index('<section class="page-head">')) + len('</section>')
        page = page[:a] + f'\n<section class="v6-beginner-link"><span>{message}</span><a href="{target}">{label} →</a></section>' + page[a:]
    staged = backup / (path.name + '.new')
    staged.write_text(page)
    subprocess.run(['php', '-l', staged], check=True, stdout=subprocess.PIPE)

def replace(path, data):
    info = path.stat()
    with tempfile.NamedTemporaryFile(dir=site, delete=False) as f:
        f.write(data)
        os.fchown(f.fileno(), info.st_uid, info.st_gid)
        os.fchmod(f.fileno(), info.st_mode & 0o777)
    os.replace(f.name, path)

installed = []
if sys.argv[3:] == ['--publish']:
    try:
        for path, before in original.items():
            if path.read_bytes() != before:
                raise RuntimeError(path)
            replace(path, (backup / (path.name + '.new')).read_bytes())
            installed.append(path)
    except BaseException:
        for path in reversed(installed):
            replace(path, original[path])
        raise
print('Validated', len(original), 'installed', len(installed))

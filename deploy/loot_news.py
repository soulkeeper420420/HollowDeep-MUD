"""Publish Oceancrest equipment news after the native build is installed."""
import argparse
from pathlib import Path

from starter_news import publish

NOTICE = '''<article class="timeline-item" id="oceancrest-loot"><span class="timeline-tag">LIVE &middot; 14 DECEMBER 2026</span>
<h2>Oceancrest hunting loot</h2>
<p>Explore the level 1&ndash;10 trail for 20 pieces of gear. Eligible wandering kills have a 20% chance to drop regular gear and a 5% chance to drop a rare piece. Each permanent monster has a signature reward.</p>
<p>Use <code>look</code>, then <code>loot corpse &lt;number&gt;</code>. Pick up your finds with <code>get</code>. Each kill rolls once for the whole group. Existing XP, gold and respawn timers are unchanged.</p>
<p><a href="https://github.com/soulkeeper420420/HollowDeep-MUD/blob/main/docs/PLAYER_GUIDE.md#oceancrest-hunting-loot">How to collect and equip your finds</a></p></article>
'''
START = '''<section class="v6-beginner-link"><span>At the Memorial Fountain, try <code>go hunttrail</code>. After a kill, use <code>look</code> to find the corpse number.</span> <a href="news.php#oceancrest-loot">Oceancrest hunting loot</a></section>
'''
EDITS = {
    "news.php": ("a65fc75e43a24b1b2628db4d6dfcdce15e4d050509a334f5e94d3ac129188de1",
                 '<article class="timeline-item" id="starter-kits">', NOTICE),
    "start.php": ("7c38e7386e232f663db9206bf016215ffdba5f50d27e42e682e88698a7bb049a",
                  '<section class="v6-welcome">', START),
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--apply", metavar="BINARY_SHA256")
    args = parser.parse_args()
    publish(args.backup.resolve(), args.apply, EDITS)

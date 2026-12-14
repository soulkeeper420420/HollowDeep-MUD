"""Publish the Oceancrest sets notice on the verified official build."""
import argparse
from pathlib import Path

from starter_news import publish

NOTICE = '''<article class="timeline-item" id="oceancrest-sets"><span class="timeline-tag">LIVE &middot; 14 DECEMBER 2026</span>
<h2>Four armor sets to collect on the Oceancrest trail</h2>
<p>Wear a sailcloth cap and sand crab mitts for +1 AC. Add Rustclaw's shellguard to complete Wharfguard for +2 AC total. Look for Reefwalker, Stormwatch and Tidewarden farther along the trail.</p>
<p>Try <code>id shellguard</code> to see matching pieces, your progress and your strongest set bonus. Existing drops count. Duplicate pieces and multiple set bonuses do not stack.</p>
<p><a href="https://github.com/soulkeeper420420/HollowDeep-MUD/blob/main/docs/PLAYER_GUIDE.md#oceancrest-equipment-sets">Find all twelve pieces</a></p></article>
'''
START = '''<section class="v6-beginner-link"><span>Use <code>go hunttrail</code> at the Memorial Fountain and collect matching armor for extra defense.</span> <a href="news.php#oceancrest-sets">Oceancrest armor sets</a></section>
'''
EDITS = {
    "news.php": ("c6bf12d003dbf1b369816fd7889c3ee4efd9ab15a9aef877ac42e123fff2c5a3",
                 '<article class="timeline-item" id="oceancrest-rarity">', NOTICE),
    "start.php": ("818935eb2e7dab5ec33aeac02860e66974c46c0249d4e3c0f8696334f8ac86c6",
                  '<section class="v6-welcome">', START),
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--apply", metavar="BINARY_SHA256")
    args = parser.parse_args()
    publish(args.backup.resolve(), args.apply, EDITS)

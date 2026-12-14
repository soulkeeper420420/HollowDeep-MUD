"""Publish the Oceancrest rarity notice on the verified official build."""
import argparse
from pathlib import Path

from starter_news import publish

NOTICE = '''<article class="timeline-item" id="oceancrest-rarity"><span class="timeline-tag">LIVE &middot; 14 DECEMBER 2026</span>
<h2>Oceancrest gear gets magical bonuses</h2>
<p>New Rare and Signature drops always have a bonus. One in four new Trail pieces also gains one. Look for extra damage, armor or durability. The roll stays with the item.</p>
<p>Use <code>id shellguard</code> or <code>identify</code> with the item's keyword to read its rarity, bonus and totals, even with color off. Existing gear keeps its original stats.</p>
<p><a href="https://github.com/soulkeeper420420/HollowDeep-MUD/blob/main/docs/PLAYER_GUIDE.md#equipment-rarity">Read the equipment guide</a></p></article>
'''
START = '''<section class="v6-beginner-link"><span>Found Oceancrest gear? Type <code>identify</code> followed by its keyword to see its rarity and bonuses.</span> <a href="news.php#oceancrest-rarity">Equipment rarity</a></section>
'''
EDITS = {
    "news.php": ("b8d926c024eb06c8f1642111f76d73f6789ab4db9f885db8cd4f1babef7b054e",
                 '<article class="timeline-item" id="oceancrest-loot">', NOTICE),
    "start.php": ("6dc9542d2a6281140b50966a794ed7410c5d234cc7eceaadfd6025b5918bf711",
                  '<section class="v6-welcome">', START),
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--apply", metavar="BINARY_SHA256")
    args = parser.parse_args()
    publish(args.backup.resolve(), args.apply, EDITS)

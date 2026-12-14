"""Publish the Oceancrest Bestiary notice on the verified official build."""
import argparse
from pathlib import Path

from starter_news import publish

NOTICE = '''<article class="timeline-item" id="oceancrest-bestiary"><span class="timeline-tag">LIVE &middot; 14 DECEMBER 2026</span>
<h2>Open your Oceancrest Bestiary</h2>
<p>Type <code>bestiary</code> to start tracking 18 monsters. Defeat a Wharf rat and try <code>bestiary rat</code> to see its entry. Your book records eligible kills from launch onward.</p>
<p>Use <code>bestiary drops</code> for gear you have seen and <code>bestiary rare</code> for rare wanderers. Discover 5, 10, 15 and 18 monsters to unlock titles and scouting notes.</p>
<p><a href="https://github.com/soulkeeper420420/HollowDeep-MUD/blob/main/docs/PLAYER_GUIDE.md#oceancrest-bestiary">Read the Bestiary guide</a></p></article>
'''
START = '''<section class="v6-beginner-link"><span>Defeat a Wharf rat and type <code>bestiary rat</code> to see your first field notes.</span> <a href="news.php#oceancrest-bestiary">Bestiary commands</a></section>
'''
EDITS = {
    "news.php": ("13188b6bfff9decd296b2123574137463d9f334cafd7ac758a44a3db77cf38b0",
                 '<article class="timeline-item" id="oceancrest-rare-hunts">', NOTICE),
    "start.php": ("c9aa8d9007cd9b16ead212b36103c60eb366c9c39cc3b6e7aca5a80662d0b1b4",
                  '<section class="v6-welcome">', START),
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--apply", metavar="BINARY_SHA256")
    args = parser.parse_args()
    publish(args.backup.resolve(), args.apply, EDITS)

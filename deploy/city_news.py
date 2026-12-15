"""Publish the Oceancrest hunting notice on the verified official build."""
import argparse
from pathlib import Path

from starter_news import publish

NOTICE = '''<article class="timeline-item" id="oceancrest-city-hunts"><span class="timeline-tag">LIVE &middot; OCEANCREST</span>
<h2>Hunt across Oceancrest from levels 1 to 15</h2>
<p>Start four steps north of the Memorial Fountain. Look for grain sparrows on Main Street. Fifteen streets now have wildlife, and four districts add 21 hunting rooms. Some creatures arrive in groups of two or three.</p>
<p>From the Fountain, go north six times for <code>go dunes</code>, north then northeast twice for <code>go piers</code>, south seven times for <code>go marsh</code> or west three times for <code>go ruins</code>.</p>
<p>Use <code>bestiary outskirts</code> for the 29 district monsters. District guardians have a 2% signature drop chance. <a href="https://github.com/soulkeeper420420/HollowDeep-MUD/blob/main/docs/PLAYER_GUIDE.md#hunting-around-oceancrest">See all street locations and level ranges</a></p></article>
'''
START = '''<section class="v6-beginner-link"><span>Walk north four times from the Memorial Fountain and try <code>kill sparrow</code> on Main Street.</span> <a href="news.php#oceancrest-city-hunts">Level 1–15 hunting routes</a></section>
'''
EDITS = {
    "news.php": ("021348850409de3be825fc51c64c79b1662cbac68f5b479b09c0c6b3988e9db5",
                 '<article class="timeline-item" id="oceancrest-bestiary">', NOTICE),
    "start.php": ("24f9956f9d5b2b34ef3045ba3e81e34fb400997cc96bab6ebda6ce600d8a1e99",
                  '<section class="v6-welcome">', START),
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--apply", metavar="BINARY_SHA256")
    args = parser.parse_args()
    publish(args.backup.resolve(), args.apply, EDITS)

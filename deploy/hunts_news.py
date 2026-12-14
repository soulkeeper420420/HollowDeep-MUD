"""Publish the Oceancrest rare hunt notice on the verified official build."""
import argparse
from pathlib import Path

from starter_news import publish

NOTICE = '''<article class="timeline-item" id="oceancrest-rare-hunts"><span class="timeline-tag">LIVE &middot; 14 DECEMBER 2026</span>
<h2>Three rare wanderers on the Oceancrest trail</h2>
<p>Watch for Shalehide among the crawlers, Foamcoil among the reef serpents and Galehowl among the wolves. Each has a move it can use once at half health or below.</p>
<p>Look for enchanted greaves, a loop or a cloak on an eligible kill. The usual equipment roll still applies.</p>
<p><a href="https://github.com/soulkeeper420420/HollowDeep-MUD/blob/main/docs/PLAYER_GUIDE.md#rare-oceancrest-wanderers">Find the rare encounters</a></p></article>
'''
START = '''<section class="v6-beginner-link"><span>Watch for Shalehide, Foamcoil and Galehowl on the hunting trail.</span> <a href="news.php#oceancrest-rare-hunts">Rare wanderers</a></section>
'''
EDITS = {
    "news.php": ("8d80fdf28391d91ba45b6c22067e2ba2fe821924c519081750da19f9232965c3",
                 '<article class="timeline-item" id="oceancrest-sets">', NOTICE),
    "start.php": ("021e89f3b52cdf35d7326af7538dd4f2ddec5e536f8075c0e4e2f324ab13d264",
                  '<section class="v6-welcome">', START),
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--apply", metavar="BINARY_SHA256")
    args = parser.parse_args()
    publish(args.backup.resolve(), args.apply, EDITS)

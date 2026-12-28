#!/usr/bin/env python3
"""Pure website scope transform; run on staged copies, never directly on live."""
import argparse
from pathlib import Path
import re

LINK=b'<a href="explorer.php" <?= $active===\'explorer\'?\'aria-current="page"\':\'\' ?>>Explorer Tools</a>'
NAV=b'<a href="portal.php" <?= $active===\'portal\'?\'aria-current="page"\':\'\' ?>>Player Portal</a>'
PROMO=b'''<section class="v6-beginner-link">
<span>Save directions, draw personal maps, and prepare for expeditions.</span>
<a href="explorer.php">Open Explorer&rsquo;s Workbench &rarr;</a>
</section>
'''
ARTICLE=b'''<article class="timeline-item" id="explorer-workbench-live"><span class="timeline-tag">WEBSITE UPDATE &middot; 28 DECEMBER 2026</span>
<h2>Explorer&rsquo;s Workbench: saved routes and personal maps</h2>
<p>Open Explorer Tools to save directions, check off your travel steps, draw personal room maps, connect exits and find routes through your own recorded discoveries. Field notes, an expedition checklist, repair and gold split calculators, and searchable command shortcuts are included.</p>
<p>Your notebook is stored in your browser. Export a JSON backup before clearing browser data or moving devices. The workbench does not reveal unexplored rooms, move your character, or change the live game.</p>
<p><a href="explorer.php">Open Explorer&rsquo;s Workbench</a></p></article>
'''
TARGETS=('common.php','portal.php','hub.php','news.php')
def transform(filename, old):
    if b'explorer.php' in old or b'explorer-workbench-live' in old:
        raise ValueError(filename+': existing Explorer integration; hand review required')
    if filename=='common.php':
        if old.count(NAV)!=1: raise ValueError('Unexpected Player Portal navigation anchor')
        return old.replace(NAV,NAV+b'\n'+LINK,1)
    if filename in ('portal.php','hub.php'):
        anchor=b'<section class="page-head">'
        if old.count(anchor)!=1: raise ValueError(filename+': unexpected page header')
        pos=old.find(b'</section>',old.index(anchor))+len(b'</section>')
        if pos<len(b'</section>'): raise ValueError(filename+': header has no ending')
        return old[:pos]+b'\n'+PROMO+old[pos:]
    if filename=='news.php':
        matches=list(re.finditer(rb'<article class="timeline-item" id="[A-Za-z0-9_-]+">',old))
        if not matches: raise ValueError('News timeline not found')
        pos=matches[0].start()
        return old[:pos]+ARTICLE+old[pos:]
    raise ValueError('Unexpected target')
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('staged_site',type=Path)
    args=parser.parse_args()
    changed={name:transform(name,(args.staged_site/name).read_bytes()) for name in TARGETS}
    for name,content in changed.items(): (args.staged_site/name).write_bytes(content)
if __name__=='__main__':main()

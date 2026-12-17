#!/usr/bin/env python3
"""Prepare a minimal native login-screen patch; never edit an input source file."""
import argparse
import hashlib
import os
from pathlib import Path
import re

# Exact final line of the existing custom greeting in engine/manage.py.
ANCHOR = b'\t    "  Contributions by Steve Smith & Charles Marchant\\n");'
MARKER = b'/* HollowDeep authenticated login count */'
COUNT = b'''
\t/* HollowDeep authenticated login count */
\t{
\t\tint hd_slot, hd_online = 0;
\t\tfor (hd_slot = 0; hd_slot < Tablesize && hd_slot < PMAX; hd_slot++) {
\t\t\tif (hd_slot != fd && Ply[hd_slot].io && Ply[hd_slot].ply &&
\t\t\t    Ply[hd_slot].ply->fd == hd_slot)
\t\t\t\thd_online++;
\t\t}
\t\tprint(fd, "\\n  Players online: %d\\n", hd_online);
\t}'''

def digest(data):
    return hashlib.sha256(data).hexdigest()

def transform(data):
    if not isinstance(data, bytes) or len(data) > 4*1024*1024:
        raise ValueError('Expected bounded native io.c bytes')
    if data.count(ANCHOR) != 1 or MARKER in data or b'Players online:' in data:
        raise ValueError('Expected one original custom greeting; inspect unfamiliar or already patched source')
    return data.replace(ANCHOR, ANCHOR + COUNT, 1)

def stage(source, output, expected):
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('Expected reviewed SHA-256 of native io.c')
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 4*1024*1024:
        raise ValueError('Regular native source file required')
    raw = source.read_bytes()
    if digest(raw) != expected:
        raise ValueError('Native source checksum differs')
    if output.exists() or output.is_symlink():
        raise ValueError('Use a new isolated output file')
    # Never create or overwrite files in production locations.
    out = output.resolve()
    if any(root == out or root in out.parents for root in (Path('/srv/hollowdeep'),Path('/var/www'),Path('/etc'),Path('/var/lib/hollowdeep'))):
        raise ValueError('Staging must be outside production directories')
    updated = transform(raw)
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd,'wb') as f:
        f.write(updated);f.flush();os.fsync(f.fileno())
    if source.read_bytes() != raw or output.read_bytes() != updated:
        raise RuntimeError('Source or output changed while staging; discard candidate')
    return digest(updated)

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',required=True,type=Path)
    parser.add_argument('--expected-sha256',required=True)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    print('PRIVATE LOGIN COUNT SOURCE CANDIDATE',stage(args.source,args.output,args.expected_sha256))

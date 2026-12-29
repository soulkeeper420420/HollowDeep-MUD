"""Add the public field guide link to an exact independently pinned shared header."""
import argparse,hashlib
from pathlib import Path
def sha(b): return hashlib.sha256(b).hexdigest()
ANCHOR=b'''<a href="explorer.php" <?= $active==='explorer'?'aria-current="page"':'' ?>>Explorer Tools</a>'''
LINK=b'''<a href="field-guide.php" <?= $active==='field-guide'?'aria-current="page"':'' ?>>Field Guide</a>'''
def stage(b):
    if b.count(ANCHOR)!=1 or LINK in b or b'field-guide.php' in b:raise ValueError("Shared website navigation drift")
    return b.replace(ANCHOR,ANCHOR+b"\n"+LINK,1)
def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--sha',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.source.is_symlink() or not a.source.is_file() or a.out.exists() or a.out.is_symlink():raise ValueError("Unsafe staging path")
    b=a.source.read_bytes()
    if sha(b)!=a.sha:raise ValueError("Shared header pin drift")
    new=stage(b)
    with a.out.open('xb') as f:f.write(new)
    print("FIELD_GUIDE_WEBSITE_HEADER_STAGE_OK",sha(new))
if __name__=='__main__':main()

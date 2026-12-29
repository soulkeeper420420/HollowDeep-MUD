"""Stage original branding and draft terms; no live writes.

Owner approval of the precise terms wording is required before activation.
"""
import argparse,hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
COMMON='906ffd38bbf7f93c5afd0feb2b6f9a9a1a7b284d80e03ea7357cad2c8cf71b25'
BROWSER='c1076b27d8df17be4b7146bd00e2f63776ea8771923c8cfbfc9d48f184eeb074'
IMAGES=('hollowdeep-banner.webp','hollowdeep-emblem.webp','hollowdeep-backdrop.webp')
def sha(b):return hashlib.sha256(b).hexdigest()
def checked(p,d):
    if p.is_symlink() or not p.is_file():raise ValueError('Unsafe template: '+p.name)
    b=p.read_bytes()
    if sha(b)!=d:raise ValueError('Template changed: '+p.name)
    return b.decode()
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('Branding anchor mismatch: '+a)
    return s.replace(a,b,1)
def site_patch(s):
    s=once(s,'<link rel="stylesheet" href="site-theme.php">','<link rel="stylesheet" href="site-theme.php">\n<link rel="stylesheet" href="assets/hollowdeep-branding.css">\n<link rel="icon" href="assets/hollowdeep-emblem.webp" type="image/webp">')
    s=once(s,'<span class="brand-symbol">H</span>','<span class="brand-symbol"><img class="hd-brand-emblem" src="assets/hollowdeep-emblem.webp" alt="" width="40" height="40"></span>')
    s=once(s,'<main id="main" class="container">','<div class="hd-brand-banner" aria-hidden="true"></div>\n<main id="main" class="container">')
    return once(s,'<span>Explore deeper. Write your legend.</span>','<span>Explore deeper. Write your legend.</span>\n    <a class="hd-terms-link" href="terms.php">Terms of Service</a>')
def browser_patch(s):
    s=once(s,'href="/browser-play/hollowdeep-crest.webp"','href="/browser-play/assets/hollowdeep-emblem.webp"')
    return once(s,'</head>','<link rel="stylesheet" href="/browser-play/assets/hollowdeep-branding.css">\n</head>')
def absent(p):
    if p.exists() or p.is_symlink():raise ValueError('Unexpected existing target: '+p.name)
def image(n):
    p=HERE/n
    b=p.read_bytes()
    if len(b)>350000 or b[:4]!=b'RIFF' or b[8:12]!=b'WEBP':raise ValueError('Invalid or oversized image: '+n)
    if int.from_bytes(b[4:8],'little')+8!=len(b):raise ValueError('Invalid RIFF length: '+n)
    return b
def stage(site,browser,out):
    absent(out)
    files={'site/common.php':site_patch(checked(site/'common.php',COMMON)).encode(),
        'browser/index.html':browser_patch(checked(browser/'index.html',BROWSER)).encode()}
    new={'site/terms.php':(HERE/'terms.php').read_bytes(),
         'site/assets/hollowdeep-branding.css':(HERE/'site-branding.css').read_bytes(),
         'browser/assets/hollowdeep-branding.css':(HERE/'browser-branding.css').read_bytes()}
    for name in IMAGES:
        b=image(name);new['browser/assets/'+name]=b
        if 'backdrop' not in name:new['site/assets/'+name]=b
    for p in new:
        root,rel=p.split('/',1);absent((site if root=='site' else browser)/rel)
    files.update(new)
    for p,b in files.items():
        dst=out/p;dst.parent.mkdir(parents=True,exist_ok=True)
        with dst.open('xb') as f:f.write(b)
    print('HOLLOWDEEP_BRANDING_EXACT_STAGE_OK',json.dumps({p:sha(b) for p,b in files.items()},sort_keys=True))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('site','browser','out'):a.add_argument('--'+n,type=Path,required=True)
    x=a.parse_args();stage(x.site,x.browser,x.out)

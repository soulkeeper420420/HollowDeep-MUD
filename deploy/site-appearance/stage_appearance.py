"""Stage a reviewed shared site header and Admin dashboard, never modify inputs."""
from pathlib import Path
import argparse,hashlib,json,re
def sha(raw):return hashlib.sha256(raw).hexdigest()
def once(raw,before,after):
    if raw.count(before)!=1:raise ValueError("Unknown shared website anchor")
    return raw.replace(before,after,1)
def stage_common(raw):
    raw=once(raw,b"function hd_header(string $title, string $active): void {",b"function hd_header(string $title, string $active): void {\n    require_once '/var/www/hollowdeep/app/hollowdeep-appearance/appearance-lib.php';\n    $appearance = hd_appearance_read();")
    raw=once(raw,b'<link rel="stylesheet" href="assets/site.css">',b'<link rel="stylesheet" href="assets/site.css">\n<link rel="stylesheet" href="site-theme.php">')
    raw=once(raw,b'<title><?=hd_escape($title)?> | HollowDeep</title>',b'<title><?=hd_escape($title)?> | <?=hd_escape($appearance[\'site_title\']??\'HollowDeep\')?></title>')
    raw=once(raw,b'<span>HOLLOWDEEP<small>THE REALM BELOW</small></span>',b'<span><?=hd_escape($appearance[\'site_title\']??\'HOLLOWDEEP\')?><small><?=hd_escape($appearance[\'site_tagline\']??\'THE REALM BELOW\')?></small></span>')
    return raw
def stage_admin(raw):
    if b'/admin/site-appearance.php' in raw:raise ValueError("Existing Admin appearance link")
    # Only append to the reviewed admin page's exact final page_end.
    return once(raw,b"page_end();",b"echo '<p><a href=\"/admin/site-appearance.php\">Site appearance and customization</a></p>';\npage_end();")
def main():
    p=argparse.ArgumentParser();p.add_argument("--common",type=Path,required=True);p.add_argument("--admin",type=Path,required=True);p.add_argument("--common-sha",required=True);p.add_argument("--admin-sha",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if a.out.exists():raise ValueError("New stage required")
    values={}
    for p,h,f,n in [(a.common,a.common_sha,stage_common,"common.php"),(a.admin,a.admin_sha,stage_admin,"admin-index.php")]:
        if p.is_symlink() or not p.is_file() or not re.fullmatch(r"[0-9a-f]{64}",h):raise ValueError("Unsafe input")
        raw=p.read_bytes()
        if sha(raw)!=h:raise ValueError("Input drift")
        values[n]=(h,f(raw))
    a.out.mkdir(mode=0o700)
    for n,(h,b) in values.items():(a.out/n).write_bytes(b)
    (a.out/"manifest.json").write_text(json.dumps({n:{"before":h,"after":sha(b)} for n,(h,b) in values.items()},sort_keys=True)+"\n")
if __name__=="__main__":main()

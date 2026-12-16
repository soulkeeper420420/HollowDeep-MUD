#!/usr/bin/env python3
"""Idempotent public news entry for the website-only Control Center milestone."""
import argparse,fcntl,os,subprocess,tempfile
from pathlib import Path
from install import run,safe_dir,snapshot,atomic
HERE=Path(__file__).resolve().parent;REPO=HERE.parents[1]
NEWS=Path('/var/www/hollowdeep/public/hollowdeep-site/news.php')
ANCHOR='<article class="timeline-item" id="oceancrest-city-hunts">'
MARK='id="staff-release-studio"'
ARTICLE='''<article class="timeline-item" id="staff-release-studio"><span class="timeline-tag">LIVE &middot; 15 DECEMBER 2026</span>
<h2>Website Control Center and Release Studio</h2>
<p>Authorized staff now have a private Content Workbench for draft item, monster and spell data, with revision history and spell-location planning. Release Studio validates uploads up to 15 MB, previews staged content and records publication and recovery receipts.</p>
<p>The online Help Editor lets administrators write or revise help drafts directly in the browser. The first controlled publishing pilot is limited to the existing REPORT command help file, with explicit administrator approval, verified backups and separate rollback approval.</p>
<p>This is a staff and building workflow update; it did not change player records or gameplay during installation. <a href="https://github.com/soulkeeper420420/HollowDeep-MUD/pull/70">View the publishing pilot on GitHub</a>.</p></article>
'''
def insert_news(source):
    if MARK in source:
        if source.count(MARK)==1 and ARTICLE in source:return source
        raise RuntimeError('Existing news article differs')
    if source.count(ANCHOR)!=1:raise RuntimeError('Unexpected public news layout')
    return source.replace(ANCHOR,ARTICLE+ANCHOR,1)

def install_news(commit):
    if os.geteuid()!=0 or '172.233.176.81/' not in run('ip','-o','addr','show'):raise RuntimeError('Authorized HollowDeep host only')
    if run('git','-C',REPO,'rev-parse','HEAD')!=commit or run('git','-C',REPO,'status','--porcelain'):raise RuntimeError('Clean reviewed checkout required')
    safe_dir(NEWS.parent)
    before=snapshot(NEWS)
    if before is None:raise RuntimeError('Public news file unavailable')
    updated=insert_news(before[0].decode()).encode()
    with tempfile.TemporaryDirectory() as tmp:
        check=Path(tmp)/'news.php';check.write_bytes(updated);run('php','-l',check)
    pid=run('systemctl','show','-p','MainPID','--value','hollowdeep.service')
    backup=Path(tempfile.mkdtemp(prefix='hd-control-center-news-',dir='/root'));backup.chmod(0o700)
    (backup/'news.php').write_bytes(before[0]);(backup/'news.php').chmod(0o600)
    changed=False
    try:
        if snapshot(NEWS)!=before:raise RuntimeError('Concurrent website change')
        if updated!=before[0]:atomic(NEWS,updated,before[1],before[2]);changed=True
        for host in ('hollowdeepmud.com','www.hollowdeepmud.com'):
            page=run('curl','--fail','-sS','--max-time','10','--resolve',host+':443:127.0.0.1','https://'+host+'/hollowdeep-site/news.php')
            if MARK not in page or ANCHOR not in page:raise RuntimeError('New or existing public news entry missing')
        if run('systemctl','show','-p','MainPID','--value','hollowdeep.service')!=pid:raise RuntimeError('Native PID changed')
        print('HD_CONTROL_CENTER_NEWS_LIVE_OK')
    except BaseException:
        if changed:atomic(NEWS,*before)
        raise
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('commit');a=p.parse_args()
    with open('/run/lock/hollowdeep-browser-update','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);install_news(a.commit)

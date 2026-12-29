"""Real desktop/mobile PHP browser replay with synthetic fixture."""
import shutil,socket,subprocess,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
def main():
    with tempfile.TemporaryDirectory(prefix='hd-spell-browser.') as d:
        site=Path(d);(site/'assets').mkdir()
        for n in ('spell-planner.php','spell-catalog.json'):shutil.copyfile(ROOT/n,site/n)
        for n in ('spell-planner.css','spell-planner.js'):shutil.copyfile(ROOT/n,site/'assets'/n)
        (site/'common.php').write_text('''<?php
function hd_header($title,$active){echo '<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Spellcraft Planner</title></head><body><main>';}
function hd_footer(){echo '</main></body></html>';}
''')
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        base=f'http://127.0.0.1:{port}'
        proc=subprocess.Popen(['php','-S',f'127.0.0.1:{port}','-t',str(site)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(40):
                try:
                    with urllib.request.urlopen(base+'/spell-planner.php',timeout=.3) as f:assert f.status==200
                    break
                except OSError:time.sleep(.15)
            else:raise RuntimeError('PHP did not start')
            with sync_playwright() as pw:
                b=pw.chromium.launch(headless=True);p=b.new_page(viewport={'width':1280,'height':850});req=[];p.on('request',lambda r:req.append(r.url))
                p.goto(base+'/spell-planner.php')
                assert p.get_by_role('heading',name='Spellcraft Planner').is_visible()
                assert p.locator('tr[data-name]').count()==31
                p.get_by_label('Planned casts of fireball').fill('2');p.get_by_label('Planned casts of voidburn').fill('1')
                p.locator('#spell-budget').fill('40')
                assert p.locator('#spell-casts').inner_text()=='3';assert p.locator('#spell-total').inner_text()=='42 MP';assert p.locator('#spell-remaining').inner_text()=='−2 MP'
                p.locator('#spell-realm').select_option('void');assert p.locator('tr[data-name="fireball"]').is_hidden();assert p.locator('tr[data-name="voidburn"]').is_visible()
                assert p.locator('#spell-total').inner_text()=='42 MP'
                p.locator('#spell-search').fill('drain');assert p.locator('tr[data-name="voidburn"]').is_hidden()
                p.get_by_role('button',name='Save plan on this browser').click();p.reload();p.get_by_role('button',name='Load saved plan').click();assert p.locator('#spell-total').inner_text()=='42 MP'
                p.get_by_label('Planned casts of fireball').fill('100');assert p.locator('#spell-save').is_disabled()
                p.get_by_role('button',name='Clear plan').click();assert p.locator('#spell-total').inner_text()=='0 MP'
                assert p.evaluate("localStorage.getItem('hollowdeep-spell-plan-v1')===null")
                p.set_viewport_size({'width':390,'height':844});assert p.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                assert all(url.startswith(base+'/') for url in req);b.close()
            print('GRIMOIRE_PHP_CHROMIUM_DESKTOP_MOBILE_OK')
        finally:proc.terminate();proc.wait(timeout=5)
if __name__=='__main__':main()

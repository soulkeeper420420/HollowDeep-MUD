"""Real PHP/Chromium desktop/mobile planner fixture, no player accounts."""
import shutil,socket,subprocess,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
def main():
    with tempfile.TemporaryDirectory(prefix='hd-pack-browser.') as d:
        site=Path(d);(site/'assets').mkdir()
        for n in ('pack-planner.php','pack-catalog.json'):shutil.copyfile(ROOT/n,site/n)
        for n in ('pack-planner.css','pack-planner.js'):shutil.copyfile(ROOT/n,site/'assets'/n)
        (site/'common.php').write_text('''<?php
function hd_header($title,$active){echo '<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Expedition Pack Planner</title></head><body><main>';}
function hd_footer(){echo '</main></body></html>';}
''')
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        base=f'http://127.0.0.1:{port}'
        proc=subprocess.Popen(['php','-S',f'127.0.0.1:{port}','-t',str(site)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(40):
                try:
                    with urllib.request.urlopen(base+'/pack-planner.php',timeout=.3) as f:assert f.status==200
                    break
                except OSError:time.sleep(.15)
            else:raise RuntimeError('PHP did not start')
            with sync_playwright() as pw:
                b=pw.chromium.launch(headless=True);p=b.new_page(viewport={'width':1280,'height':850});requests=[];p.on('request',lambda req:requests.append(req.url))
                p.goto(base+'/pack-planner.php')
                assert p.get_by_role('heading',name='Expedition Pack Planner').is_visible()
                p.get_by_label('Quantity of oat bread').fill('2');p.get_by_label('Quantity of springwater flask').fill('3')
                assert p.locator('#pack-food').inner_text()=='12 min 00 sec'
                assert p.locator('#pack-drink').inner_text()=='27 min 00 sec'
                assert p.locator('#pack-weight').inner_text()=='5 lb';assert p.locator('#pack-gold').inner_text()=='19 gold'
                p.locator('#pack-capacity').fill('4');p.locator('#pack-budget').fill('10')
                assert 'Over carrying capacity by 1 lb' in p.locator('#pack-limits').inner_text()
                assert 'Over merchant budget by 9 gold' in p.locator('#pack-limits').inner_text()
                p.get_by_role('button',name='Save checklist').click();p.reload();p.get_by_role('button',name='Load saved checklist').click()
                assert p.locator('#pack-gold').inner_text()=='19 gold'
                p.locator('#pack-search').fill('springwater');assert p.locator('tr[data-key="bread"]').is_hidden()
                p.locator('#pack-search').fill('');p.get_by_label('Quantity of oat bread').fill('100')
                assert p.locator('#pack-save').is_disabled()
                p.get_by_role('button',name='Clear checklist').click()
                assert p.locator('#pack-gold').inner_text()=='0 gold'
                assert p.evaluate("localStorage.getItem('hollowdeep-expedition-pack-v1') === null")
                p.set_viewport_size({'width':390,'height':844})
                assert p.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                assert all(r.startswith(base+'/') for r in requests)
                b.close()
            print('EXPEDITION_PACK_PHP_CHROMIUM_DESKTOP_MOBILE_OK')
        finally:proc.terminate();proc.wait(timeout=5)
if __name__=='__main__':main()

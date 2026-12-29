"""Desktop/mobile comparison replay using real PHP and the pure JS planner."""
import shutil,socket,subprocess,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
def main():
    with tempfile.TemporaryDirectory(prefix='hd-gear-browser.') as d:
        site=Path(d);(site/'assets').mkdir()
        shutil.copyfile(ROOT/'gear-planner.php',site/'gear-planner.php')
        for n in ('gear-planner.css','gear-planner.js'):shutil.copyfile(ROOT/n,site/'assets'/n)
        (site/'common.php').write_text("""<?php
function hd_header($title,$active){echo '<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Equipment Planner</title></head><body><main>';}
function hd_footer(){echo '</main></body></html>';}
""")
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        url=f'http://127.0.0.1:{port}/gear-planner.php'
        proc=subprocess.Popen(['php','-S',f'127.0.0.1:{port}','-t',str(site)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(40):
                try:
                    with urllib.request.urlopen(url,timeout=.3) as f:assert f.status==200
                    break
                except OSError:time.sleep(.15)
            else:raise RuntimeError('PHP did not start')
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True)
                page=browser.new_page(viewport={'width':1280,'height':850});requests=[]
                page.on('request',lambda req:requests.append(req.url))
                page.goto(url)
                assert page.get_by_role('heading',name='Equipment Planner').is_visible()
                page.get_by_role('button',name='Load example').click()
                row=page.get_by_role('row').filter(has_text='Base roll average')
                assert row.get_by_role('cell').all_text_contents()==['4.5','8','+3.5']
                assert page.get_by_role('row').filter(has_text='Condition (%)').get_by_role('cell').all_text_contents()==['50','75','+25']
                page.locator('#candidate-name').fill('<script>bad</script>')
                page.get_by_role('button',name='Compare items').click()
                assert '<script>bad</script>' in page.locator('#gear-comparison-name').inner_text()
                assert page.locator('#gear-comparison-name script').count()==0
                page.locator('#candidate-current').fill('21');page.get_by_role('button',name='Compare items').click()
                assert not page.locator('#gear-result').is_visible()
                page.locator('#candidate-current').fill('15')
                page.get_by_label('Compare gear of the same slot').select_option('armor')
                assert not page.locator('#reference-dice').is_visible()
                page.get_by_role('button',name='Compare items').click()
                assert page.locator('#gear-rows tr').count()==7
                assert all(r.startswith(url.rsplit('/',1)[0]) for r in requests)
                page.get_by_role('button',name='Clear').click()
                assert not page.locator('#gear-result').is_visible()
                page.set_viewport_size({'width':390,'height':844});page.get_by_role('button',name='Load example').click()
                assert page.locator('#gear-result').is_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                browser.close()
            print('GEAR_PLANNER_PHP_CHROMIUM_DESKTOP_MOBILE_OK')
        finally:proc.terminate();proc.wait(timeout=5)
if __name__=='__main__':main()

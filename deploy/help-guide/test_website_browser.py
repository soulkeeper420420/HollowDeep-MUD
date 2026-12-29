"""Real PHP + Chromium field guide replay, using public synthetic shared header."""
import argparse,shutil,socket,subprocess,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
def build_fixture(dst):
    for n in ("field-guide.php","field-guide-search.php"):shutil.copyfile(ROOT/n,dst/n)
    shutil.copyfile(ROOT/"topics.json",dst/"field-guide-topics.json")
    (dst/"assets").mkdir()
    shutil.copyfile(ROOT/"field-guide.css",dst/"assets/field-guide.css")
    (dst/"common.php").write_text("""<?php
function hd_header($title,$active){echo '<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Field Guide</title></head><body><main>';}
function hd_footer(){echo '</main></body></html>';}
""")
def run(site):
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}/field-guide.php"
    proc=subprocess.Popen(["php","-S",f"127.0.0.1:{port}","-t",str(site)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            try:
                with urllib.request.urlopen(base,timeout=.3) as f:assert f.status==200
                break
            except OSError:time.sleep(.15)
        else:raise RuntimeError("PHP fixture did not start")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                page=browser.new_page(viewport={"width":1280,"height":850})
                page.goto(base)
                assert page.get_by_role("heading",name="Adventurer’s Field Guide").is_visible()
                assert page.locator(".hdf-card").count()==9
                page.get_by_label("Find a topic").fill("faction")
                page.get_by_role("button",name="Search",exact=True).click()
                assert page.get_by_role("heading",name="Regional factions").is_visible()
                assert page.locator(".hdf-card").first.get_attribute("id")=="topic-regional-factions"
                page.get_by_role("link",name="Clear",exact=True).click()
                page.get_by_label("Find a topic").fill("fihsing")
                page.get_by_role("button",name="Search",exact=True).click()
                assert page.get_by_role("heading",name="Gathering and cooking").is_visible()
                assert page.locator(".hdf-card").first.get_attribute("id")=="topic-crafts"
                assert page.locator(".hdf-card").count()==2
                page.get_by_role("link",name="Clear",exact=True).click()
                page.get_by_label("Category").select_option("Exploration")
                page.get_by_role("button",name="Search",exact=True).click()
                assert page.locator(".hdf-card").count()==2
                assert page.get_by_role("heading",name="Linked website tools").is_visible()
                page.goto(base+"?q=%3Cscript%3E")
                assert page.locator(".hdf-card").count()==0
                assert "Enter up to 64" in page.locator(".hdf-count").inner_text()
                page.goto(base+"?q[]=fish")
                assert page.locator(".hdf-card").count()==0
                page.set_viewport_size({"width":390,"height":844});page.goto(base)
                assert page.locator(".hdf-card").count()==9
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                assert page.get_by_role("link",name="Character atlas").get_attribute("href")=="/website-account/map"
                print("FIELD_GUIDE_PHP_CHROMIUM_DESKTOP_MOBILE_OK")
            finally:browser.close()
    finally:proc.terminate();proc.wait(timeout=5)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site-root",type=Path);a=p.parse_args()
    if a.site_root:run(a.site_root)
    else:
        with tempfile.TemporaryDirectory(prefix="hd-guide-browser.") as d:
            root=Path(d);build_fixture(root);run(root)

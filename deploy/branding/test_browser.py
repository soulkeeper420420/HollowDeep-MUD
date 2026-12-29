"""Real browser tests for the artwork layer, links and preserved terminal controls."""
import functools,http.server,os,shutil,tempfile,threading
from pathlib import Path
from playwright.sync_api import sync_playwright
from stage_branding import site_patch,browser_patch,IMAGES,HERE

def main():
    with tempfile.TemporaryDirectory(prefix='hd-branding-browser.') as d:
        root=Path(d)
        (root/'assets').mkdir()
        (root/'browser-play/assets').mkdir(parents=True)
        for n in IMAGES:
            for target in (root/'assets',root/'browser-play/assets'):
                shutil.copyfile(HERE/n,target/n)
        shutil.copyfile(HERE/'site-branding.css',root/'assets/hollowdeep-branding.css')
        shutil.copyfile(HERE/'browser-branding.css',root/'browser-play/assets/hollowdeep-branding.css')
        (root/'site-theme.php').write_text('body{color:#ece5d3;background:#202820;margin:0}.brand-symbol{width:40px;height:40px;display:inline-flex}.footer-inner{display:flex;flex-wrap:wrap;gap:20px}')
        shell='''<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="site-theme.php"></head><body><header><a href="index.html"><span class="brand-symbol">H</span>HollowDeep MUD</a></header><main id="main" class="container"><p>Existing page</p></main><footer class="footer-inner"><span>Explore deeper. Write your legend.</span></footer></body></html>'''
        (root/'index.html').write_text(site_patch(shell))
        # Source-only fixture renders static terms body (full PHP lint/integration separate).
        terms=(HERE/'terms.php').read_text()
        body=terms.split('?>',1)[1].split('<?php hd_footer()',1)[0]
        (root/'terms.php').write_text(site_patch(shell.replace('<p>Existing page</p>',body)).replace('href="index.php"','href="index.html"'))
        game='''<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="/browser-play/hollowdeep-crest.webp"><style>body{margin:0;color:#c0cbb7;background:#141b15;min-height:100vh}.topbar{height:58px;background:#151b16;display:flex;align-items:center;gap:8px}.brand-mark{width:40px;height:40px;clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%)}.terminal-panel{background:#141b15;margin:12px;padding:10px}.terminal-output{white-space:pre-wrap;overflow-wrap:anywhere}</style></head><body><div id="root"><header class="topbar"><span class="brand-mark"><svg aria-hidden="true"></svg></span>HollowDeep MUD</header><main class="terminal-panel"><pre class="terminal-output">Welcome to HollowDeep.</pre><label>Command <input id="command"></label><button id="send">Send</button><a href="/">Back to main website</a></main></div><script>document.getElementById("send").onclick=()=>document.querySelector(".terminal-output").textContent=document.getElementById("command").value;</script></body></html>'''
        (root/'browser-play/index.html').write_text(browser_patch(game))
        class Handler(http.server.SimpleHTTPRequestHandler):
            def log_message(self,*a):pass
            def guess_type(self,path):return 'text/css' if path.endswith('site-theme.php') else 'text/html' if path.endswith('terms.php') else super().guess_type(path)
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=d))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base=f'http://127.0.0.1:{server.server_port}'
        try:
            with sync_playwright() as p:
                executable=os.environ.get('HD_CHROMIUM')
                browser=p.chromium.launch(headless=True,**({'executable_path':executable} if executable else {}))
                for width in (1280,390):
                    page=browser.new_page(viewport={'width':width,'height':800})
                    page.goto(base+'/index.html')
                    assert page.get_by_role('link',name='HollowDeep MUD').is_visible()
                    assert page.locator('.hd-brand-banner').is_visible()
                    assert page.locator('.hd-brand-emblem').evaluate('(img)=>img.complete && img.naturalWidth>0')
                    page.get_by_role('link',name='Terms of Service').click()
                    assert page.get_by_role('heading',name='Terms of Service').is_visible()
                    assert page.get_by_role('link',name='HollowDeep community page').is_visible()
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    page.goto(base+'/browser-play/index.html')
                    assert 'hollowdeep-backdrop.webp' in page.locator('body').evaluate('(el)=>getComputedStyle(el).backgroundImage')
                    assert 'hollowdeep-banner.webp' in page.locator('.topbar').evaluate('(el)=>getComputedStyle(el).backgroundImage')
                    for n in IMAGES:
                        assert page.evaluate('(name)=>new Promise(resolve=>{const i=new Image();i.onload=()=>resolve(i.naturalWidth>0);i.onerror=()=>resolve(false);i.src="/browser-play/assets/"+name})',n)
                    assert page.locator('.terminal-panel').evaluate('(el)=>getComputedStyle(el).backgroundColor')=='rgb(20, 27, 21)'
                    page.get_by_label('Command').fill('look')
                    page.get_by_role('button',name='Send').click()
                    assert page.locator('.terminal-output').inner_text()=='look'
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    page.get_by_role('link',name='Back to main website').click()
                    assert page.get_by_role('link',name='Terms of Service').is_visible()
                    page.close()
                browser.close()
            print('HOLLOWDEEP_BRANDING_DESKTOP_MOBILE_IMAGE_AND_CONTROL_FIXTURE_OK')
        finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()

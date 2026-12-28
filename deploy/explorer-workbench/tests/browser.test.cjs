const {test}=require('node:test'), assert=require('node:assert/strict');
const {chromium}=require('playwright');
const fs=require('node:fs/promises'), path=require('node:path'), http=require('node:http');
const C=require('../assets/explorer-core.js');
const base=path.join(__dirname,'..');
test('Explorer browser journey, persistence, import security, responsive layout',async()=>{
  const markup=(await fs.readFile(path.join(base,'explorer.php'),'utf8')).replace(/<\?php[\s\S]*?\?>/g,'');
  const server=http.createServer(async(req,res)=>{
    const target=req.url==='/'?null:req.url.slice(1);
    const allowed={'assets/explorer.css':'text/css','assets/explorer-core.js':'application/javascript','assets/explorer.js':'application/javascript'};
    res.setHeader('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'");
    if(!target){res.setHeader('Content-Type','text/html; charset=utf-8');return res.end('<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body>'+markup+'</body></html>');}
    if(!allowed[target]){res.statusCode=404;return res.end('Not found');}
    res.setHeader('Content-Type',allowed[target]);res.end(await fs.readFile(path.join(base,target)));
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  let browser;
  try{
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined,headless:true,args:['--no-sandbox']});
    const ctx=await browser.newContext({viewport:{width:1440,height:900},permissions:['clipboard-read','clipboard-write'],acceptDownloads:true});
    const page=await ctx.newPage(),errors=[];
    page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error'&&m.text().includes('Content Security Policy'))errors.push(m.text());});
    page.on('dialog',d=>d.accept());
    await page.goto('http://127.0.0.1:'+server.address().port);
    const id=x=>page.locator('#hdx-'+x);
    const fill=(x,v)=>id(x).fill(v);
    const click=x=>id(x).click();
    const submit=x=>id(x).locator('button[type=submit]').click();
    const panel=x=>page.locator('[data-panel='+x+']').click();
    await fill('route-title','Fountain expedition');await fill('route-from','Fountain');await fill('route-to','Hill');await fill('route-steps','north\neast\nup');await submit('route-form');
    assert.equal(await id('route-count').textContent(),'1');
    await id('route-checks').locator('input').first().check();assert.equal(await id('route-progress').textContent(),'1 / 3');
    await click('route-next');await page.waitForFunction(()=>document.querySelector('#hdx-message').textContent.includes('copied'));assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),'east');
    await page.reload();assert.equal(await id('route-progress').textContent(),'1 / 3');assert.ok(await id('route-checks').locator('input').first().isChecked());
    await click('route-reverse');assert.equal(await id('route-steps').inputValue(),'down\nwest\nsouth');
    await panel('maps');await fill('map-title-new','Oceancrest field map');await submit('map-new');
    async function room(name,x,y){await click('room-new');await fill('room-name',name);await fill('room-x',String(x));await fill('room-y',String(y));await submit('room-form');}
    await room('Fountain',1,1);await room('Gate',2,1);await room('Dock',2,2);
    assert.match(await id('map-stats').textContent(),/3 rooms/);
    await room('Duplicate',1,1);assert.match(await id('message').textContent(),/same map cell/i);
    assert.match(await id('map-stats').textContent(),/3 rooms/);
    const options=await id('link-from').locator('option').evaluateAll(a=>a.slice(1).map(o=>o.value));
    const [a,b,c]=options;
    await id('link-from').selectOption(a);await id('link-to').selectOption(b);await fill('link-go','east');await fill('link-back','west');await submit('link-form');
    await id('link-from').selectOption(b);await id('link-to').selectOption(c);await fill('link-go','go passage');await submit('link-form');
    await id('path-from').selectOption(c);await id('path-to').selectOption(a);await submit('path-form');assert.match(await id('path-output').textContent(),/No recorded path/);
    await id('path-from').selectOption(a);await id('path-to').selectOption(c);await submit('path-form');assert.match(await id('path-output').textContent(),/2 recorded steps/);await click('path-save');assert.equal(await id('route-steps').inputValue(),'east\ngo passage');
    await panel('notes');await fill('note-title','<img src=invalid onerror=alert(1)>');await fill('note-body','<script>alert(1)</script>');await submit('note-form');assert.match(await id('note-list').textContent(),/<img src=invalid/);assert.equal(await id('note-list').locator('img,script').count(),0);
    await fill('task-text','Pack a ration');await submit('task-form');await id('task-list').locator('input').check();assert.equal(await id('task-count').textContent(),'1 / 1');
    const downloadPromise=page.waitForEvent('download');await click('export');const download=await downloadPromise;const data=await fs.readFile(await download.path());assert.equal(C.parseImport(data.toString()).routes.length,3);
    await id('file').setInputFiles({name:'bad.json',mimeType:'application/json',buffer:Buffer.from('{"version":99}')});await page.waitForFunction(()=>document.querySelector('#hdx-message').classList.contains('hdx-error'));assert.equal(await id('route-count').textContent(),'3');
    await id('file').setInputFiles({name:'backup.json',mimeType:'application/json',buffer:data});await page.waitForFunction(()=>document.querySelector('#hdx-message').textContent.includes('Notebook imported'));assert.equal(await id('task-count').textContent(),'1 / 1');
    await page.reload();await panel('notes');assert.equal(await id('task-count').textContent(),'1 / 1');
    await panel('tools');await submit('repair-form');assert.equal(await id('repair-result').textContent(),'80 gold');await submit('split-form');assert.match(await id('split-result').textContent(),/166 gold each · 2 leftover/);
    await fill('repair-current','101');await submit('repair-form');assert.match(await id('message').textContent(),/Current condition/);
    await fill('cmd-search','healer');assert.equal(await id('commands').locator('article').count(),1);
    await page.setViewportSize({width:390,height:844});await panel('maps');assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),'mobile page overflow');
    assert.deepEqual(errors,[]);
  }finally{await browser?.close();await new Promise(resolve=>server.close(resolve));}
});

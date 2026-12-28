(function () {
  'use strict';
  const C=window.HDExplorerCore, root=document.getElementById('hd-explorer');
  if(!C||!root)return;
  const $=id=>document.getElementById('hdx-'+id);
  const on=(id,event,fn)=>$(id).addEventListener(event,fn);
  const val=id=>$(id).value;
  const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  const button=(label,handler,cls='hdx-button')=>{const n=el('button',cls,label);n.type='button';n.addEventListener('click',handler);return n;};
  const money=n=>n.toLocaleString('en-US');
  const clone=v=>JSON.parse(JSON.stringify(v));
  let storage;try{storage=window.localStorage;}catch{}
  const loaded=C.load(storage);
  let data=loaded.data,writable=loaded.writable,routeId=data.routes[0]?.id||null,mapId=data.maps[0]?.id||null,roomId=null,noteId=null,path=null;
  const activeRoute=()=>data.routes.find(r=>r.id===routeId);
  const activeMap=()=>data.maps.find(m=>m.id===mapId);
  const activeRoom=()=>activeMap()?.rooms.find(r=>r.id===roomId);
  const activeNote=()=>data.notes.find(n=>n.id===noteId);
  const mapName=(m,id)=>m.rooms.find(r=>r.id===id)?.name||'Unknown room';
  function message(text,error=false){$('message').textContent=text;$('message').classList.toggle('hdx-error',error);}
  function storageStatus(text,warning=false){
    $('storage').classList.toggle('hdx-warning',warning);
    $('storage').lastElementChild.textContent=text;
  }
  storageStatus(loaded.writable?'Saved in this browser, not linked to your MUD account. Export a backup before clearing browser data.':loaded.message,!loaded.writable);
  function update(next,notice){
    const cleaned=C.validate(next);data=cleaned;
    if(writable&&!C.save(storage,cleaned))writable=false;
    if(!writable)storageStatus('Changes are in this tab only. Export a backup before closing or navigating away.',true);
    $('route-count').textContent=String(data.routes.length);$('map-count').textContent=String(data.maps.length);
    message(notice+(writable?'':' Export a backup to keep this change.'));
  }
  function mutate(fn,notice){const next=clone(data);fn(next);update(next,notice);}
  function guarded(fn){return event=>{try{fn(event);}catch(e){message(e instanceof Error?e.message:'Could not complete that action.',true);}};}
  function submit(id,fn){on(id,'submit',guarded(e=>{e.preventDefault();fn(e);}));}
  function showPanel(name){
    for(const panel of root.querySelectorAll('[data-section]'))panel.hidden=panel.dataset.section!==name;
    for(const tab of root.querySelectorAll('[data-panel]'))tab.setAttribute('aria-pressed',String(tab.dataset.panel===name));
    if(name==='maps')drawMap();
  }
  for(const tab of root.querySelectorAll('[data-panel]'))tab.addEventListener('click',()=>showPanel(tab.dataset.panel));
  function emptyList(container,text){container.replaceChildren(el('p','hdx-hint',text));}
  function itemButton(title,detail,selected,handler){
    const b=button('',handler,'hdx-list-button');b.append(el('strong','',title),el('small','',detail));b.setAttribute('aria-pressed',String(selected));return b;
  }
  async function copyText(text,description){
    if(!text){message('There is nothing to copy.',true);return;}
    try{await navigator.clipboard.writeText(text);message(description+' copied. Review before using it in the MUD.');}
    catch{
      const field=el('textarea','hdx-copy-fallback');field.value=text;field.setAttribute('aria-label','Text to copy');root.append(field);field.select();
      let ok=false;try{ok=document.execCommand('copy');}catch{}field.remove();
      message(ok?description+' copied. Review before using it in the MUD.':'Clipboard unavailable. Select the directions or export a backup to copy manually.',!ok);
    }
  }
  function routeText(r){return r.steps.map(s=>s.command).join('\n');}
  function renderRouteList(){
    const box=$('route-list'),needle=val('route-search').trim().toLowerCase();box.replaceChildren();
    if(!data.routes.length){emptyList(box,'No saved routes. Create your first route.');return;}
    const list=data.routes.filter(r=>[r.title,r.from,r.to,r.notes].some(x=>x.toLowerCase().includes(needle)));
    if(!list.length){emptyList(box,'No routes match your search.');return;}
    for(const r of list){const done=r.steps.filter(s=>s.done).length,desc=[r.from&&r.to?r.from+' → '+r.to:r.to||r.from,done+'/'+r.steps.length+' steps'].filter(Boolean).join(' · ');box.append(itemButton(r.title,desc,r.id===routeId,()=>{routeId=r.id;renderRoutes();}));}
  }
  function renderProgress(){
    const r=activeRoute(),box=$('route-progress-box');box.hidden=!r;
    if(!r)return;
    const done=r.steps.filter(s=>s.done).length;
    $('route-progress').textContent=done+' / '+r.steps.length;
    $('route-meter').max=r.steps.length;$('route-meter').value=done;
    $('route-next').disabled=done===r.steps.length;$('route-reset').disabled=done===0;
    const checks=$('route-checks');checks.replaceChildren();
    r.steps.forEach((step,i)=>{
      const row=el('div','hdx-check'),label=el('label'),check=el('input'),span=el('span','hdx-step-code',(i+1)+'. '+step.command);
      check.type='checkbox';check.checked=step.done;label.append(check,span);
      check.addEventListener('change',guarded(()=>{mutate(n=>{n.routes.find(z=>z.id===r.id).steps[i].done=check.checked;},'Travel progress saved.');$('route-progress').textContent=activeRoute().steps.filter(s=>s.done).length+' / '+r.steps.length;$('route-meter').value=activeRoute().steps.filter(s=>s.done).length;$('route-next').disabled=activeRoute().steps.every(s=>s.done);$('route-reset').disabled=activeRoute().steps.every(s=>!s.done);renderRouteList();}));
      row.append(label,button('Copy',()=>copyText(step.command,'Direction')));checks.append(row);
    });
  }
  function renderRoutes(){
    const r=activeRoute();$('route-heading').textContent=r?'Edit saved route':'Create a route';
    $('route-title').value=r?.title||'';$('route-from').value=r?.from||'';$('route-to').value=r?.to||'';
    $('route-steps').value=r?routeText(r):'';$('route-notes').value=r?.notes||'';
    for(const id of ['route-copy','route-reverse','route-delete'])$(id).disabled=!r;
    renderRouteList();renderProgress();
  }
  on('route-search','input',renderRouteList);
  on('new-route','click',()=>{routeId=null;renderRoutes();$('route-title').focus();});
  submit('route-form',()=>{
    const old=activeRoute(),steps=C.routeSteps(val('route-steps'));
    if(old&&old.steps.length===steps.length&&old.steps.every((s,i)=>s.command===steps[i].command))steps.forEach((s,i)=>s.done=old.steps[i].done);
    const r={id:old?.id||C.newId(),title:val('route-title'),from:val('route-from'),to:val('route-to'),steps,notes:val('route-notes')};
    mutate(n=>{if(old)n.routes[n.routes.findIndex(x=>x.id===old.id)]=r;else n.routes.unshift(r);},'Route saved.');routeId=r.id;renderRoutes();
  });
  on('route-copy','click',()=>{const r=activeRoute();if(r)copyText(routeText(r),'Directions');});
  on('route-next','click',()=>{const s=activeRoute()?.steps.find(x=>!x.done);if(s)copyText(s.command,'Next direction');});
  on('route-reset','click',guarded(()=>{const r=activeRoute();if(!r)return;mutate(n=>{n.routes.find(z=>z.id===r.id).steps.forEach(s=>s.done=false);},'Travel progress reset.');renderProgress();renderRouteList();}));
  on('route-reverse','click',guarded(()=>{
    const r=activeRoute();if(!r)return;const steps=C.reverseSteps(r.steps);
    if(!steps){message('A named or custom exit has no known reverse. Create its return route manually, or record both directions on a personal map.',true);return;}
    const reverse={id:C.newId(),title:('Return: '+r.title).slice(0,80),from:r.to,to:r.from,steps,notes:'Reversed cardinal directions from '+r.title+'. Verify exits before traveling.'};
    mutate(n=>n.routes.unshift(reverse),'Return route saved.');routeId=reverse.id;renderRoutes();
  }));
  on('route-delete','click',guarded(()=>{const r=activeRoute();if(!r||!window.confirm('Delete route “'+r.title+'”?'))return;mutate(n=>{n.routes=n.routes.filter(x=>x.id!==r.id);},'Route deleted.');routeId=data.routes[0]?.id||null;renderRoutes();}));
  function chooseOptions(select,rooms,placeholder='Choose a room'){
    const previous=select.value;select.replaceChildren();
    const option=el('option','',placeholder);option.value='';select.append(option);
    for(const r of rooms){const opt=el('option','',r.name+' · '+(r.x+1)+','+(r.y+1));opt.value=r.id;select.append(opt);}
    if(rooms.some(r=>r.id===previous))select.value=previous;
  }
  function roomForm(clear=false){
    const r=clear?null:activeRoom();$('room-heading').textContent=r?'Edit room':'Add room';$('room-delete').disabled=!r;
    $('room-name').value=r?.name||'';$('room-kind').value=r?.kind||'landmark';$('room-notes').value=r?.notes||'';
    if(r){$('room-x').value=String(r.x+1);$('room-y').value=String(r.y+1);}
    else if(activeMap()){const m=activeMap();let spot=null;for(let y=0;y<C.LIMITS.y&&!spot;y++)for(let x=0;x<C.LIMITS.x;x++)if(!m.rooms.some(z=>z.x===x&&z.y===y)){spot={x,y};break;}if(spot){$('room-x').value=String(spot.x+1);$('room-y').value=String(spot.y+1);}}
  }
  const color={landmark:'#d9bd82',town:'#8eb5d6',shop:'#e0aa76',healer:'#9fcaab',danger:'#e59a9c',treasure:'#e7c269',camp:'#b6a3db',other:'#b6aabd'};
  const grid={x:20,y:20,w:104,h:80};
  function drawMap(){
    const can=$('canvas'),ctx=can.getContext('2d');if(!ctx)return;
    ctx.clearRect(0,0,can.width,can.height);ctx.fillStyle='#110e19';ctx.fillRect(0,0,can.width,can.height);
    ctx.strokeStyle='#31263a';ctx.lineWidth=1;
    for(let i=0;i<=C.LIMITS.x;i++){ctx.beginPath();ctx.moveTo(grid.x+i*grid.w,grid.y);ctx.lineTo(grid.x+i*grid.w,grid.y+C.LIMITS.y*grid.h);ctx.stroke();}
    for(let i=0;i<=C.LIMITS.y;i++){ctx.beginPath();ctx.moveTo(grid.x,grid.y+i*grid.h);ctx.lineTo(grid.x+C.LIMITS.x*grid.w,grid.y+i*grid.h);ctx.stroke();}
    ctx.font='11px system-ui,sans-serif';ctx.fillStyle='#998ca5';ctx.textAlign='center';ctx.textBaseline='middle';
    for(let i=0;i<C.LIMITS.x;i++)ctx.fillText(String(i+1),grid.x+(i+.5)*grid.w,10);
    for(let i=0;i<C.LIMITS.y;i++)ctx.fillText(String(i+1),10,grid.y+(i+.5)*grid.h);
    const m=activeMap();if(!m)return;
    const positions=new Map(m.rooms.map(r=>[r.id,{x:grid.x+(r.x+.5)*grid.w,y:grid.y+(r.y+.5)*grid.h,r}]));
    function shorten(s,width){let t=s;while(t.length>1&&ctx.measureText(t+(t===s?'':'…')).width>width)t=t.slice(0,-1);return t===s?t:t+'…';}
    function arrow(x,y,angle,fill){ctx.fillStyle=fill;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x-8*Math.cos(angle-.55),y-8*Math.sin(angle-.55));ctx.lineTo(x-8*Math.cos(angle+.55),y-8*Math.sin(angle+.55));ctx.closePath();ctx.fill();}
    for(const l of m.links){
      const a=positions.get(l.from),b=positions.get(l.to);if(!a||!b)continue;
      const dx=b.x-a.x,dy=b.y-a.y,d=Math.hypot(dx,dy),ux=dx/d,uy=dy/d,overlap=Math.min(Math.abs(45/(ux||.0001)),Math.abs(27/(uy||.0001)));
      const x1=a.x+ux*overlap,y1=a.y+uy*overlap,x2=b.x-ux*overlap,y2=b.y-uy*overlap;
      ctx.strokeStyle=l.back?'#a89a71':'#8c789d';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(x1,y1);ctx.lineTo(x2,y2);ctx.stroke();
      arrow(x2,y2,Math.atan2(dy,dx),ctx.strokeStyle);if(l.back)arrow(x1,y1,Math.atan2(-dy,-dx),ctx.strokeStyle);
      if(d>150){const mx=(a.x+b.x)/2,my=(a.y+b.y)/2;ctx.font='10px system-ui,sans-serif';const label=shorten(l.go+(l.back?' / '+l.back:''),105);ctx.fillStyle='#110e19';ctx.fillRect(mx-ctx.measureText(label).width/2-4,my-8,ctx.measureText(label).width+8,16);ctx.fillStyle='#d4c5d8';ctx.fillText(label,mx,my);}
    }
    for(const {x,y,r} of positions.values()){
      ctx.fillStyle=r.id===roomId?'#423348':'#261e31';ctx.fillRect(x-44,y-27,88,54);ctx.lineWidth=r.id===roomId?3:1.5;ctx.strokeStyle=color[r.kind];ctx.strokeRect(x-44,y-27,88,54);
      ctx.font='600 11px system-ui,sans-serif';ctx.fillStyle='#f1eaf2';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(shorten(r.name,78),x,y-6);
      ctx.font='10px system-ui,sans-serif';ctx.fillStyle=color[r.kind];ctx.fillText(shorten(r.kind,78),x,y+10);
    }
  }
  function clearPath(){path=null;$('path-output').replaceChildren(el('p','hdx-hint','Choose two rooms to calculate directions.'));$('path-save').disabled=true;$('path-copy').disabled=true;}
  function renderMaps(){
    const mapSelect=$('map-choose');mapSelect.replaceChildren();const zero=el('option','',data.maps.length?'Choose a map':'No saved maps');zero.value='';mapSelect.append(zero);
    for(const m of data.maps){const o=el('option','',m.title);o.value=m.id;mapSelect.append(o);}mapSelect.value=mapId||'';
    const m=activeMap();$('map-empty').hidden=Boolean(m);$('map-workspace').hidden=!m;if(!m)return;
    $('map-title').value=m.title;$('map-stats').textContent=m.rooms.length+' rooms · '+m.links.length+' connections';
    for(const id of ['link-from','link-to','path-from','path-to'])chooseOptions($(id),m.rooms);
    $('link-submit').disabled=m.rooms.length<2;$('path-find').disabled=m.rooms.length<2;
    const list=$('room-list');list.replaceChildren();if(!m.rooms.length)emptyList(list,'No rooms yet.');
    for(const r of [...m.rooms].sort((a,b)=>a.y-b.y||a.x-b.x))list.append(itemButton(r.name,r.kind+' · column '+(r.x+1)+', row '+(r.y+1),r.id===roomId,()=>{roomId=r.id;roomForm();drawMap();renderRoomSelection();}));
    const links=$('link-list');links.replaceChildren();if(!m.links.length)emptyList(links,'No connections yet.');
    for(const l of m.links){
      const row=el('div','hdx-row-item'),info=el('div');info.append(el('strong','',mapName(m,l.from)+(l.back?' ↔ ':' → ')+mapName(m,l.to)),el('small','',l.go+(l.back?' / '+l.back:' · one-way')));
      row.append(info,button('Remove',guarded(()=>{if(!window.confirm('Remove this map connection?'))return;mutate(n=>{const z=n.maps.find(x=>x.id===m.id);z.links=z.links.filter(x=>x.id!==l.id);},'Connection removed.');renderMaps();}),'hdx-button hdx-danger'));links.append(row);
    }
    roomForm();clearPath();drawMap();
  }
  function renderRoomSelection(){const m=activeMap();if(!m)return;const list=$('room-list'),rooms=[...m.rooms].sort((a,b)=>a.y-b.y||a.x-b.x);Array.from(list.querySelectorAll('button')).forEach((b,i)=>b.setAttribute('aria-pressed',String(rooms[i]?.id===roomId)));}
  submit('map-new',()=>{const m={id:C.newId(),title:val('map-title-new'),rooms:[],links:[]};mutate(n=>n.maps.unshift(m),'Map created.');mapId=m.id;roomId=null;$('map-title-new').value='';renderMaps();$('room-name').focus();});
  on('map-choose','change',()=>{mapId=val('map-choose')||null;roomId=null;renderMaps();});
  submit('map-rename',()=>{const m=activeMap();if(!m)return;mutate(n=>{n.maps.find(z=>z.id===m.id).title=val('map-title');},'Map renamed.');renderMaps();});
  on('map-delete','click',guarded(()=>{const m=activeMap();if(!m||!window.confirm('Delete map “'+m.title+'”, including all its rooms and connections? Saved routes remain.'))return;mutate(n=>{n.maps=n.maps.filter(x=>x.id!==m.id);},'Map deleted.');mapId=data.maps[0]?.id||null;roomId=null;renderMaps();}));
  on('room-new','click',()=>{roomId=null;roomForm(true);renderRoomSelection();drawMap();$('room-name').focus();});
  on('canvas','click',event=>{
    const m=activeMap();if(!m)return;
    const canvas=$('canvas'),b=canvas.getBoundingClientRect(),x=Math.floor(((event.clientX-b.left)*canvas.width/b.width-grid.x)/grid.w),y=Math.floor(((event.clientY-b.top)*canvas.height/b.height-grid.y)/grid.h);
    if(x<0||x>=C.LIMITS.x||y<0||y>=C.LIMITS.y)return;
    const r=m.rooms.find(z=>z.x===x&&z.y===y);
    if(r){roomId=r.id;roomForm();}
    else{roomId=null;roomForm(true);$('room-x').value=String(x+1);$('room-y').value=String(y+1);message('Room position set: column '+(x+1)+', row '+(y+1)+'. Enter a name and save.');}
    renderRoomSelection();drawMap();
  });
  submit('room-form',()=>{
    const m=activeMap();if(!m)return;const old=activeRoom(),r={id:old?.id||C.newId(),name:val('room-name'),x:Number(val('room-x'))-1,y:Number(val('room-y'))-1,kind:val('room-kind'),notes:val('room-notes')};
    mutate(n=>{const z=n.maps.find(x=>x.id===m.id);if(old)z.rooms[z.rooms.findIndex(x=>x.id===old.id)]=r;else z.rooms.push(r);},'Room saved.');roomId=r.id;renderMaps();
  });
  on('room-delete','click',guarded(()=>{const m=activeMap(),r=activeRoom();if(!m||!r||!window.confirm('Delete room “'+r.name+'” and its connections?'))return;mutate(n=>{const z=n.maps.find(x=>x.id===m.id);z.rooms=z.rooms.filter(y=>y.id!==r.id);z.links=z.links.filter(y=>y.from!==r.id&&y.to!==r.id);},'Room and attached connections removed.');roomId=null;renderMaps();}));
  submit('link-form',()=>{
    const m=activeMap();if(!m)return;const l={id:C.newId(),from:val('link-from'),to:val('link-to'),go:val('link-go'),back:val('link-back')};
    mutate(n=>{n.maps.find(x=>x.id===m.id).links.push(l);},'Map connection saved.');$('link-go').value='';$('link-back').value='';renderMaps();
  });
  function renderPath(){
    const box=$('path-output');box.replaceChildren();$('path-save').disabled=!path;$('path-copy').disabled=!path;
    if(!path){box.append(el('p','hdx-hint','No recorded path connects these rooms in that direction. Add more exits or explicit return directions.'));return;}
    box.append(el('strong','',path.steps.length+' recorded step'+(path.steps.length===1?'':'s')));
    const list=el('ol');for(const step of path.steps){const li=el('li'),code=el('code','',step.command);li.append(code,document.createTextNode(' → '+step.name));list.append(li);}box.append(list);
  }
  submit('path-form',()=>{
    const m=activeMap(),from=val('path-from'),to=val('path-to');if(!m)return;
    if(from===to){clearPath();message('Choose two different rooms.',true);return;}
    const steps=C.shortestPath(m,from,to);path=steps?{from:mapName(m,from),to:mapName(m,to),steps:steps.map(s=>({command:s.command,name:mapName(m,s.roomId)})),map:m.title}:null;renderPath();if(!path)message('No route found in your recorded connections.',true);
  });
  for(const id of ['path-from','path-to'])on(id,'change',clearPath);
  on('path-copy','click',()=>{if(path)copyText(path.steps.map(s=>s.command).join('\n'),'Map route');});
  on('path-save','click',guarded(()=>{
    if(!path)return;const r={id:C.newId(),title:(path.from+' → '+path.to).slice(0,80),from:path.from,to:path.to,steps:path.steps.map(s=>({command:s.command,done:false})),notes:'Planned from personal map: '+path.map+'. Verify exits and hazards in the realm.'};
    mutate(n=>n.routes.unshift(r),'Map path saved as a route.');routeId=r.id;renderRoutes();showPanel('routes');
  }));
  function renderNoteList(){
    const list=$('note-list'),needle=val('note-search').trim().toLowerCase();list.replaceChildren();
    const found=data.notes.filter(n=>[n.title,n.kind,n.body].some(x=>x.toLowerCase().includes(needle)));
    if(!found.length){emptyList(list,data.notes.length?'No matching field notes.':'No field notes yet.');return;}
    for(const n of found)list.append(itemButton(n.title,n.kind+' · '+n.body.slice(0,100)+(n.body.length>100?'…':''),n.id===noteId,()=>{noteId=n.id;renderNotes();}));
  }
  function renderNotes(){
    const n=activeNote();$('note-title').value=n?.title||'';$('note-kind').value=n?.kind||'general';$('note-body').value=n?.body||'';$('note-delete').disabled=!n;renderNoteList();
  }
  on('note-search','input',renderNoteList);
  on('note-new','click',()=>{noteId=null;renderNotes();$('note-title').focus();});
  submit('note-form',()=>{const old=activeNote(),n={id:old?.id||C.newId(),title:val('note-title'),kind:val('note-kind'),body:val('note-body')};mutate(d=>{if(old)d.notes[d.notes.findIndex(z=>z.id===old.id)]=n;else d.notes.unshift(n);},'Field note saved.');noteId=n.id;renderNotes();});
  on('note-delete','click',guarded(()=>{const n=activeNote();if(!n||!window.confirm('Delete note “'+n.title+'”?'))return;mutate(d=>{d.notes=d.notes.filter(z=>z.id!==n.id);},'Field note removed.');noteId=null;renderNotes();}));
  function taskCount(){$('task-count').textContent=data.tasks.filter(x=>x.done).length+' / '+data.tasks.length;$('task-clear').disabled=!data.tasks.some(x=>x.done);}
  function renderTasks(){
    const list=$('task-list');list.replaceChildren();taskCount();if(!data.tasks.length){emptyList(list,'Add preparation tasks for your next adventure.');return;}
    for(const task of data.tasks){const row=el('div','hdx-check'),label=el('label'),check=el('input');check.type='checkbox';check.checked=task.done;label.append(check,el('span','',task.text));check.addEventListener('change',guarded(()=>{mutate(n=>{n.tasks.find(t=>t.id===task.id).done=check.checked;},'Checklist saved.');taskCount();}));row.append(label,button('Remove',guarded(()=>{mutate(n=>{n.tasks=n.tasks.filter(t=>t.id!==task.id);},'Checklist item removed.');renderTasks();}),'hdx-button hdx-danger'));list.append(row);}
  }
  submit('task-form',()=>{const t={id:C.newId(),text:val('task-text'),done:false};mutate(n=>n.tasks.push(t),'Checklist item added.');$('task-text').value='';renderTasks();});
  on('task-clear','click',guarded(()=>{if(!data.tasks.some(x=>x.done)||!window.confirm('Clear completed checklist items?'))return;mutate(n=>{n.tasks=n.tasks.filter(x=>!x.done);},'Completed checklist items removed.');renderTasks();}));
  submit('repair-form',()=>{$('repair-result').textContent=money(C.repairPrice(Number(val('repair-value')),Number(val('repair-current')),Number(val('repair-max'))))+' gold';});
  submit('split-form',()=>{const r=C.splitGold(Number(val('split-gold')),Number(val('split-members')));$('split-result').textContent=money(r.share)+' gold each · '+money(r.remainder)+' leftover';});
  const commands=[
    ['look','Inspect the room and visible exits.','Travel'],['go <exit>','Travel using a named exit.','Travel'],['compass','Inspect your compass for a treasure survey.','Travel'],['locate treasure','Check your treasure hunting clues.','Treasure'],
    ['talk healer heal','Free health and mana restoration outside combat at Oceancrest Memorial Fountain.','Survival'],['provisions','Check remaining food and water.','Survival'],['eat <item>','Consume a carried food item.','Survival'],['drink <item>','Consume a carried drink.','Survival'],
    ['crafts','Review wilderness craft locations and recipes.','Crafting'],['fish','Fish at an appropriate location.','Crafting'],['forage berries','Gather berries at a suitable location.','Crafting'],['cook wildstew','Prepare stew from the required ingredients at a cooking station.','Crafting'],
    ['equipment condition','Inspect worn equipment durability.','Gear'],['repair quote <item>','Preview safe maintenance pricing.','Gear'],['repair maintain <item>','Restore carried repairable gear at a smithy outside combat.','Gear'],['id <item>','Inspect your equipment or item.','Gear'],
    ['bounty rank','Review your regional standing.','Quests'],['help <topic>','Look up a game command or spell.','Reference'],['score','Review character statistics.','Reference'],['inventory','List carried items.','Reference']
  ];
  function renderCommands(){
    const needle=val('cmd-search').trim().toLowerCase(),box=$('commands');box.replaceChildren();
    for(const [command,desc,category] of commands.filter(row=>row.some(x=>x.toLowerCase().includes(needle)))){const article=el('article');article.append(el('code','',command),el('small','',desc),button('Copy',()=>copyText(command,'Command')));box.append(article);}
    if(!box.children.length)emptyList(box,'No matching commands.');
  }
  on('cmd-search','input',renderCommands);
  function renderAll(){
    $('route-count').textContent=String(data.routes.length);$('map-count').textContent=String(data.maps.length);
    renderRoutes();renderMaps();renderNotes();renderTasks();renderCommands();
  }
  on('export','click',guarded(()=>{
    const backup=JSON.stringify(C.validate(data)),blob=new Blob([backup],{type:'application/json'});
    const url=URL.createObjectURL(blob),link=el('a');link.href=url;link.download='hollowdeep-explorer-notebook-'+new Date().toISOString().slice(0,10)+'.json';root.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);message('Notebook backup exported. Keep this file private.');
  }));
  on('import','click',()=>$('file').click());
  on('file','change',async()=>{
    const file=$('file').files?.[0];$('file').value='';if(!file)return;
    try{
      if(file.size>C.MAX_BYTES)throw new Error('Backup is too large.');
      const next=C.parseImport(await file.text());
      if(!window.confirm('Replace your current Explorer’s Workbench notebook with this backup? Export the current notebook first if you want to keep it.'))return;
      // An explicit import permits replacement of a previously unreadable backup.
      writable=Boolean(storage);update(next,'Notebook imported.');routeId=data.routes[0]?.id||null;mapId=data.maps[0]?.id||null;roomId=null;noteId=null;renderAll();
      if(writable)storageStatus('Saved in this browser, not linked to your MUD account. Export a backup before clearing browser data.');
    }catch(e){message(e instanceof Error?e.message:'Could not import that backup.',true);}
  });
  window.addEventListener('storage',event=>{
    if(event.key!==C.KEY&&event.key!==null)return;
    // Never silently overwrite another tab's later edits.
    writable=false;storageStatus('Another tab changed this notebook. Changes here are in this tab only; export before reloading.',true);
  });
  renderAll();
})();

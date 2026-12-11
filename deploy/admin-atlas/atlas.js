"use strict";
const $=id=>document.getElementById(id);
const data=JSON.parse($("worldData").textContent);
const rooms=new Map(data.rooms.map(([id,name,exits,description])=>[id,{id,name,exits,description,incoming:[]}]));
const groups=new Map(data.groups.map(([id,name,x,y,count,anchor])=>[id,{id,name,x,y,count,anchor,rooms:[]}]));
for(const room of rooms.values()){
  groups.get(Math.floor(room.id/100)).rooms.push(room);
  for(const [label,target,flags] of room.exits){
    rooms.get(target)?.incoming.push([label,room.id,flags]);
  }
}
const HIDDEN=3, BLOCKED=1<<19, CONDITIONAL=0x7ffffff0;
const exitConditions=[
  [4,"lockable"],[5,"closable"],[6,"unpickable"],[7,"naked exit"],
  [8,"climbing gear"],[9,"rappelling gear"],[10,"difficult climb"],[11,"flight required"],
  [12,"female characters"],[13,"male characters"],[14,"pledge required"],[15,"kingdom restricted"],
  [16,"open at night"],[17,"open in daytime"],[18,"guarded"],[20,"class restricted"],[30,"clan members only"]
];
const directions={north:0,northeast:1,east:2,southeast:3,south:4,southwest:5,west:6,northwest:7,up:0,down:4};
const compass=[[0,-1],[1,-1],[1,0],[1,1],[0,1],[-1,1],[-1,0],[-1,-1]];
const requested=roomNumber(new URLSearchParams(location.search).get("room") ?? "");
let selected=rooms.has(requested)?requested:rooms.has(2002)?2002:rooms.keys().next().value, mode="world", nodes=[], edges=[], routeRooms=new Set(), routeLinks=new Set();
const roomHistory=[selected];
let historyIndex=0, routeCommands=[];
let zoom=1, fitScale=1, shiftX=0, shiftY=0, width=1, height=1, drag;
const canvas=$("map"), ctx=canvas.getContext("2d");
$("stats").textContent=rooms.size.toLocaleString()+" mapped rooms · "+groups.size+" room groups · Refreshed "+new Date(data.updatedAt).toLocaleString()+(data.skipped ? " · "+data.skipped+" unreadable records" : "");
for(const group of groups.values()) $("group").add(new Option(group.name+" ("+group.count+")",group.id));
const showExit=exit=> !(exit[2]&BLOCKED) && ($("spoilers").checked || !(exit[2]&HIDDEN));
const usable=room=>room.exits.filter(showExit);
const roomLabel=id=>rooms.get(id)?.name ?? "Unmapped room";
function button(label,action,kind){
  const element=document.createElement("button");
  element.type="button";element.textContent=label;element.className=kind||"";element.addEventListener("click",action);
  return element;
}
function roomNumber(value){
  const query=value.trim().replace(/^#/,"");
  return /^\d+$/.test(query)?Number(query):NaN;
}
function refreshRoom(){
  const room=rooms.get(selected), group=groups.get(Math.floor(selected/100));
  $("group").value=group.id;
  $("roomList").replaceChildren(...group.rooms.map(r=>new Option(r.name+" · #"+r.id,r.id)));
  $("roomList").value=selected;
  $("roomNumber").textContent=group.name+" · #"+selected;
  $("roomTitle").textContent=room.name;
  $("roomBack").disabled=historyIndex===0;
  $("roomForward").disabled=historyIndex===roomHistory.length-1;
  $("description").hidden=!room.description;
  $("roomDescription").textContent=room.description || "";
  renderExits($("exits"),usable(room),"No outbound exits to display.");
  const incoming=room.incoming.filter(showExit);
  $("incomingSummary").textContent="Entrances to this room ("+incoming.length+")";
  renderExits($("incoming"),incoming,"No incoming exits to display.");
}
function exitNote(flags){
  const notes=exitConditions.filter(([bit])=>flags&(1<<bit)).map(([,label])=>label);
  if(flags&1) notes.unshift("secret");
  if(flags&2) notes.unshift("invisible");
  return notes.join(", ");
}
function renderExits(panel,entries,emptyText){
  panel.replaceChildren();
  for(const [name,target,flags] of entries){
    const destination=document.createElement("small");
    const note=exitNote(flags);
    destination.textContent=roomLabel(target)+(rooms.has(target)?" · #"+target:"")+(note?" · "+note:"");
    const exit=rooms.has(target)?button(name||"Unnamed exit",()=>select(target),"exit"):document.createElement("div");
    if(!rooms.has(target)){exit.className="exit unmapped";exit.textContent=name||"Unnamed exit";}
    exit.append(destination);panel.append(exit);
  }
  if(!panel.children.length){
    const label=document.createElement("p");label.className="muted";label.textContent=emptyText;panel.append(label);
  }
}
function select(id,remember=true){
  if(!rooms.has(id)) return;
  if(remember && id!==selected){
    roomHistory.splice(historyIndex+1);
    roomHistory.push(id);
    historyIndex=roomHistory.length-1;
  }
  selected=id;
  const url=new URL(location.href);
  url.searchParams.set("room",id);
  history.replaceState(null,"",url);
  refreshRoom();
  setMode("rooms");
}
function worldGraph(){
  nodes=[...groups.values()].map(g=>({...g,active:g.id===Math.floor(selected/100)}));
  edges=data.links.map(([a,b])=>({a,b,flags:0,arrow:false}));
}
function localGraph(){
  const queue=[{id:selected,name:roomLabel(selected),x:0,y:0,depth:0,active:true}];
  const seen=new Map([[selected,queue[0]]]), occupied=new Set(["0,0"]);
  for(const node of queue){
    if(node.depth>=Number($("depth").value)) continue;
    const room=rooms.get(node.id);
    const exits=usable(room).map(exit=>[...exit,false]).concat(
      room.incoming.filter(showExit).map(exit=>[...exit,true])
    );
    for(const [index,[label,target,,incoming]] of exits.entries()){
      if(seen.has(target)||!rooms.has(target)||queue.length>=62) continue;
      const start=((directions[label.toLowerCase()]??((index+2)%8))+(incoming?4:0))%8;
      let placed;
      for(let distance=1;!placed;distance++){
        for(let turn=0;turn<8;turn++){
          const [dx,dy]=compass[(start+turn)%8], x=node.x+dx*distance, y=node.y+dy*distance;
          const key=x+","+y;
          if(occupied.has(key)) continue;
          placed={id:target,name:roomLabel(target),x,y,depth:node.depth+1};
          occupied.add(key);break;
        }
      }
      seen.set(target,placed);queue.push(placed);
    }
  }
  nodes=queue.map(n=>({...n,x:n.x*190,y:n.y*118}));
  const links=new Map();
  for(const n of queue){
    for(const [,target,flags] of usable(rooms.get(n.id))){
      if(target===n.id||!seen.has(target)) continue;
      const key=Math.min(n.id,target)+","+Math.max(n.id,target);
      const old=links.get(key);
      if(!old) links.set(key,{a:n.id,b:target,flags,arrow:true});
      else if(old.a===target){old.arrow=false;old.flags&=flags;}
    }
  }
  edges=[...links.values()];
}
function setMode(value){
  mode=value;
  $("worldMode").setAttribute("aria-pressed",mode==="world");
  $("roomMode").setAttribute("aria-pressed",mode==="rooms");
  $("nodeLabel").textContent=mode==="world"?"Room group":"Room";
  $("dashed").hidden=mode==="world";
  $("depthControl").hidden=mode==="world";
  $("mapTooltip").hidden=true;
  (mode==="world"?worldGraph:localGraph)();
  $("mapHint").textContent=mode==="world"
    ?"Select a group to explore its rooms. Drag to pan."
    :"Showing "+nodes.length+" nearby rooms. Select a room or drag to pan.";
  fit();
}
function size(){
  const rect=canvas.getBoundingClientRect();
  width=rect.width||1;height=rect.height||1;
  const dpr=window.devicePixelRatio||1;
  canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);
  ctx.setTransform(dpr,0,0,dpr,0,0);fit();
}
function fit(){
  const xs=nodes.map(n=>n.x), ys=nodes.map(n=>n.y);
  const minX=Math.min(...xs), maxX=Math.max(...xs), minY=Math.min(...ys), maxY=Math.max(...ys);
  fitScale=Math.max(.05,Math.min(mode==="world"?1.65:1.2,(width-86)/Math.max(1,maxX-minX),(height-92)/Math.max(1,maxY-minY)));
  zoom=fitScale;shiftX=width/2-(minX+maxX)/2*zoom;shiftY=height/2-(minY+maxY)/2*zoom;
  draw();
}
function point(node){return [node.x*zoom+shiftX,node.y*zoom+shiftY];}
function draw(){
  ctx.clearRect(0,0,width,height);
  ctx.fillStyle="#263b31";
  for(let x=((shiftX%24)+24)%24;x<width;x+=24)
    for(let y=((shiftY%24)+24)%24;y<height;y+=24) ctx.fillRect(x,y,1,1);
  const coordinates=new Map(nodes.map(n=>[n.id,point(n)]));
  for(const edge of edges){
    const [ax,ay]=coordinates.get(edge.a),[bx,by]=coordinates.get(edge.b);
    const highlighted=mode==="rooms"&&routeLinks.has(Math.min(edge.a,edge.b)+","+Math.max(edge.a,edge.b));
    ctx.strokeStyle=highlighted?"#ead598":"#587c6a";ctx.globalAlpha=highlighted?.95:.54;
    ctx.lineWidth=highlighted?2.5:1.15;
    ctx.setLineDash(edge.flags&(HIDDEN|CONDITIONAL)?[4,4]:[]);
    ctx.beginPath();ctx.moveTo(ax,ay);ctx.lineTo(bx,by);ctx.stroke();ctx.setLineDash([]);
    if(edge.arrow){
      const angle=Math.atan2(by-ay,bx-ax);
      const x=bx-Math.cos(angle)*12,y=by-Math.sin(angle)*12;
      ctx.beginPath();ctx.moveTo(x-Math.cos(angle-.52)*7,y-Math.sin(angle-.52)*7);ctx.lineTo(x,y);ctx.lineTo(x-Math.cos(angle+.52)*7,y-Math.sin(angle+.52)*7);ctx.stroke();
    }
  }
  ctx.globalAlpha=1;
  const labels=[];
  const visibleNodes=nodes.filter(n=>{const [x,y]=coordinates.get(n.id);return x>-100&&x<width+100&&y>-50&&y<height+50;});
  visibleNodes.sort((a,b)=>Number(b.active)-Number(a.active)||Number(b.id===89)-Number(a.id===89)||(b.count||0)-(a.count||0));
  for(const node of visibleNodes){
    const [x,y]=coordinates.get(node.id), marked=node.active||(mode==="rooms"&&routeRooms.has(node.id));
    const radius=node.active?8:mode==="world"?Math.min(7,4+Math.sqrt(node.count)/4):5;
    if(node.active){ctx.strokeStyle="#ecd39a66";ctx.beginPath();ctx.arc(x,y,13,0,Math.PI*2);ctx.stroke();}
    ctx.fillStyle=marked?"#ecd39a":"#a2d9be";
    ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.fill();
    if(mode==="world"&&!node.active&&node.count<4&&zoom<fitScale*1.6) continue;
    const name=node.name.length>34?node.name.slice(0,32)+"…":node.name;
    ctx.font=(node.active?"bold 13px":"12px")+" system-ui, sans-serif";
    const textWidth=ctx.measureText(name).width;
    const rect={x:x-textWidth/2-5,y:y+11,w:textWidth+10,h:19};
    if(labels.some(l=>rect.x<l.x+l.w&&rect.x+rect.w>l.x&&rect.y<l.y+l.h&&rect.y+rect.h>l.y)) continue;
    labels.push(rect);
    ctx.fillStyle="#0e1714eb";ctx.fillRect(rect.x,rect.y,rect.w,rect.h);
    ctx.fillStyle=marked?"#f6dea9":"#cfdfd3";ctx.textAlign="center";ctx.textBaseline="middle";
    ctx.fillText(name,x,rect.y+rect.h/2);
  }
}
function scale(factor,x=width/2,y=height/2){
  const next=Math.max(fitScale*.45,Math.min(Math.max(2.8,fitScale*7),zoom*factor));
  shiftX=x-(x-shiftX)*next/zoom;shiftY=y-(y-shiftY)*next/zoom;zoom=next;draw();
}
function hit(x,y){
  let nearest, distance=17;
  for(const node of nodes){
    const [px,py]=point(node), gap=Math.hypot(x-px,y-py);
    if(gap<distance){nearest=node;distance=gap;}
  }
  return nearest;
}
canvas.addEventListener("pointerdown",event=>{
  if(event.button!==0||!event.isPrimary) return;
  drag={id:event.pointerId,x:event.clientX,y:event.clientY,shiftX,shiftY,moved:false};
  canvas.setPointerCapture(event.pointerId);
});
canvas.addEventListener("pointermove",event=>{
  if(!drag){
    const rect=canvas.getBoundingClientRect();
    const node=hit(event.clientX-rect.left,event.clientY-rect.top);
    $("mapTooltip").hidden=!node;
    if(node) $("mapTooltip").textContent=node.name+(mode==="world"?" · "+node.count+" rooms":" · #"+node.id);
    return;
  }
  if(drag.id!==event.pointerId) return;
  $("mapTooltip").hidden=true;
  const dx=event.clientX-drag.x,dy=event.clientY-drag.y;
  drag.moved=drag.moved||Math.hypot(dx,dy)>4;
  if(drag.moved){shiftX=drag.shiftX+dx;shiftY=drag.shiftY+dy;draw();}
});
canvas.addEventListener("pointerup",event=>{
  if(!drag||drag.id!==event.pointerId) return;
  if(!drag.moved){
    const box=canvas.getBoundingClientRect(), node=hit(event.clientX-box.left,event.clientY-box.top);
    if(node) select(mode==="world"?node.anchor:node.id);
  }
  drag=null;
});
canvas.addEventListener("pointercancel",()=>{drag=null;});
canvas.addEventListener("pointerleave",()=>{$("mapTooltip").hidden=true;});
canvas.addEventListener("wheel",event=>{
  if(!event.ctrlKey&&!event.metaKey) return;
  event.preventDefault();
  const box=canvas.getBoundingClientRect();
  scale(event.deltaY<0?1.14:1/1.14,event.clientX-box.left,event.clientY-box.top);
},{passive:false});
canvas.addEventListener("keydown",event=>{
  const deltas={ArrowLeft:[55,0],ArrowRight:[-55,0],ArrowUp:[0,55],ArrowDown:[0,-55]};
  const delta=deltas[event.key];
  if(delta){event.preventDefault();shiftX+=delta[0];shiftY+=delta[1];draw();}
  if(["+","=","-"].includes(event.key)){event.preventDefault();scale(event.key==="-"?1/1.2:1.2);}
});
$("fit").onclick=fit;$("zoomIn").onclick=()=>scale(1.25);$("zoomOut").onclick=()=>scale(1/1.25);
$("worldMode").onclick=()=>setMode("world");$("roomMode").onclick=()=>setMode("rooms");
$("group").onchange=event=>select(groups.get(Number(event.target.value)).anchor);
$("depth").onchange=()=>setMode("rooms");
$("roomBack").onclick=()=>{if(historyIndex>0) select(roomHistory[--historyIndex],false);};
$("roomForward").onclick=()=>{if(historyIndex<roomHistory.length-1) select(roomHistory[++historyIndex],false);};
$("roomList").onchange=event=>select(Number(event.target.value));
document.querySelectorAll("[data-room]").forEach(item=>{
  const id=Number(item.dataset.room);
  item.hidden=!rooms.has(id);
  item.onclick=()=>select(id);
});
function matches(){
  const query=$("search").value.trim().toLocaleLowerCase();
  if(!query) return [];
  const id=roomNumber(query);
  if(!Number.isNaN(id)) return rooms.has(id)?[rooms.get(id)]:[];
  return [...rooms.values()].filter(r=>r.name.toLocaleLowerCase().includes(query))
    .sort((a,b)=>Number(b.name.toLocaleLowerCase().startsWith(query))-Number(a.name.toLocaleLowerCase().startsWith(query))||a.id-b.id);
}
function results(){
  const panel=$("results");
  panel.replaceChildren();
  if(!$("search").value.trim()) return;
  const found=matches();
  if(!found.length){panel.textContent="No rooms found.";return;}
  for(const r of found.slice(0,35)){
    const item=button(r.name,()=>{select(r.id);panel.replaceChildren();},"result");
    const id=document.createElement("small");id.textContent="#"+r.id;item.append(id);panel.append(item);
  }
  if(found.length>35){
    const more=document.createElement("p");more.className="muted";
    more.textContent="Showing 35 of "+found.length+" matches. Refine your search for more specific results.";panel.append(more);
  }
}
$("search").addEventListener("input",results);
$("searchForm").onsubmit=event=>{
  event.preventDefault();
  const found=matches();
  if(found.length===1){select(found[0].id);$("results").replaceChildren();}
  else{results();$("results").querySelector("button")?.focus();}
};
function findRoute(start,end){
  const queue=[start], previous=new Map([[start,null]]);
  for(const id of queue){
    if(id===end) break;
    for(const [label,target,flags] of usable(rooms.get(id))){
      if(!rooms.has(target)||previous.has(target)) continue;
      previous.set(target,{id,label,flags});queue.push(target);
    }
  }
  if(!previous.has(end)) return null;
  const steps=[];
  for(let id=end;id!==start;){
    const step=previous.get(id);
    steps.unshift({...step,target:id});id=step.id;
  }
  return steps;
}
function renderRoute(){
  const box=$("directions"), start=roomNumber($("start").value), end=roomNumber($("end").value);
  box.replaceChildren();routeRooms.clear();routeLinks.clear();routeCommands=[];
  $("routeActions").hidden=true;$("copyStatus").textContent="";draw();
  if(!rooms.has(start)||!rooms.has(end)){box.textContent="Enter two mapped room numbers.";return;}
  const steps=findRoute(start,end);
  if(steps===null){box.textContent="No route found through the exits currently shown.";return;}
  if(!steps.length){box.textContent="Start and destination are the same room.";select(start);return;}
  routeRooms=new Set([start,...steps.map(step=>step.target)]);
  routeLinks=new Set(steps.map(step=>Math.min(step.id,step.target)+","+Math.max(step.id,step.target)));
  routeCommands=steps.map(step=>step.label).filter(Boolean);
  $("routeActions").hidden=!routeCommands.length || !navigator.clipboard;
  const title=document.createElement("p");
  title.textContent=steps.length+" "+(steps.length===1?"exit":"exits")+" from "+roomLabel(start);
  box.append(title);
  const list=document.createElement("ol");
  for(const step of steps){
    const li=document.createElement("li");
    const hint=step.flags&(1<<30)?" (clan members only)":step.flags&CONDITIONAL?" (conditional)":step.flags&HIDDEN?" (hidden)":"";
    li.append((step.label||"Unnamed exit")+" → ",button(roomLabel(step.target)+" #"+step.target,()=>select(step.target)),hint);
    list.append(li);
  }
  box.append(list);select(start);
}
$("copyRoute").onclick=async()=>{
  try{
    await navigator.clipboard.writeText(routeCommands.join("\n"));
    $("copyStatus").textContent="Commands copied.";
  }catch{
    $("copyStatus").textContent="Clipboard unavailable. The commands are listed above.";
  }
};
$("routeForm").onsubmit=event=>{event.preventDefault();renderRoute();};
$("setStart").onclick=()=>{$("planner").open=true;$("start").value=selected;$("end").focus();};
$("setEnd").onclick=()=>{$("planner").open=true;$("end").value=selected;$("start").focus();};
$("spoilers").onchange=()=>{
  refreshRoom();
  if(mode==="rooms"){localGraph();fit();}
  if($("directions").textContent) renderRoute();
};
refreshRoom();setMode(rooms.has(requested)?"rooms":"world");size();new ResizeObserver(size).observe(canvas);

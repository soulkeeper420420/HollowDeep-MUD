/* HollowDeep Character Atlas: no browser storage, no native commands. */
(function(root,factory){
  "use strict";
  const core=factory();
  if(typeof module==="object"&&module.exports){module.exports=core;return}
  if(typeof document!=="object")return;
  const $=id=>document.getElementById(id);
  const csrf=document.querySelector('meta[name="hd-map-session"]')?.content;
  if(!csrf)return;
  const prefix="/website-account/", svgNS="http://www.w3.org/2000/svg";
  const depth=[1,2,3,4].includes(Number(document.body.dataset.depth))?Number(document.body.dataset.depth):2;
  const labels=["names","ids","both"].includes(document.body.dataset.labels)?document.body.dataset.labels:"names";
  const directions=document.body.dataset.directions!=="off";
  let graph=null,bookmarks=[],focus=null,path=null,busy=false,editBusy=false,epoch=0,closed=false,timer=null,pendingRefresh=false;
  const el=(tag,text,cls)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;return node};
  const svg=(tag,attrs={})=>{const node=document.createElementNS(svgNS,tag);for(const [k,v] of Object.entries(attrs))node.setAttribute(k,String(v));return node};
  function clear(message){
    graph=null;bookmarks=[];focus=null;path=null;epoch++;
    for(const id of ["graph","search-results","exits","directions","bookmarks","route-from","route-to"])$(id).replaceChildren();
    for(const id of ["room-count","link-count","saved-count"])$(id).textContent="0";
    $("selected-name").textContent="Choose a discovered room";
    $("route-status").textContent="";
    for(const id of ["marker-label","marker-note","route-label","search"])$(id).value="";
    $("workspace").hidden=true;$("status").textContent=message;
  }
  function statusError(code){
    if(code==="sign-in-required"||code==="session-changed"||code==="link-required"){
      closed=true;return "Your website session or character link changed. Return to your account and reopen the atlas.";
    }
    if(code==="not-current"){closed=true;return "This character generation is no longer current. Your old map is not shown."}
    if(code==="retry-later")return "Refresh limit reached. Try again in a minute.";
    return "Your discoveries are temporarily unavailable. Try refreshing in a moment.";
  }
  async function request(action, fields){
    const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),12000);
    try{
      const options={credentials:"same-origin",cache:"no-store",headers:{"X-HD-Map-View":csrf},signal:controller.signal};
      if(fields){
        options.method="POST";options.headers["Content-Type"]="application/x-www-form-urlencoded";
        options.body=new URLSearchParams({...fields,csrf});
      }
      const response=await fetch(prefix+action,options);
      const type=response.headers.get("Content-Type")||"";
      if(!type.startsWith("application/json")){
        if(response.status===429)return {ok:false,status:"retry-later"};
        if(response.status===401||response.status===403)return {ok:false,status:"session-changed"};
        return {ok:false,status:"unavailable"};
      }
      const data=await response.json();
      return {...data,ok:response.ok&&data.status==="ok"};
    }finally{clearTimeout(timeout)}
  }
  function room(id){return graph?.rooms.find(r=>r.id===id)}
  function showPlan(){
    const from=Number($("route-from").value),to=Number($("route-to").value);
    path=graph?core.knownRoute(graph,from,to):null;
    $("directions").replaceChildren();
    if(path===null)$("route-status").textContent="No confirmed route connects these rooms.";
    else if(!path.length)$("route-status").textContent="Start and destination are the same room.";
    else{
      $("route-status").textContent=path.length+" known "+(path.length===1?"step":"steps");
      for(const step of path){
        const li=el("li");li.append(el("strong",step.direction),document.createTextNode(" — "+room(step.to)?.name));$("directions").append(li);
      }
    }
    $("copy").disabled=!path?.length;$("save-route").disabled=!path?.length||editBusy;
    draw();
  }
  function setFocus(id){
    if(!room(id))return;
    focus=id;renderFocus();draw();renderSearch();
  }
  function draw(){
    const container=$("graph");container.replaceChildren();
    if(!graph?.rooms.length){container.append(el("p","No visible rooms recorded yet. Explore in any MUD client to begin your atlas.","empty"));return}
    const scene=core.neighborhood(graph,focus,45,depth),depths=new Map();
    for(const node of scene.nodes){const arr=depths.get(node.depth)||[];arr.push(node);depths.set(node.depth,arr)}
    const cols=Math.max(...depths.keys())+1, rows=Math.max(...Array.from(depths.values(),x=>x.length));
    const width=Math.max(650, cols*235+45),height=Math.max(270,Math.min(1400, rows*69+65));
    const positions=new Map();
    for(const [depth,nodes] of depths.entries()){
      const step=(height-45)/nodes.length;
      nodes.forEach((node,i)=>positions.set(node.id,{x:110+depth*(width-220)/Math.max(cols-1,1),y:22+step*(i+.5)}));
    }
    const drawing=svg("svg",{viewBox:"0 0 "+width+" "+height,role:"group","aria-label":"Discovered local traversal graph"});
    const defs=svg("defs"),marker=svg("marker",{id:"arrow",markerWidth:8,markerHeight:8,refX:7,refY:3,orient:"auto",markerUnits:"strokeWidth"});
    marker.append(svg("path",{d:"M0,0 L7,3 L0,6 Z",class:"arrow-tip"}));defs.append(marker);drawing.append(defs);
    const planned=new Set((path||[]).map(e=>core.edgeKey(e)));
    const edgeGroups=new Map();
    for(const link of scene.links){
      const k=[Math.min(link.from,link.to),Math.max(link.from,link.to)].join(":");const count=edgeGroups.get(k)||0;edgeGroups.set(k,count+1);
      const a=positions.get(link.from),b=positions.get(link.to),dx=b.x-a.x,dy=b.y-a.y;
      const norm=Math.hypot(dx,dy)||1,ux=dx/norm,uy=dy/norm;
      const sx=a.x+ux*(Math.abs(ux)*82+Math.abs(uy)*21),sy=a.y+uy*(Math.abs(ux)*82+Math.abs(uy)*21);
      const ex=b.x-ux*(Math.abs(ux)*86+Math.abs(uy)*24),ey=b.y-uy*(Math.abs(ux)*86+Math.abs(uy)*24);
      const offset=(count?18*Math.ceil(count/2)*(count%2?1:-1):0),mx=(sx+ex)/2-uy*offset,my=(sy+ey)/2+ux*offset;
      const line=svg("path",{d:"M "+sx+" "+sy+" Q "+mx+" "+my+" "+ex+" "+ey,class:planned.has(core.edgeKey(link))?"map-edge route-edge":"map-edge","marker-end":"url(#arrow)"});
      const title=svg("title");title.textContent=room(link.from)?.name+" → "+room(link.to)?.name+" ("+link.direction+")";line.append(title);drawing.append(line);
      if(directions&&scene.links.length<=40){const label=svg("text",{x:mx,y:my-5,class:"edge-label","text-anchor":"middle"});label.textContent=link.direction.slice(0,18);drawing.append(label)}
    }
    const marked=new Set(bookmarks.filter(x=>x.kind==="marker").map(x=>x.room));
    for(const node of scene.nodes){
      const p=positions.get(node.id),data=room(node.id),active=node.id===focus;
      const group=svg("g",{class:"room-node"+(active?" selected":"")+(marked.has(node.id)?" marked":""),role:"button",tabindex:"0","aria-label":data.name+(marked.has(node.id)?", saved marker":""),"aria-pressed":active});
      group.append(svg("rect",{x:p.x-82,y:p.y-21,width:164,height:42,rx:8}));
      const label=svg("text",{x:p.x,y:p.y+4,"text-anchor":"middle"});
      const labelText=labels==="ids"?String(data.id):labels==="both"?data.id+" "+data.name:data.name;
      label.textContent=(marked.has(node.id)?"◆ ":"")+labelText.slice(0,19)+(labelText.length>19?"…":"");group.append(label);
      const title=svg("title");title.textContent=data.name;group.append(title);
      const select=()=>{setFocus(node.id);const next=Array.from(container.querySelectorAll("[role=button]")).find(n=>n.getAttribute("aria-pressed")==="true");next?.focus()};
      group.addEventListener("click",select);group.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();select()}});drawing.append(group);
    }
    container.append(drawing);
    if(scene.truncated)container.append(el("p","Nearby view is limited. Search all discovered rooms to focus elsewhere.","legend"));
  }
  function renderFocus(){
    const r=room(focus);$("selected-name").textContent=r?r.name:"Choose a discovered room";$("exits").replaceChildren();
    if(!r){$("marker-form").querySelector("button").disabled=true;return}
    $("marker-form").querySelector("button").disabled=editBusy;
    const outgoing=graph.links.filter(e=>e.from===focus);
    if(!outgoing.length)$("exits").append(el("p","No travelled outgoing directions recorded.","muted"));
    for(const edge of outgoing){
      const b=el("button",edge.direction+" → "+room(edge.to)?.name,"exit");b.type="button";b.addEventListener("click",()=>setFocus(edge.to));$("exits").append(b)
    }
  }
  function renderSearch(){
    const q=$("search").value.trim().toLowerCase(),results=graph?.rooms.filter(r=>r.name.toLowerCase().includes(q))||[];
    $("search-results").replaceChildren();
    for(const r of results.slice(0,50)){
      const button=el("button",r.name,"room-choice");button.type="button";button.setAttribute("aria-pressed",String(focus===r.id));
      button.addEventListener("click",()=>setFocus(r.id));$("search-results").append(button);
    }
    if(!results.length)$("search-results").append(el("p","No discovered rooms match."));
    if(results.length>50)$("search-results").append(el("p","Refine your search to see more rooms.","muted"));
  }
  function renderBookmarks(){
    const box=$("bookmarks");box.replaceChildren();$("saved-count").textContent=bookmarks.length;
    if(!bookmarks.length){box.append(el("p","Save a discovered room or a confirmed route to use it on another device.","muted"));return}
    for(const item of bookmarks){
      const card=el("article",undefined,"saved-item"),body=el("div");
      body.append(el("span",item.kind==="marker"?"Marker":"Route","kind"),el("h3",item.label));
      body.append(el("p",item.kind==="route"?(room(item.room)?.name||"Unavailable")+" → "+(room(item.destination)?.name||"Unavailable"):(room(item.room)?.name||"Unavailable")));
      if(item.note)body.append(el("p",item.note,"muted"));card.append(body);
      const actions=el("div",undefined,"saved-actions"),open=el("button",item.kind==="route"?"Plan route":"Focus room"),remove=el("button","Delete","secondary");open.type=remove.type="button";
      open.disabled=!room(item.room)||(item.kind==="route"&&!room(item.destination));
      open.addEventListener("click",()=>{setFocus(item.room);if(item.kind==="route"){$("route-from").value=String(item.room);$("route-to").value=String(item.destination);showPlan()}});
      remove.disabled=editBusy;remove.addEventListener("click",()=>edit("map-delete",{id:String(item.id)}));actions.append(open,remove);card.append(actions);box.append(card);
    }
  }
  function render(){
    $("workspace").hidden=false;
    $("room-count").textContent=graph.rooms.length;$("link-count").textContent=graph.links.length;
    if(!room(focus))focus=graph.rooms[0]?.id??null;
    for(const id of ["route-from","route-to"]){
      const select=$(id),previous=select.value;select.replaceChildren();
      for(const r of graph.rooms){const option=el("option",r.name);option.value=String(r.id);select.append(option)}
      if(room(Number(previous)))select.value=previous;else if(focus!==null)select.value=String(focus);
    }
    $("plan").disabled=!graph.rooms.length;renderFocus();renderSearch();renderBookmarks();
    if(path!==null)showPlan();else draw();
  }
  async function refresh(){
    if(closed||document.hidden)return;
    if(busy||editBusy){pendingRefresh=true;return}
    busy=true;$("refresh").disabled=true;
    const stamp=epoch;
    try{
      const data=await request("map-data");
      if(stamp!==epoch)return;
      if(!data.ok){clear(statusError(data.status));return}
      if(!core.validGraph(data.graph)||!Array.isArray(data.bookmarks)||data.bookmarks.length>80){clear("Invalid map response. No discoveries shown.");return}
      graph=data.graph;bookmarks=data.bookmarks;
      render();$("status").textContent="Private map updated. Refreshes automatically every minute while this page is visible.";
    }catch{if(stamp===epoch)clear("Your discoveries could not be loaded. Try again.")}
    finally{busy=false;$("refresh").disabled=closed;if(pendingRefresh&&!closed&&!document.hidden){pendingRefresh=false;refresh()}}
  }
  async function edit(action,fields){
    if(!graph||closed)return;
    if(editBusy||busy){$("status").textContent="Please wait for the current map operation.";return}
    editBusy=true;const stamp=epoch;
    try{
      const data=await request(action,fields);
      if(stamp!==epoch)return;
      if(!data.ok){
        if(["link-required","session-changed","sign-in-required","not-current"].includes(data.status))clear(statusError(data.status));
        else $("status").textContent="Could not save the change. Check the name, known route and the 80-item limit.";
        return;
      }
      bookmarks=data.bookmarks;renderBookmarks();draw();$("status").textContent="Saved to your linked website account.";
    }catch{if(stamp===epoch)$("status").textContent="Could not save. Try again."}
    finally{editBusy=false;if(graph){renderFocus();renderBookmarks();$("save-route").disabled=!path?.length}if(pendingRefresh&&!closed&&!document.hidden){pendingRefresh=false;refresh()}}
  }
  $("refresh").addEventListener("click",refresh);$("search").addEventListener("input",renderSearch);
  $("plan").addEventListener("click",showPlan);
  for(const id of ["route-from","route-to"])$(id).addEventListener("change",()=>{path=null;$("directions").replaceChildren();$("route-status").textContent="Find directions for the selected rooms.";$("copy").disabled=$("save-route").disabled=true;draw()});
  $("marker-form").addEventListener("submit",e=>{e.preventDefault();if(room(focus))edit("map-marker",{room:String(focus),label:$("marker-label").value,note:$("marker-note").value})});
  $("route-form").addEventListener("submit",e=>{e.preventDefault();if(path?.length)edit("map-route",{room:$("route-from").value,destination:$("route-to").value,label:$("route-label").value})});
  $("copy").addEventListener("click",async()=>{if(!path?.length)return;try{await navigator.clipboard.writeText(path.map(e=>e.direction).join("\n"));$("route-status").textContent="Copied "+path.length+" known directions."}catch{$("route-status").textContent="Clipboard unavailable. The directions are listed above."}});
  document.addEventListener("visibilitychange",()=>{if(document.hidden){clear("Map hidden while this tab is inactive.");}else if(!closed)refresh()});
  root.addEventListener("pagehide",()=>{clear("Reopen or refresh your private map.");clearInterval(timer)});
  root.addEventListener("pageshow",event=>{if(event.persisted){clear("Checking your website session…");closed=false;refresh();clearInterval(timer);timer=setInterval(refresh,60000)}});
  timer=setInterval(refresh,60000);refresh();
})(typeof globalThis!=="undefined"?globalThis:this,function(){
  "use strict";
  const id=n=>Number.isInteger(n)&&n>=1&&n<=32767;
  const label=(s,max)=>typeof s==="string"&&s.length>0&&s.length<max&&/^[ -~]+$/.test(s);
  const edgeKey=e=>JSON.stringify([e.from,e.to,e.direction]);
  function validGraph(graph){
    if(!graph||!Number.isInteger(graph.revision)||graph.revision<0||graph.revision>0xffffffff||!Array.isArray(graph.rooms)||!Array.isArray(graph.links)||graph.rooms.length>4096||graph.links.length>16000||(!graph.revision&&(graph.rooms.length||graph.links.length)))return false;
    const rooms=new Set(),edges=new Set();
    for(const r of graph.rooms){if(!r||!id(r.id)||rooms.has(r.id)||!label(r.name,80))return false;rooms.add(r.id)}
    for(const e of graph.links){if(!e||!rooms.has(e.from)||!rooms.has(e.to)||e.from===e.to||!label(e.direction,20)||edges.has(edgeKey(e)))return false;edges.add(edgeKey(e))}
    return true;
  }
  function knownRoute(graph,from,to){
    const all=new Set(graph.rooms.map(r=>r.id));if(!all.has(from)||!all.has(to))return null;if(from===to)return [];
    const adj=new Map(),seen=new Set([from]),parents=new Map(),queue=[from];
    for(const e of graph.links){if(!adj.has(e.from))adj.set(e.from,[]);adj.get(e.from).push(e)}
    for(let i=0;i<queue.length;i++)for(const e of adj.get(queue[i])||[]){
      if(seen.has(e.to))continue;seen.add(e.to);parents.set(e.to,e);queue.push(e.to);
      if(e.to===to){const result=[];while(to!==from){const step=parents.get(to);result.push(step);to=step.from}return result.reverse()}
    }
    return null;
  }
  function neighborhood(graph,focus,max=45,depth=2){
    const known=new Set(graph.rooms.map(r=>r.id));if(!known.has(focus))return {nodes:[],links:[],truncated:false};
    const adjacent=new Map();
    for(const e of graph.links){for(const [from,to] of [[e.from,e.to],[e.to,e.from]]){if(!adjacent.has(from))adjacent.set(from,[]);adjacent.get(from).push(to)}}
    const visited=new Set([focus]),nodes=[{id:focus,depth:0}];let truncated=false;
    for(let i=0;i<nodes.length;i++){const n=nodes[i];if(n.depth>=depth)continue;
      for(const to of adjacent.get(n.id)||[]){if(visited.has(to))continue;if(nodes.length>=max){truncated=true;continue}visited.add(to);nodes.push({id:to,depth:n.depth+1})}
    }
    const links=graph.links.filter(e=>visited.has(e.from)&&visited.has(e.to));
    return {nodes,links:links.slice(0,120),truncated:truncated||links.length>120};
  }
  return {validGraph,knownRoute,neighborhood,edgeKey};
});

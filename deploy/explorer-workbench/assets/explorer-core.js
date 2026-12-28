/* HollowDeep Explorer's Workbench, versioned local-only notebook model. */
(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.HDExplorerCore = Object.freeze(api);
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const KEY = 'hollowdeep-explorer-workbench-v1', MAX_BYTES = 240000;
  const LIMITS = Object.freeze({routes:60,steps:80,maps:20,rooms:80,links:160,notes:100,tasks:100,x:10,y:8});
  const KINDS = Object.freeze(['landmark','town','shop','healer','danger','treasure','camp','other']);
  const NOTE_KINDS = Object.freeze(['general','quest','hunting','crafting','gear','travel']);
  const DIRECTIONS = Object.freeze({n:'s',s:'n',e:'w',w:'e',ne:'sw',sw:'ne',nw:'se',se:'nw',u:'d',d:'u',north:'south',south:'north',east:'west',west:'east',northeast:'southwest',southwest:'northeast',northwest:'southeast',southeast:'northwest',up:'down',down:'up'});
  function empty() { return {version:1,routes:[],maps:[],notes:[],tasks:[]}; }
  function fail(message) { throw new Error(message); }
  function record(value, label) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) fail(label+' must be an object.');
    return value;
  }
  function txt(value, max, label, required=false, multi=false) {
    if (typeof value !== 'string') fail(label+' must be text.');
    const cleaned=value.trim();
    if (cleaned.length>max || (required&&!cleaned) || (multi?/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/:/[\x00-\x1f\x7f]/).test(cleaned)) fail(label+' is missing, too long, or contains control characters.');
    return cleaned;
  }
  function id(value) { if(typeof value!=='string'||!/^[a-zA-Z0-9_-]{1,64}$/.test(value)) fail('Invalid record identifier.'); return value; }
  function bool(v) { if(typeof v!=='boolean') fail('Invalid checkbox value.'); return v; }
  function integer(v,min,max,label) { if(!Number.isInteger(v)||v<min||v>max) fail(label+' is out of range.'); return v; }
  function enumeration(v,list,label) { if(!list.includes(v)) fail('Unknown '+label+'.'); return v; }
  function arr(value,max,label,fn) {
    if(!Array.isArray(value)||value.length>max) fail(label+' exceeds its allowed size.');
    const result=value.map((v,i)=>fn(v,i));
    const ids=result.filter(v=>v&&v.id!==undefined).map(v=>v.id);
    if(ids.length!==new Set(ids).size) fail('Duplicate identifiers in '+label+'.');
    return result;
  }
  function validate(value) {
    record(value,'Notebook'); if(value.version!==1) fail('Unsupported notebook format.');
    const data={version:1};
    data.routes=arr(value.routes,LIMITS.routes,'Routes',r=>{
      record(r,'Route');
      const steps=arr(r.steps,LIMITS.steps,'Route steps',s=>{record(s,'Step');return {command:txt(s.command,100,'Step',true),done:bool(s.done)};});
      if(!steps.length)fail('A route needs at least one step.');
      return {id:id(r.id),title:txt(r.title,80,'Route name',true),from:txt(r.from,80,'Start'),to:txt(r.to,80,'Destination'),steps,notes:txt(r.notes,1000,'Route notes',false,true)};
    });
    data.maps=arr(value.maps,LIMITS.maps,'Maps',m=>{
      record(m,'Map');
      const rooms=arr(m.rooms,LIMITS.rooms,'Rooms',r=>{record(r,'Room');return {id:id(r.id),name:txt(r.name,60,'Room name',true),x:integer(r.x,0,LIMITS.x-1,'Column'),y:integer(r.y,0,LIMITS.y-1,'Row'),kind:enumeration(r.kind,KINDS,'room type'),notes:txt(r.notes,650,'Room notes',false,true)};});
      const locations=rooms.map(r=>r.x+','+r.y);
      if(locations.length!==new Set(locations).size)fail('Two rooms occupy the same map cell.');
      const roomIds=new Set(rooms.map(r=>r.id));
      const links=arr(m.links,LIMITS.links,'Map links',l=>{
        record(l,'Link');const from=id(l.from),to=id(l.to);
        if(from===to||!roomIds.has(from)||!roomIds.has(to))fail('A map connection must join two different existing rooms.');
        return {id:id(l.id),from,to,go:txt(l.go,100,'Forward direction',true),back:txt(l.back,100,'Return direction')};
      });
      const directed=new Set();
      for(const l of links){for(const k of [l.from+'|'+l.to+'|'+l.go.toLowerCase(),...(l.back?[l.to+'|'+l.from+'|'+l.back.toLowerCase()]:[])]){if(directed.has(k))fail('Duplicate map connection.');directed.add(k);}}
      return {id:id(m.id),title:txt(m.title,80,'Map name',true),rooms,links};
    });
    data.notes=arr(value.notes,LIMITS.notes,'Field notes',n=>{record(n,'Note');return {id:id(n.id),title:txt(n.title,80,'Note title',true),kind:enumeration(n.kind,NOTE_KINDS,'note category'),body:txt(n.body,1200,'Note',true,true)};});
    data.tasks=arr(value.tasks,LIMITS.tasks,'Checklist',t=>{record(t,'Task');return {id:id(t.id),text:txt(t.text,180,'Checklist item',true),done:bool(t.done)};});
    if(new TextEncoder().encode(JSON.stringify(data)).length>MAX_BYTES)fail('Notebook is too large. Export it, then remove unused records.');
    return data;
  }
  function parseImport(text) {
    if(typeof text!=='string'||new TextEncoder().encode(text).length>MAX_BYTES)fail('Backup is too large.');
    let raw;try{raw=JSON.parse(text);}catch{fail('This file is not a valid JSON backup.');}
    return validate(raw);
  }
  function newId() {
    if(typeof crypto!=='undefined'&&typeof crypto.randomUUID==='function')return crypto.randomUUID();
    if(typeof crypto!=='undefined'&&typeof crypto.getRandomValues==='function')return Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
    fail('This browser cannot generate safe identifiers.');
  }
  function routeSteps(value) {
    if(typeof value!=='string')fail('Enter a list of directions.');
    const steps=value.split(/[\r\n,;]+/).map(x=>x.trim()).filter(Boolean);
    if(!steps.length||steps.length>LIMITS.steps)fail('Enter 1–80 directions, one per line or comma separated.');
    return steps.map(s=>({command:txt(s,100,'Direction',true),done:false}));
  }
  function reverseSteps(steps) {
    const result=[];
    for(const step of [...steps].reverse()){
      const c=step.command.trim().toLowerCase(),parts=c.match(/^(go\s+)?([a-z]+)$/);
      if(!parts||!Object.prototype.hasOwnProperty.call(DIRECTIONS,parts[2]))return null;
      result.push({command:(parts[1]?'go ':'')+DIRECTIONS[parts[2]],done:false});
    }
    return result;
  }
  function shortestPath(map,start,end) {
    const rooms=new Set(map.rooms.map(r=>r.id));if(!rooms.has(start)||!rooms.has(end))return null;
    if(start===end)return [];
    const adjacent=new Map(map.rooms.map(r=>[r.id,[]]));
    for(const link of map.links){adjacent.get(link.from)?.push({to:link.to,command:link.go});if(link.back)adjacent.get(link.to)?.push({to:link.from,command:link.back});}
    const seen=new Set([start]),queue=[{room:start,steps:[]}];
    for(let i=0;i<queue.length;i++){const entry=queue[i];for(const edge of adjacent.get(entry.room)||[]){if(seen.has(edge.to))continue;const steps=[...entry.steps,{command:edge.command,roomId:edge.to}];if(edge.to===end)return steps;seen.add(edge.to);queue.push({room:edge.to,steps});}}
    return null;
  }
  function repairPrice(value,current,max) {
    integer(value,0,2147483647,'Base gold value');integer(max,1,32767,'Maximum condition');integer(current,0,max,'Current condition');
    return current===max?0:Math.max(1,Math.ceil(value*(max-current)/(2*max)));
  }
  function splitGold(value,members) {
    integer(value,0,2147483647,'Gold');integer(members,1,20,'Members');
    return {share:Math.floor(value/members),remainder:value%members};
  }
  function load(storage) {
    try { if(!storage)return {data:empty(),writable:false,message:'Storage unavailable. Changes remain in this tab; export a backup.'};
      const raw=storage.getItem(KEY);if(raw===null)return {data:empty(),writable:true,message:'Saved on this browser.'};
      try{return {data:parseImport(raw),writable:true,message:'Saved on this browser.'};}
      catch{return {data:empty(),writable:false,message:'Existing notebook could not be read. To avoid overwriting it, changes remain in this tab. Export a backup.'};}
    } catch {return {data:empty(),writable:false,message:'Storage unavailable. Changes remain in this tab; export a backup.'};}
  }
  function save(storage,data) {
    const clean=validate(data);
    try { if(!storage)return false; storage.setItem(KEY,JSON.stringify(clean));return true; } catch{return false;}
  }
  return {KEY,MAX_BYTES,LIMITS,KINDS,NOTE_KINDS,empty,validate,parseImport,newId,routeSteps,reverseSteps,shortestPath,repairPrice,splitGold,load,save};
});

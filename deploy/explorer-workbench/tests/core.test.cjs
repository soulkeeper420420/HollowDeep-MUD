const test=require('node:test'),assert=require('node:assert/strict');
const C=require('../assets/explorer-core.js');
const r=(id,x,y)=>({id,name:id,x,y,kind:'landmark',notes:''});
const m={id:'mapping',title:'Field map',rooms:[r('a',0,0),r('b',1,0),r('c',1,1)],links:[{id:'l1',from:'a',to:'b',go:'east',back:'west'},{id:'l2',from:'b',to:'c',go:'go passage',back:''}]};
test('route parsing, progress shape and safe reversal',()=>{
  const steps=C.routeSteps('  north, east;\n go up ');
  assert.deepEqual(steps.map(x=>x.command),['north','east','go up']);
  assert.deepEqual(C.reverseSteps(steps).map(x=>x.command),['go down','west','south']);
  assert.equal(C.reverseSteps(C.routeSteps('north\nacademy')),null);
  assert.throws(()=>C.routeSteps('\n,;'));
  assert.throws(()=>C.routeSteps('x'.repeat(101)));
  assert.throws(()=>C.routeSteps(Array(81).fill('north').join('\n')));
});
test('path planner respects explicit reverse directions and no hidden teleport',()=>{
  assert.deepEqual(C.shortestPath(m,'a','c').map(x=>x.command),['east','go passage']);
  assert.deepEqual(C.shortestPath(m,'b','a').map(x=>x.command),['west']);
  assert.equal(C.shortestPath(m,'c','a'),null);
  assert.equal(C.shortestPath(m,'a','unknown'),null);
  assert.equal(C.shortestPath(m,'unknown','unknown'),null);
  assert.deepEqual(C.shortestPath(m,'a','a'),[]);
  const alt=structuredClone(m);alt.links.push({id:'shortcut',from:'a',to:'c',go:'jump',back:''});
  assert.deepEqual(C.shortestPath(alt,'a','c').map(x=>x.command),['jump']);
});
test('valid versioned notebook roundtrip preserves only approved data fields',()=>{
  const n=C.empty();n.maps.push(m);n.routes.push({id:'route',title:'First steps',from:'a',to:'c',steps:C.routeSteps('east\ngo passage'),notes:'Use the ferry first.'});
  n.notes.push({id:'note',title:'<script>alert(1)</script>',kind:'travel',body:'<img src=x onerror=alert(1)>'});
  n.tasks.push({id:'task',text:'Buy a rod',done:true});n.__proto__={bad:true};
  const cleaned=C.parseImport(JSON.stringify(n));
  assert.equal(cleaned.version,1);assert.equal(cleaned.notes[0].title,'<script>alert(1)</script>');assert.equal(cleaned.bad,undefined);
  assert.deepEqual(C.validate(cleaned),cleaned);
});
test('invalid import rejects duplicate cells, ids, dangling edges, duplicate exits, invalid booleans and oversized payload',()=>{
  assert.throws(()=>C.parseImport('{bad'));
  assert.throws(()=>C.parseImport('x'.repeat(C.MAX_BYTES+1)));
  const bad=C.empty();bad.maps.push(structuredClone(m));bad.maps[0].rooms[1].x=0;assert.throws(()=>C.validate(bad),/same map cell/);
  bad.maps[0]=structuredClone(m);bad.maps[0].links[0].to='missing';assert.throws(()=>C.validate(bad),/existing rooms/);
  bad.maps[0]=structuredClone(m);bad.maps[0].links.push({id:'l3',from:'b',to:'a',go:'west',back:''});assert.throws(()=>C.validate(bad),/Duplicate map/);
  bad.maps[0]=structuredClone(m);bad.maps[0].rooms[1].id='a';assert.throws(()=>C.validate(bad),/Duplicate identifiers/);
  bad.maps=[];bad.tasks=[{id:'t',text:'test',done:'false'}];assert.throws(()=>C.validate(bad),/checkbox/);
});
test('cost and split formulas with bounds',()=>{
  assert.equal(C.repairPrice(200,20,100),80);assert.equal(C.repairPrice(201,20,100),81);assert.equal(C.repairPrice(0,0,1),1);assert.equal(C.repairPrice(100,100,100),0);
  assert.equal(C.repairPrice(2147483647,0,32767),1073741824);
  assert.throws(()=>C.repairPrice(200,101,100));assert.throws(()=>C.repairPrice(-100,1,10));
  assert.deepEqual(C.splitGold(500,3),{share:166,remainder:2});assert.throws(()=>C.splitGold(10,0));
});
test('local storage availability and corruption safeguards',()=>{
  let value=null;const storage={getItem:()=>value,setItem:(k,v)=>{assert.equal(k,C.KEY);value=v;}};
  assert.equal(C.load(storage).writable,true);assert.ok(C.save(storage,C.empty()));assert.deepEqual(C.load(storage).data,C.empty());
  value='bad';assert.equal(C.load(storage).writable,false);assert.equal(value,'bad');assert.equal(C.load(null).writable,false);
  assert.equal(C.save({setItem(){throw new Error('quota');}},C.empty()),false);
});

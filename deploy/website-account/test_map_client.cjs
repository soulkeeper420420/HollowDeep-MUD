const assert=require("node:assert/strict");
const test=require("node:test");
// The repository is ESM, but the map is also a classic browser script.
const {readFileSync}=require("node:fs");
const {join}=require("node:path");
const {runInThisContext}=require("node:vm");
const coreModule={exports:{}};
runInThisContext("(function(module,exports){\n"+readFileSync(join(__dirname,"map.js"),"utf8")+"\n})")(coreModule,coreModule.exports);
const core=coreModule.exports;
const graph={revision:4,rooms:[{id:1,name:"Fountain"},{id:2,name:"Street"},{id:3,name:"Gate"}],links:[{from:1,to:2,direction:"east"},{from:2,to:3,direction:"north"}]};
test("known directions only",()=>{
  assert.equal(core.validGraph(graph),true);
  assert.deepEqual(core.knownRoute(graph,1,3),graph.links);
  assert.equal(core.knownRoute(graph,3,1),null);
  assert.equal(core.knownRoute(graph,1,99),null);
  assert.deepEqual(core.knownRoute(graph,2,2),[]);
});
test("strict graph and bounded nearby view",()=>{
  assert.equal(core.validGraph({...graph,links:[{from:1,to:99,direction:"north"}]}),false);
  assert.equal(core.validGraph({...graph,links:[graph.links[0],graph.links[0]]}),false);
  assert.equal(core.validGraph({...graph,rooms:[...graph.rooms,{id:1,name:"duplicate"}]}),false);
  assert.deepEqual(core.neighborhood(graph,1,2,2).nodes.map(n=>n.id),[1,2]);
  assert.equal(core.neighborhood(graph,1,2,2).truncated,true);
  assert.deepEqual(core.neighborhood(graph,3).links,graph.links);
  assert.equal(core.neighborhood(graph,999).nodes.length,0);
});

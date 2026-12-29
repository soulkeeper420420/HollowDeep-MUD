const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const context={module:{exports:{}}};vm.runInNewContext(fs.readFileSync(path.join(__dirname,'pack-planner.js'),'utf8'),context);
const {integer,total}=context.module.exports;
test('exact planned catalog math',()=>{const r=total([{qty:'2',kind:'food',seconds:360,gold:5,weight:1},{qty:'3',kind:'drink',seconds:540,gold:3,weight:1},{qty:'1',kind:'material',seconds:0,gold:0,weight:2}]);assert.deepEqual(JSON.parse(JSON.stringify(r)),{food:720,drink:1620,weight:7,gold:19});});
test('reject invalid quantities',()=>{for(const input of ['','-1','0.5','1e2','100','<x>','01']){assert.equal(integer(input,99),null);assert.throws(()=>total([{qty:input}]));}assert.equal(integer('99',99),99);assert.equal(integer('0',99),0);});

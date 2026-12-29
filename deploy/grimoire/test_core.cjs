const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const context={module:{exports:{}}};vm.runInNewContext(fs.readFileSync(path.join(__dirname,'spell-planner.js'),'utf8'),context);
const {integer,calculate}=context.module.exports;
const normal=x=>JSON.parse(JSON.stringify(x));
test('mana sum, signed remainder, optional budget',()=>{assert.deepEqual(normal(calculate([{count:'2',mana:'7'},{count:'1',mana:'28'}],'40')),{casts:3,total:42,remaining:-2});assert.deepEqual(normal(calculate([{count:'0',mana:'7'}],'')),{casts:0,total:0,remaining:null});});
test('reject invalid inputs',()=>{for(const v of ['','1e1','-1','2.5','100','01','<s>']){assert.equal(integer(v,99),null);assert.throws(()=>calculate([{count:v,mana:'7'}],'40'));}assert.throws(()=>calculate([{count:'2',mana:'0'}],'40'));assert.throws(()=>calculate([],'32768'));assert.equal(integer('99',99),99);});

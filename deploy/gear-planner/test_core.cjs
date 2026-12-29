'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
// Evaluate the exact classic browser script independent of the repository's module type.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const sandbox={module:{exports:{}}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'gear-planner.js'),'utf8'),sandbox,{filename:'gear-planner.js',timeout:1000});
const {hdGearInteger,hdGearRead,hdGearRows}=sandbox.module.exports;
const ref={protection:'0',adjustment:'0',weight:'5',value:'100',current:'10',maximum:'20',dice:'1',sides:'8',bonus:'0'},candidate={...ref,adjustment:'1',weight:'3',value:'250',current:'15',dice:'2',sides:'6',bonus:'1'};
test('raw weapon and condition differences match native arithmetic',()=>{
 const result=hdGearRows(ref,candidate,'weapon'),map=Object.fromEntries(result.map(r=>[r.label,r]));
 assert.equal(map['Base roll minimum'].delta,2);assert.equal(map['Base roll maximum'].delta,5);
 assert.equal(map['Base roll average'].delta,3.5);assert.equal(map['Condition (%)'].delta,25);
 assert.equal(map['Base value (gold)'].delta,150);
 assert.equal(hdGearRows(candidate,ref,'weapon').at(-1).delta,-3.5);
 assert.equal(hdGearRead({...ref,dice:'0',sides:'0',bonus:'-1'},'weapon').average,-1);
});
test('invalid and extreme inputs remain bounded',()=>{
 for(const v of ['','1e3','1.5','-','Infinity','99999999999999999999','<script>'])assert.equal(hdGearInteger(v,[0,32767]),null);
 assert.equal(hdGearRead({...ref,current:'21'},'weapon'),null);assert.equal(hdGearRead({...ref,maximum:'0'},'weapon'),null);
 assert.equal(hdGearRead({...ref,sides:'0'},'weapon'),null);
 assert.equal(hdGearRead({...ref,value:'2147483648'},'weapon'),null);
 const largest=hdGearRead({...ref,dice:'32767',sides:'32767',bonus:'32767'},'weapon');assert(largest&&Number.isSafeInteger(largest.maxRoll));
});
test('armor ignores dice and does not predict combat stats',()=>{
 const armor=hdGearRows({...ref,dice:'bad'},candidate,'armor');assert.equal(armor.length,7);
 assert.equal(armor.some(r=>/DPS|damage|roll/i.test(r.label)),false);
 assert.equal(hdGearRows(ref,candidate,'other'),null);
});

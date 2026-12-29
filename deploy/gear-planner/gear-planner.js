/* Pure raw-stat calculations; no game access, network, storage or mutations. */
'use strict';
const H_DEFS={protection:[-128,127],adjustment:[-128,127],weight:[0,32767],value:[0,2147483647],current:[0,32767],maximum:[1,32767],dice:[0,32767],sides:[0,32767],bonus:[-32768,32767]};
const H_COMMON=['protection','adjustment','weight','value','current','maximum'];
const H_DICE=['dice','sides','bonus'];
function hdGearInteger(value,[min,max]){
  if(typeof value!=='string'||! /^-?\d{1,10}$/.test(value))return null;
  const n=Number(value);return Number.isSafeInteger(n)&&n>=min&&n<=max?n:null;
}
function hdGearRead(raw,kind){
  if(kind!=='weapon'&&kind!=='armor')return null;
  const fields=kind==='weapon'?H_COMMON.concat(H_DICE):H_COMMON, values={};
  for(const key of fields){const n=hdGearInteger(raw[key],H_DEFS[key]);if(n===null)return null;values[key]=n;}
  if(values.current>values.maximum||(kind==='weapon'&&values.dice>0&&values.sides===0))return null;
  values.percent=Math.floor(values.current*100/values.maximum);
  if(kind==='weapon'){
    values.minimum=values.dice+values.bonus;
    values.maxRoll=values.dice*values.sides+values.bonus;
    values.average=(values.minimum+values.maxRoll)/2;
  }
  return values;
}
function hdGearRows(reference,candidate,kind){
  const a=hdGearRead(reference,kind),b=hdGearRead(candidate,kind);
  if(!a||!b)return null;
  const entries=[['Protection (AC)','protection'],['Modifier','adjustment'],['Weight (lb)','weight'],['Base value (gold)','value'],['Current condition','current'],['Maximum condition','maximum'],['Condition (%)','percent']];
  if(kind==='weapon')entries.push(['Base roll minimum','minimum'],['Base roll maximum','maxRoll'],['Base roll average','average']);
  return entries.map(([label,key])=>({label,reference:a[key],candidate:b[key],delta:b[key]-a[key]}));
}
if(typeof module!=='undefined'&&module.exports)module.exports={hdGearInteger,hdGearRead,hdGearRows};
if(typeof document!=='undefined'){
  const form=document.getElementById('hdgear-form');
  if(form){
    const by=id=>document.getElementById(id),kind=by('gear-kind'),results=by('gear-result'),rows=by('gear-rows'),error=by('gear-error');
    function hide(){results.hidden=true;rows.replaceChildren();error.textContent='';}
    function toggle(){const weapon=kind.value==='weapon';for(const label of form.querySelectorAll('.hdgear-weapon')){label.hidden=!weapon;label.querySelector('input').disabled=!weapon;}hide();}
    function read(prefix){const raw={};for(const key of H_COMMON.concat(H_DICE))raw[key]=by(prefix+'-'+key).value;return raw;}
    function name(prefix){return by(prefix+'-name').value.trim().slice(0,60)||(prefix==='reference'?'Reference item':'Candidate item');}
    function signed(n){return n>0?'+'+n.toLocaleString('en-US'):n.toLocaleString('en-US');}
    by('gear-run').addEventListener('click',()=>{
      hide();
      if(!form.reportValidity()){error.textContent='Enter valid whole numbers in all required fields.';return;}
      const data=hdGearRows(read('reference'),read('candidate'),kind.value);
      if(!data){error.textContent='Current condition must not exceed maximum, and nonzero dice require at least one side.';return;}
      by('gear-comparison-name').textContent=name('candidate')+' compared with '+name('reference')+'.';
      for(const row of data){
        const tr=document.createElement('tr'),th=document.createElement('th');
        th.scope='row';th.textContent=row.label;tr.append(th);
        for(const val of [row.reference.toLocaleString('en-US'),row.candidate.toLocaleString('en-US'),signed(row.delta)]){const td=document.createElement('td');td.textContent=val;tr.append(td);}
        rows.append(tr);
      }
      results.hidden=false;error.textContent='Comparison calculated.';
    });
    by('gear-example').addEventListener('click',()=>{
      kind.value='weapon';toggle();
      const values={reference:{name:'Practice blade',protection:0,adjustment:0,weight:5,value:100,current:10,maximum:20,dice:1,sides:8,bonus:0},candidate:{name:'Trial blade',protection:0,adjustment:1,weight:3,value:250,current:15,maximum:20,dice:2,sides:6,bonus:1}};
      for(const [prefix,item] of Object.entries(values))for(const [key,value] of Object.entries(item))by(prefix+'-'+key).value=String(value);
      by('gear-run').click();
    });
    form.addEventListener('submit',e=>e.preventDefault());
    form.addEventListener('input',hide);
    form.addEventListener('reset',()=>{hide();queueMicrotask(toggle);});
    kind.addEventListener('change',toggle);toggle();
  }
}

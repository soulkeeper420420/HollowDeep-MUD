'use strict';
(function(){
  const integer=(v,max)=>/^(0|[1-9]\d*)$/.test(String(v))&&Number.isSafeInteger(Number(v))&&Number(v)<=max?Number(v):null;
  function calculate(rows,budget){
    const b=budget===''?null:integer(budget,32767);
    if(budget!==''&&b===null)throw Error('Enter a whole mana amount from 0 to 32767.');
    let casts=0,total=0;
    for(const row of rows){
      const c=integer(row.count,99),mp=integer(row.mana,32767);
      if(c===null||mp===null||mp===0)throw Error('Enter whole cast quantities from 0 to 99.');
      casts+=c;total+=c*mp;
    }
    return {casts,total,remaining:b===null?null:b-total};
  }
  if(typeof document==='undefined'){if(typeof module==='object')module.exports={integer,calculate};return;}
  const el=id=>document.getElementById(id),budget=el('spell-budget'),realm=el('spell-realm'),search=el('spell-search');
  const rows=Array.from(document.querySelectorAll('.hdspell tr[data-name]')),quantity=tr=>tr.querySelector('.spell-count'),storageKey='hollowdeep-spell-plan-v1';
  const message=m=>{el('spell-message').textContent=m;};
  function update(){
    try{
      const r=calculate(rows.map(tr=>({count:quantity(tr).value,mana:tr.dataset.mana})),budget.value);
      el('spell-casts').textContent=String(r.casts);el('spell-total').textContent=r.total+' MP';
      el('spell-remaining').textContent=r.remaining===null?'—':(r.remaining<0?'−'+Math.abs(r.remaining):r.remaining)+' MP';
      el('spell-status').textContent=r.remaining!==null&&r.remaining<0?'Planned base costs exceed mana by '+Math.abs(r.remaining)+' MP.':'';
      el('spell-save').disabled=false;return true;
    }catch(e){
      for(const id of ['spell-casts','spell-total','spell-remaining'])el(id).textContent='—';
      el('spell-status').textContent=e.message;el('spell-save').disabled=true;return false;
    }
  }
  function filter(){const q=search.value.trim().toLowerCase();rows.forEach(tr=>tr.hidden=Boolean((realm.value&&realm.value!==tr.dataset.realm)||(q&&!tr.dataset.name.includes(q))));}
  budget.addEventListener('input',update);realm.addEventListener('change',filter);search.addEventListener('input',filter);
  for(const tr of rows)quantity(tr).addEventListener('input',update);
  el('spell-save').addEventListener('click',()=>{if(!update())return;try{localStorage.setItem(storageKey,JSON.stringify({budget:budget.value,spells:Object.fromEntries(rows.map(tr=>[tr.dataset.name,quantity(tr).value]))}));message('Plan saved on this browser.');}catch(e){message('Browser storage unavailable.');}});
  el('spell-load').addEventListener('click',()=>{try{
    const raw=localStorage.getItem(storageKey);if(!raw){message('No saved spell plan.');return;}
    const saved=JSON.parse(raw);
    if(!saved||!saved.spells||typeof saved.spells!=='object'||!(saved.budget===''||integer(saved.budget,32767)!==null)||!rows.every(tr=>integer(saved.spells[tr.dataset.name]??'0',99)!==null))throw Error('Invalid plan.');
    budget.value=saved.budget;rows.forEach(tr=>quantity(tr).value=saved.spells[tr.dataset.name]??'0');update();message('Saved spell plan loaded.');
  }catch(e){message('Cannot load the saved spell plan.');}});
  el('spell-clear').addEventListener('click',()=>{budget.value='';realm.value='';search.value='';rows.forEach(tr=>quantity(tr).value='0');filter();update();try{localStorage.removeItem(storageKey);message('Spell plan cleared.');}catch(e){message('Current plan cleared; browser storage unavailable.');}});
  filter();update();
})();

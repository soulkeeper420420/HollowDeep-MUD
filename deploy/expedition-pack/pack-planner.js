'use strict';
(function(){
  const integer=(v,max)=>/^(0|[1-9][0-9]*)$/.test(String(v))&&Number.isSafeInteger(Number(v))&&Number(v)<=max?Number(v):null;
  function total(rows){
    const result={food:0,drink:0,weight:0,gold:0};
    for(const row of rows){
      const q=integer(row.qty,99);
      if(q===null)throw new Error('Enter whole quantities from 0 to 99.');
      if(row.kind==='food'||row.kind==='drink')result[row.kind]+=q*row.seconds;
      result.weight+=q*row.weight;
      result.gold+=q*row.gold;
    }
    return result;
  }
  if(typeof document==='undefined'){if(typeof module!=='undefined')module.exports={integer,total};return;}
  const byId=id=>document.getElementById(id),rows=Array.from(document.querySelectorAll('.hdpack tr[data-key]'));
  const qty=tr=>tr.querySelector('.pack-qty');
  const key='hollowdeep-expedition-pack-v1',capacity=byId('pack-capacity'),budget=byId('pack-budget');
  const format=s=>Math.floor(s/60)+' min '+String(s%60).padStart(2,'0')+' sec';
  function update(){
    try{
      const r=total(rows.map(tr=>({kind:tr.dataset.kind,seconds:Number(tr.dataset.seconds),weight:Number(tr.dataset.weight),gold:Number(tr.dataset.gold),qty:qty(tr).value})));
      const cap=capacity.value===''?null:integer(capacity.value,100000);
      const gold=budget.value===''?null:integer(budget.value,1000000000);
      if((capacity.value!==''&&cap===null)||(budget.value!==''&&gold===null))throw new Error('Enter valid whole capacity and gold amounts.');
      byId('pack-food').textContent=format(r.food);byId('pack-drink').textContent=format(r.drink);
      byId('pack-weight').textContent=r.weight+' lb';byId('pack-gold').textContent=r.gold+' gold';
      const notes=[];
      if(cap!==null)notes.push(r.weight>cap?'Over carrying capacity by '+(r.weight-cap)+' lb.':(cap-r.weight)+' lb capacity remaining.');
      if(gold!==null)notes.push(r.gold>gold?'Over merchant budget by '+(r.gold-gold)+' gold.':(gold-r.gold)+' gold remaining.');
      byId('pack-limits').textContent=notes.join(' ');byId('pack-save').disabled=false;return true;
    }catch(e){for(const id of ['pack-food','pack-drink','pack-weight','pack-gold'])byId(id).textContent='—';byId('pack-limits').textContent=e.message;byId('pack-save').disabled=true;return false;}
  }
  for(const tr of rows)qty(tr).addEventListener('input',update);
  capacity.addEventListener('input',update);budget.addEventListener('input',update);
  byId('pack-search').addEventListener('input',e=>{const q=e.target.value.trim().toLowerCase();for(const tr of rows)tr.hidden=!tr.textContent.toLowerCase().includes(q);});
  const status=msg=>{byId('pack-status').textContent=msg;};
  byId('pack-save').addEventListener('click',()=>{if(!update())return;try{localStorage.setItem(key,JSON.stringify({items:Object.fromEntries(rows.map(tr=>[tr.dataset.key,qty(tr).value])),capacity:capacity.value,budget:budget.value}));status('Checklist saved on this browser.');}catch(e){status('Browser storage is unavailable.');}});
  byId('pack-load').addEventListener('click',()=>{try{
    const raw=localStorage.getItem(key);if(!raw){status('No saved checklist.');return;}
    const saved=JSON.parse(raw);
    if(!saved||typeof saved.items!=='object'||!saved.items||!rows.every(tr=>integer(saved.items[tr.dataset.key]??'0',99)!==null)||!(saved.capacity===''||integer(saved.capacity,100000)!==null)||!(saved.budget===''||integer(saved.budget,1000000000)!==null))throw new Error('Invalid checklist.');
    rows.forEach(tr=>{qty(tr).value=saved.items[tr.dataset.key]??'0';});capacity.value=saved.capacity;budget.value=saved.budget;update();status('Saved checklist loaded.');
  }catch(e){status('Cannot load the saved checklist.');}});
  byId('pack-reset').addEventListener('click',()=>{rows.forEach(tr=>qty(tr).value='0');capacity.value='';budget.value='';byId('pack-search').value='';rows.forEach(tr=>tr.hidden=false);update();try{localStorage.removeItem(key);status('Checklist cleared.');}catch(e){status('Current checklist cleared; browser storage is unavailable.');}});
  update();
})();

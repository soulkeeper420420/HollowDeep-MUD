const $=id=>document.getElementById(id);
const csrf=document.querySelector('meta[name="workbench-csrf"]').content;
if ($('setup')) {
 const button=$('initialize');
 button.onclick=async()=>{
  const file=$('workbook').files[0];if(!file){$('setup-status').textContent='Choose the XLSX workbook first.';return}
  if(!file.name.toLowerCase().endsWith('.xlsx')||file.size>15000000){$('setup-status').textContent='Choose an XLSX under 15 MB.';return}
  button.disabled=true;$('setup-status').textContent='Validating and importing private workbook…';
  const body=new FormData();body.append('workbook',file);
  try{
   const r=await fetch('?api=initialize',{method:'POST',credentials:'same-origin',headers:{'X-Workbench-CSRF':csrf},body});
   const d=await r.json();if(!r.ok)throw Error(d.error||'Upload failed');location.reload();
  } catch(e){$('setup-status').textContent=e.message;button.disabled=false}
 };
} else {
let sheet, name, revision=0, page=0, changes=new Map(), busy=false;
const pageSize=50;
const status=(s,error=false)=>{$('status').textContent=s;$('status').className=error?'error':''};
function controls(){
 $('revision').textContent='Revision '+revision;
 $('pending').textContent=changes.size+' pending cell edits';
 $('save').disabled=busy||!changes.size;$('discard').disabled=busy||!changes.size;
 $('sheet').disabled=busy;$('export').disabled=busy||!sheet;
}
async function api(action,params={},body){
 const url=new URL(location.href);url.search='';url.searchParams.set('api',action);
 for(const [k,v] of Object.entries(params))url.searchParams.set(k,v);
 const response=await fetch(url,body?{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Workbench-CSRF':csrf},body:JSON.stringify(body)}:{credentials:'same-origin'});
 const d=await response.json();if(!response.ok)throw Error(d.error||'Request failed');return d;
}
function el(tag,text){const t=document.createElement(tag);if(text!==undefined)t.textContent=text;return t}
function key(row,col){return row+':'+col}
function value(row,col){const e=changes.get(key(row.id,col));return e?e.value:row.cells[col]}
function selected(){
 const q=$('search').value.trim().toLowerCase();return sheet.rows.filter(r=>!q||sheet.headers.some((_,c)=>String(value(r,c)??'').toLowerCase().includes(q)));
}
function render(){
 if(!sheet)return; const rows=selected();page=Math.max(0,Math.min(page,Math.max(0,Math.ceil(rows.length/pageSize)-1)));
 const start=page*pageSize; $('page').textContent=rows.length? (start+1)+'–'+Math.min(rows.length,start+pageSize)+' of '+rows.length : 'No matching rows';
 $('prev').disabled=page===0;$('next').disabled=start+pageSize>=rows.length;
 const thead=$('grid').querySelector('thead'),tbody=$('grid').querySelector('tbody');
 const tr=el('tr');tr.append(el('th','Row'));sheet.headers.forEach((h,c)=>{const th=el('th',h);if(sheet.editable[c])th.className='editable';tr.append(th)});thead.replaceChildren(tr);
 tbody.replaceChildren();
 for(const row of rows.slice(start,start+pageSize)){
  const tr=el('tr');tr.append(el('th',String(row.id)));
  sheet.headers.forEach((h,c)=>{
   const td=el('td');const v=value(row,c);
   if(sheet.editable[c]){
    const input=el('textarea'); input.rows=1;input.value=v??'';input.setAttribute('aria-label',h+' row '+row.id);
    input.className='cell';if(changes.has(key(row.id,c)))input.classList.add('changed');
    if(sheet.numeric[c]) input.inputMode='decimal';
    input.addEventListener('input',()=>{
      const raw=input.value;
      if(raw===String(row.cells[c]??'')){changes.delete(key(row.id,c));input.classList.remove('changed')}
      else {changes.set(key(row.id,c),{row:row.id,column:c,value:raw});input.classList.add('changed')}
      controls();
    });td.append(input)
   } else {td.textContent=v??'';td.title=String(v??'')}
   tr.append(td);
  });tbody.append(tr)
 }
 controls();
}
async function loadSheet(n){
 busy=true;controls();
 try{const d=await api('sheet',{name:n});sheet=d.sheet;name=n;revision=d.revision;changes.clear();page=0;$('sheet').value=n;$('search').value='';render();status('Worksheet loaded.')}
 catch(e){status(e.message,true)}finally{busy=false;controls()}
}
async function history(){
 try{const d=await api('history');const h=$('history');h.replaceChildren();const list=el('ul');
 for(const r of d.history){const li=el('li');li.append(el('span','Revision '+r.revision+' — '+(r.time??'Baseline')+' — '+r.note));const b=el('button','Restore');b.disabled=r.revision===revision;b.addEventListener('click',async()=>{
  if(changes.size){status('Save or discard pending edits first.',true);return}
  const note=prompt('Reason for restoring revision '+r.revision+'?');if(!note||!confirm('Create a new revision with the selected historical content?'))return;
  busy=true;controls();try{await api('restore',{}, {revision,target:r.revision,note});await loadSheet(name);await history();status('Restored as a new revision.')}catch(e){status(e.message,true)}finally{busy=false;controls()}
 });li.append(b);list.append(li)}h.append(list)}catch(e){status(e.message,true)}
}
$('sheet').addEventListener('change',async()=>{const n=$('sheet').value;if(changes.size&&!confirm('Discard unsaved edits and switch worksheets?')){$('sheet').value=name;return}await loadSheet(n)});
$('search').addEventListener('input',()=>{page=0;render()});$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};
$('discard').onclick=()=>{if(confirm('Discard all pending cell changes?')){changes.clear();render();status('Pending edits discarded.')}};
$('save').onclick=async()=>{
 const note=$('note').value.trim();if(!note){status('Enter a revision note.',true);$('note').focus();return}
 busy=true;controls();
 try{await api('save',{}, {revision,sheet:name,changes:[...changes.values()],note});$('note').value='';await loadSheet(name);await history();status('Draft revision saved.')}
 catch(e){status(e.message,true)}finally{busy=false;controls()}
};
function csvCell(v){let s=String(v??'');if(typeof v==='string'&&/^[\s]*[=+@-]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'}
$('export').onclick=()=>{if(!sheet)return;const lines=[sheet.headers.map(csvCell).join(','),...sheet.rows.map(r=>sheet.headers.map((_,c)=>csvCell(value(r,c))).join(','))];
 const blob=new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'});const a=el('a');a.href=URL.createObjectURL(blob);a.download=name.replace(/[^a-z0-9_-]/gi,'_')+'-rev-'+revision+(changes.size?'-pending':'')+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
window.addEventListener('beforeunload',e=>{if(changes.size){e.preventDefault();e.returnValue=''}});
try{const d=await api('sheets');for(const [n,count] of Object.entries(d.sheets)){const o=el('option',n+' ('+count+')');o.value=n;$('sheet').append(o)}await loadSheet(d.sheets['Items']?'Items':Object.keys(d.sheets)[0]);await history()}catch(e){status(e.message,true);controls()}

}

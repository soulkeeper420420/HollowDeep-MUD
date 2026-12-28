// Native discovery export reader. Only feed pages from the currently
// authenticated connection, requested with an unpredictable challenge.
const MAX_ROOMS=4096,MAX_LINKS=16000,MAX_PAGE=24;
const key=/^[a-f0-9]{32}$/;
const uint=s=>/^(0|[1-9]\d{0,9})$/.test(s)&&Number(s)<=0xffffffff?Number(s):null;
const id=s=>{const n=uint(s);return n&&n<=32767?n:null};
function label(s,max){
  if(typeof s!=='string'||!s.length||s.length%2||s.length>=max*2||!/^[0-9a-f]+$/.test(s))throw Error('Invalid label');
  let out='';for(let i=0;i<s.length;i+=2){const c=parseInt(s.slice(i,i+2),16);if(c<32||c>=127)throw Error('Invalid label');out+=String.fromCharCode(c)}
  return out;
}
export function accountMapChallenge(cryptoProvider=globalThis.crypto){
  return Array.from(cryptoProvider.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
}
export function parseAccountMapPage(text,challenge){
  if(typeof text!=='string'||text.length>8192||!key.test(challenge))throw Error('Invalid page');
  const lines=text.replace(/\r\n|\n\r/g,'\n').trimEnd().split('\n');
  const header=lines.shift()?.split(' '),footer=lines.pop()?.split(' ');
  if(header?.length!==9||header[0]!=='HDEXP1'||header[1]!==challenge||header[2]!=='BEGIN'||
      footer?.length!==4||footer[0]!=='HDEXP1'||footer[1]!==challenge||footer[2]!=='END')throw Error('Unexpected reply');
  const [revision,cursor,end,rooms,links,current]=header.slice(3).map(uint);
  if([revision,cursor,end,rooms,links,current].includes(null)||rooms>MAX_ROOMS||links>MAX_LINKS||current>32767||
      end!==uint(footer[3])||end<cursor||end-cursor>MAX_PAGE||end>rooms+links||lines.length!==end-cursor||
      (end===cursor&&end!==rooms+links)||(!revision&&(rooms||links)))throw Error('Invalid page bounds');
  const rows=lines.map((line,i)=>{
    const fields=line.split(' '),isRoom=cursor+i<rooms;
    if(isRoom&&fields.length===3&&fields[0]==='R'&&id(fields[1]))return {id:id(fields[1]),name:label(fields[2],80)};
    if(!isRoom&&fields.length===4&&fields[0]==='L'&&id(fields[1])&&id(fields[2])&&fields[1]!==fields[2])return {from:id(fields[1]),to:id(fields[2]),direction:label(fields[3],20)};
    throw Error('Invalid graph row');
  });
  return {revision,cursor,end,rooms,links,current:current||null,rows};
}
// Never merge data from localStorage or another character. Discard the
// entire assembly on disconnect, character change, or graph revision change.
export function createAccountMapAssembly(character){
  if(typeof character!=='string'||!/^[A-Za-z]{3,19}$/.test(character))throw Error('Invalid account');
  let base=null,records=[],cursor=0,closed=false;
  return {
    add(page){
      if(closed||page.cursor!==cursor)throw Error('Unexpected cursor');
      if(!base)base=page;
      else if(page.revision!==base.revision||page.rooms!==base.rooms||page.links!==base.links||
        page.current!==base.current){closed=true;throw Error('Graph changed; refresh')}
      records.push(...page.rows);cursor=page.end;
      if(cursor!==base.rooms+base.links)return null;
      const rooms=records.slice(0,base.rooms),links=records.slice(base.rooms),indexes=new Map();
      for(const [i,room] of rooms.entries()){if(indexes.has(room.id))throw Error('Duplicate room');indexes.set(room.id,i)}
      if(base.current!==null&&!indexes.has(base.current))throw Error('Unknown position');
      const edges=new Set();
      const resolved=links.map(link=>{
        if(!indexes.has(link.from)||!indexes.has(link.to))throw Error('Undiscovered endpoint');
        const edge=JSON.stringify([link.from,link.to,link.direction]);
        if(edges.has(edge))throw Error('Duplicate route');edges.add(edge);
        return {from:indexes.get(link.from),to:indexes.get(link.to),direction:link.direction};
      });
      closed=true;
      return {character:character.toLowerCase(),current:base.current===null?null:indexes.get(base.current),
        rooms:rooms.map(room=>({name:room.name,signature:room.id.toString(16).padStart(16,'0')})),
        links:resolved,exits:[],source:'account',revision:base.revision};
    },
    next(){return closed?null:{cursor,revision:base?.revision??0}},
    close(){closed=true;records=[];base=null}
  };
}
// Shortest known directed walking route; never infer reverse exits.
export function knownRoute(map,from,to){
  if(!map?.rooms[from]||!map.rooms[to])return null;
  if(from===to)return [];
  const byFrom=new Map(),visited=new Set([from]),found=new Map(),queue=[from];
  for(const link of map.links){const list=byFrom.get(link.from)??[];list.push(link);byFrom.set(link.from,list)}
  for(const at of queue)for(const link of byFrom.get(at)??[]){
    if(visited.has(link.to))continue;
    visited.add(link.to);found.set(link.to,link);queue.push(link.to);
    if(link.to===to){const result=[];for(let n=to;n!==from;){const next=found.get(n);result.push(next);n=next.from}return result.reverse()}
  }
  return null;
}

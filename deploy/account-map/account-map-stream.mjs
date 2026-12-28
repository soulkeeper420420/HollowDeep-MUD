import {parseAccountMapPage,accountMapChallenge,createAccountMapAssembly} from './account-map-client.mjs';
const MAX_FRAME=8192;
function prefixTail(s,prefix){
  for(let n=Math.min(s.length,prefix.length-1);n>0;n--)if(s.endsWith(prefix.slice(0,n)))return n;
  return 0;
}
// Preserve gameplay output; remove only the requested native response.
// A response can start immediately after a prompt and span arbitrary
// network chunks. On malformed/oversized frames fail closed, never put map
// rows into the terminal or transcript.
export function createAccountMapFramer(){
  const retired=new Set();
  let active=null,buffer='',frameNonce=null,overflow=false,possibleTrailingCR=false;
  const prefix=n=>'HDEXP1 '+n+' BEGIN ';
  return {
    expect(challenge){
      // Bound memory on a socket with repeated missing responses. Never
      // forget an outstanding nonce and accidentally reveal its late rows.
      if(active||retired.size>=128||retired.has(challenge)||!/^[a-f0-9]{32}$/.test(challenge))return false;
      active=challenge;return true;
    },
    cancel(){if(active){retired.add(active);active=null}},
    busy(){return active!==null},
    receive(chunk){
      if(typeof chunk!=='string')return {text:'',page:null,error:false};
      let text='',page=null,error=false;
      // Mordor emits LF-CR. If the final CR of a consumed frame is a
      // separate transport chunk, consume only that optional delimiter.
      if(possibleTrailingCR&&chunk.length){if(chunk.startsWith('\r'))chunk=chunk.slice(1);possibleTrailingCR=false}
      buffer+=chunk;
      while(buffer){
        if(!frameNonce){
          let first=-1,nonce=null,keep=0;
          for(const n of active?[active,...retired]:retired){
            const marker=prefix(n),at=buffer.indexOf(marker);
            if(at>=0&&(first<0||at<first)){first=at;nonce=n}
            keep=Math.max(keep,prefixTail(buffer,marker));
          }
          if(first<0){text+=buffer.slice(0,buffer.length-keep);buffer=buffer.slice(buffer.length-keep);break}
          text+=buffer.slice(0,first);buffer=buffer.slice(first);frameNonce=nonce;overflow=false;
        }
        const footer=new RegExp('(?:\\r\\n|\\n\\r?)HDEXP1 '+frameNonce+' END [0-9]{1,10}(?:\\r\\n|\\n\\r?)');
        const end=footer.exec(buffer);
        // A cancelled frame may have ended early. A new known header
        // cannot occur in a valid hexadecimal record, so recover without
        // rendering the abandoned bytes or swallowing the new snapshot.
        if(frameNonce!==active&&active){
          const next=buffer.indexOf(prefix(active),1);
          if(next>=0&&(!end||next<end.index)){retired.delete(frameNonce);buffer=buffer.slice(next);frameNonce=null;overflow=false;continue}
        }
        if(!end){
          if(buffer.length>MAX_FRAME){overflow=true;buffer=buffer.slice(-128);if(frameNonce===active)error=true}
          break;
        }
        const stop=end.index+end[0].length,frame=buffer.slice(0,stop),nonce=frameNonce;
        buffer=buffer.slice(stop);frameNonce=null;possibleTrailingCR=!buffer&&frame.endsWith('\n');
        if(nonce===active){
          active=null;
          if(overflow||frame.length>MAX_FRAME)error=true;
          else try{page=parseAccountMapPage(frame,nonce)}catch{error=true}
        }else retired.delete(nonce);
        overflow=false;
      }
      return {text,page,error};
    },
  };
}
// One controller per native socket; caller must close it before changing
// authenticated identity. No password, browser storage or account lookup.
export function createAccountMapSync({send,onMap,onStatus,canSend,challenge=accountMapChallenge,timeoutMs=8000}){
  const framer=createAccountMapFramer();
  let assembly=null,character=null,closed=false,timer=null,deadline=null,dirty=false,retries=0;
  function clear(){clearTimeout(timer);clearTimeout(deadline);timer=null;deadline=null}
  function fail(){
    clear();assembly?.close();assembly=null;framer.cancel();
    onStatus('unavailable');
    if(!closed&&character&&retries<2){retries++;timer=setTimeout(start,1000)}
  }
  function requestNext(){
    if(closed||!assembly)return;
    if(!canSend()){timer=setTimeout(requestNext,500);return}
    if(framer.busy())return;
    const next=assembly.next();
    if(!next)return;
    const nonce=challenge();
    if(!framer.expect(nonce)){fail();return}
    deadline=setTimeout(fail,timeoutMs);
    try{send('exploration export '+nonce+' '+next.cursor+' '+next.revision)}
    catch{fail()}
  }
  function start(){
    if(closed||!character||assembly||framer.busy())return;
    if(!canSend()){timer=setTimeout(start,500);return}
    dirty=false;assembly=createAccountMapAssembly(character);onStatus('syncing');requestNext();
  }
  return {
    discovery(name){
      if(closed||typeof name!=='string'||!/^[A-Za-z]{3,19}$/.test(name))return;
      const who=name.toLowerCase();
      if(character&&who!==character)this.reset();
      character=who;dirty=true;
      if(!assembly&&!framer.busy()){clearTimeout(timer);timer=setTimeout(start,1000)}
    },
    refresh(){if(closed)return;if(character){dirty=true;retries=0;if(!assembly&&!framer.busy()){clearTimeout(timer);start()}}},
    receive(chunk){
      const received=framer.receive(chunk);
      if(received.error){fail();return received.text}
      if(received.page&&assembly&&!closed){
        clearTimeout(deadline);deadline=null;
        try{
          const map=assembly.add(received.page);
          if(map){
            assembly=null;retries=0;onMap(map);onStatus('synced');
            if(dirty){clearTimeout(timer);timer=setTimeout(start,1000)}
          }else timer=setTimeout(requestNext,150);
        }catch{fail()}
      }
      return received.text;
    },
    reset(){
      clear();dirty=false;retries=0;assembly?.close();assembly=null;character=null;framer.cancel();onMap(null);onStatus('idle');
    },
    close(){closed=true;this.reset()},
  };
}

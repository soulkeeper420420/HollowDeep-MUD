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
  let active=null,buffer='',inFrame=false,overflow=false,cancelled=false;
  return {
    expect(challenge){
      if(active||!/^[a-f0-9]{32}$/.test(challenge))return false;
      active=challenge;buffer='';inFrame=false;overflow=false;cancelled=false;return true;
    },
    cancel(){if(active)cancelled=true},
    busy(){return active!==null},
    receive(chunk){
      if(typeof chunk!=='string')return {text:'',page:null,error:false};
      if(!active)return {text:chunk,page:null,error:false};
      const prefix='HDEXP1 '+active+' BEGIN ';
      const footer=new RegExp('\\nHDEXP1 '+active+' END [0-9]{1,10}\\r?\\n');
      let text='';
      buffer+=chunk;
      if(!inFrame){
        const start=buffer.indexOf(prefix);
        if(start<0){
          const keep=prefixTail(buffer,prefix);
          text=buffer.slice(0,buffer.length-keep);buffer=buffer.slice(buffer.length-keep);
          return {text,page:null,error:false};
        }
        text=buffer.slice(0,start);buffer=buffer.slice(start);inFrame=true;
      }
      const end=footer.exec(buffer);
      if(!end){
        if(buffer.length>MAX_FRAME){overflow=true;buffer=buffer.slice(-128)}
        return {text,page:null,error:overflow};
      }
      const stop=end.index+end[0].length;
      const frame=buffer.slice(0,stop);text+=buffer.slice(stop);
      const nonce=active,drop=cancelled,invalid=overflow||frame.length>MAX_FRAME;
      active=null;buffer='';inFrame=false;overflow=false;cancelled=false;
      if(drop)return {text,page:null,error:false};
      if(invalid)return {text,page:null,error:true};
      try{return {text,page:parseAccountMapPage(frame,nonce),error:false}}
      catch{return {text,page:null,error:true}}
    },
  };
}
// One controller per native socket; caller must close it before changing
// authenticated identity. No password, browser storage or account lookup.
export function createAccountMapSync({send,onMap,onStatus,canSend,challenge=accountMapChallenge}){
  const framer=createAccountMapFramer();
  let assembly=null,character=null,closed=false,timer=null,deadline=null,dirty=false;
  function clear(){clearTimeout(timer);clearTimeout(deadline);timer=null;deadline=null}
  function fail(){
    clear();assembly?.close();assembly=null;framer.cancel();
    onStatus('unavailable');
  }
  function requestNext(){
    if(closed||!assembly)return;
    if(!canSend()){timer=setTimeout(requestNext,500);return}
    if(framer.busy())return;
    const next=assembly.next();
    if(!next)return;
    const nonce=challenge();
    if(!framer.expect(nonce)){fail();return}
    deadline=setTimeout(fail,8000);
    try{send('exploration export '+nonce+' '+next.cursor+' '+next.revision)}
    catch{fail()}
  }
  function start(){
    if(closed||!character||!canSend()||assembly||framer.busy())return;
    dirty=false;assembly=createAccountMapAssembly(character);onStatus('syncing');requestNext();
  }
  return {
    discovery(name){
      if(closed||typeof name!=='string'||!/^[A-Za-z]{3,19}$/.test(name))return;
      const who=name.toLowerCase();
      if(character&&who!==character){this.reset();if(framer.busy())return}
      character=who;dirty=true;
      if(!assembly&&!framer.busy()){clearTimeout(timer);timer=setTimeout(start,1000)}
    },
    refresh(){if(closed)return;if(character){dirty=true;if(!assembly&&!framer.busy())start()}},
    receive(chunk){
      const received=framer.receive(chunk);
      if(received.error){fail();return received.text}
      if(received.page&&assembly&&!closed){
        clearTimeout(deadline);deadline=null;
        try{
          const map=assembly.add(received.page);
          if(map){
            assembly=null;onMap(map);onStatus('synced');
            if(dirty){clearTimeout(timer);timer=setTimeout(start,1000)}
          }else timer=setTimeout(requestNext,150);
        }catch{fail()}
      }
      return received.text;
    },
    reset(){
      clear();dirty=false;assembly?.close();assembly=null;character=null;framer.cancel();onMap(null);onStatus('idle');
    },
    close(){closed=true;this.reset()},
  };
}

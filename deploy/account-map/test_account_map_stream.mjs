import assert from 'node:assert/strict';
import {createAccountMapFramer,createAccountMapSync} from './account-map-stream.mjs';
const nonce='1'.repeat(32);
const frame=`HDEXP1 ${nonce} BEGIN 1 0 1 1 0 2\nR 2 466f756e7461696e\nHDEXP1 ${nonce} END 1\n`;
for(let split=0;split<=frame.length;split++){
  const framer=createAccountMapFramer();assert.equal(framer.expect(nonce),true);
  const a=framer.receive('HP 22/22: '+frame.slice(0,split));
  const b=framer.receive(frame.slice(split)+'Normal output\n');
  assert.equal(a.text+b.text,'HP 22/22: Normal output\n');
  assert.equal((a.page??b.page).rows[0].name,'Fountain');
  assert.equal(framer.busy(),false);
}
const framer=createAccountMapFramer();assert.equal(framer.expect(nonce),true);
const wrong='HDEXP1 '+'2'.repeat(32)+' BEGIN 0 0 0 0 0 0\n';assert.equal(framer.receive(wrong).text,wrong);
framer.cancel();const canceled=framer.receive(frame);assert.equal(canceled.page,null);assert.equal(canceled.text,'');
assert.equal(framer.expect(nonce),true);
const invalid=framer.receive(frame.replace('R 2','R 3'));assert.equal(invalid.text,'');assert.equal(invalid.page.rows[0].id,3); // graph validation is assembly's responsibility
assert.equal(framer.expect(nonce),true);assert.equal(framer.receive(frame.replace('466f756e7461696e','00')).error,true);
assert.equal(framer.expect(nonce),true);const oversized=framer.receive(`HDEXP1 ${nonce} BEGIN `+'x'.repeat(9000));assert.equal(oversized.text,'');assert.equal(oversized.error,true);
assert.equal(framer.receive(`\nHDEXP1 ${nonce} END 1\nReal message`).text,'Real message');
let commands=[],maps=[],statuses=[];
const sync=createAccountMapSync({send:command=>commands.push(command),onMap:map=>maps.push(map),onStatus:s=>statuses.push(s),canSend:()=>true,challenge:()=>nonce});
sync.discovery('Smokehero');sync.refresh();assert.deepEqual(commands,[`exploration export ${nonce} 0 0`]);
assert.equal(sync.receive('Prompt '+frame),'Prompt ');
assert.equal(maps.at(-1).character,'smokehero');assert.equal(maps.at(-1).rooms[0].name,'Fountain');
sync.reset();assert.equal(maps.at(-1),null);
sync.discovery('Otherhero');sync.refresh();sync.close();assert.equal(maps.at(-1),null);
assert.equal(sync.receive(frame),'');assert.equal(maps.at(-1),null);
console.log('ACCOUNT_MAP_STREAM_OK all frame splits, cancellation, overflow and account reset');

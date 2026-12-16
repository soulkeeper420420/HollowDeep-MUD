import test from 'node:test';
import assert from 'node:assert/strict';
import {availableActions,fieldsFor,prepareCommand} from './staff-tools.mjs';

test('planning catalog separates native role capabilities',()=>{
    const ids=role=>availableActions(role).map(action=>action.id);
    assert.ok(ids('mod').includes('mute'));
    assert.ok(ids('mod').includes('gamelog'));
    assert.ok(ids('implementor').includes('gamelog'));
    assert.ok(ids('implementor').includes('audit'));
    assert.ok(ids('implementor').includes('assign'));
    assert.ok(!ids('implementor').includes('grant'));
    assert.ok(!ids('implementor').includes('roomcreate'));
    assert.ok(!ids('implementor').includes('bring'));
    assert.ok(!ids('mod').includes('grant'));
    assert.ok(!ids('mod').includes('roomcreate'));
    assert.ok(ids('admin').includes('grant'));
    assert.ok(ids('admin').includes('assign'));
    assert.deepEqual(ids('admin'),ids('owner'));
    assert.ok(ids('owner').includes('assign'));
    assert.deepEqual(ids('player'),[]);
    assert.deepEqual(ids('__proto__'),[]);
    const first=availableActions('owner');
    first[0].words='changed';
    assert.equal(prepareCommand('owner','whoami'),'hstaff whoami');
});
test('moderation drafts preserve syntax and reject malformed input',()=>{
    assert.equal(prepareCommand('mod','review',{name:'Aria'}),'hmoderate review Aria');
    assert.equal(prepareCommand('mod','mute',{name:'Aria',minutes:'010'}),'hmoderate mute Aria 10');
    assert.equal(prepareCommand('mod','announce',{message:'Welcome to HollowDeep!'}),'hmoderate announce Welcome to HollowDeep!');
    assert.equal(prepareCommand('mod','logfilter',{filter:'deaths',count:'30'}),'log deaths 30');
    for (const name of ['A','Bad Name','Aria\nhstaff grant Aria owner','../../bad','1Aria'])
        assert.throws(()=>prepareCommand('mod','mute',{name,minutes:'10'}));
    for (const minutes of ['0','1441','1.5','1e2','-1','10\nkick Aria'])
        assert.throws(()=>prepareCommand('mod','mute',{name:'Aria',minutes}));
    assert.throws(()=>prepareCommand('mod','announce',{message:'one\ntwo'}));
    assert.throws(()=>prepareCommand('mod','announce',{message:'a'.repeat(181)}));
    assert.throws(()=>prepareCommand('mod','logfilter',{filter:'all',count:'10'}));
    assert.equal(prepareCommand('implementor','gamelog',{count:'10'}),'log 10');
    assert.equal(prepareCommand('implementor','audit'),'hstaff audit');
});
test('reward limits follow role, with bounded whole numbers',()=>{
    for (const [role,multiplier,minutes] of [['mod',5,60],['implementor',5,60],['admin',20,1440],['owner',20,1440]]) {
        assert.equal(prepareCommand(role,'eventstart',{reward:'both',multiplier:String(multiplier),minutes:String(minutes)}),
                     'hbonus start both '+multiplier+' '+minutes);
        assert.throws(()=>prepareCommand(role,'eventstart',{reward:'both',multiplier:String(multiplier+1),minutes:'1'}));
        assert.throws(()=>prepareCommand(role,'eventstart',{reward:'both',multiplier:'1',minutes:String(minutes+1)}));
    }
});
test('admin and owner drafts respect role and room boundaries',()=>{
    assert.deepEqual(fieldsFor('admin','grant')[1].choices,['mod','implementor','admin']);
    assert.equal(prepareCommand('admin','grant',{name:'Aria',role:'mod'}),'hstaff grant Aria mod');
    assert.throws(()=>prepareCommand('admin','grant',{name:'Aria',role:'owner'}));
    assert.throws(()=>prepareCommand('mod','revoke',{name:'Aria'}));
    assert.equal(prepareCommand('owner','grant',{name:'Aria',role:'admin'}),'hstaff grant Aria admin');
    assert.equal(prepareCommand('owner','assign',{name:'Aria',start:'8950',count:'50'}),'hbuild assign Aria 8950 50');
    assert.throws(()=>prepareCommand('owner','assign',{name:'Aria',start:'8951',count:'50'}));
    assert.equal(prepareCommand('admin','assign',{name:'Aria',start:'8950',count:'50'}),'hbuild assign Aria 8950 50');
    assert.equal(prepareCommand('implementor','assign',{name:'Aria',start:'8950',count:'50'}),'hbuild assign Aria 8950 50');
    assert.throws(()=>prepareCommand('mod','assign',{name:'Aria',start:'8950',count:'50'}));
    assert.throws(()=>prepareCommand('implementor','grant',{name:'Aria',role:'admin'}));
    assert.equal(prepareCommand('admin','grant',{name:'Aria',role:'admin'}),'hstaff grant Aria admin');
    assert.equal(prepareCommand('admin','roomlink',{direction:'north',room:'8999'}),'hbuild link north 8999');
    assert.throws(()=>prepareCommand('admin','goto',{room:'9000'}));
    assert.throws(()=>prepareCommand('admin','roomlink',{direction:'arbitrary',room:'20'}));
});

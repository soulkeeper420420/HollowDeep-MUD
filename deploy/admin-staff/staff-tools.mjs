// Staff command preparation only. No network requests or game execution.
// Planning role is not authentication: the native server is authoritative.
const roles = Object.freeze({mod:1, implementor:1, admin:2, owner:3});
const directions = ['north','south','east','west','northeast','northwest','southeast','southwest','up','down'];
const field = (key,label,kind,options={}) => ({key,label,kind,...options});
const character = field('name','Saved character name','name');
const room = field('room','Room ID','int',{min:2,max:8999});
const actions = [
    {id:'whoami',group:'Staff overview',label:'Check my role',rank:1,words:'hstaff whoami'},
    {id:'roster',group:'Staff overview',label:'Staff roster',rank:1,words:'hstaff list'},
    {id:'permissions',group:'Staff overview',label:'My allowed DM commands',rank:1,words:'dmcommands'},
    {id:'staffchat',group:'Staff overview',label:'Send staff-clan message',rank:1,words:'staffclan say',fields:[field('message','Message','text',{max:160})],note:'Online staff only. The native server checks your mute and role.'},
    {id:'review',group:'Moderation',label:'Review moderation history',rank:1,words:'hmoderate review',fields:[character],note:'Works for saved offline characters as well. Native hierarchy applies.'},
    {id:'mute',group:'Moderation',label:'Timed chat mute',rank:1,words:'hmoderate mute',fields:[character,field('minutes','Minutes','int',{min:1,max:1440,initial:10})],note:'Target must be online and saved. The mute persists after reconnect; it does not ban the player.'},
    {id:'unmute',group:'Moderation',label:'Remove chat mute',rank:1,words:'hmoderate unmute',fields:[character]},
    {id:'kick',group:'Moderation',label:'Disconnect character',rank:1,words:'hmoderate kick',fields:[character],note:'Normal native disconnect/save, not deletion or a ban. Target must be online and saved.'},
    {id:'announce',group:'Moderation',label:'Realm announcement',rank:1,words:'hmoderate announce',fields:[field('message','Announcement','text',{max:180})]},
    {id:'eventstatus',group:'Events',label:'Current reward events',rank:1,words:'hbonus status'},
    {id:'eventstart',group:'Events',label:'Start XP/gold event',rank:1,words:'hbonus start',fields:[field('reward','Reward','select',{choices:['xp','gold','both'],initial:'both'}),field('multiplier','Multiplier','int',{min:1,limit:'multiplier',initial:2}),field('minutes','Minutes','int',{min:1,limit:'duration',initial:20})],note:'One event does not stack with another. Native limits and event owner rank apply.'},
    {id:'eventstop',group:'Events',label:'Stop reward events',rank:1,words:'hbonus stop',note:'Only the native event creator’s rank or higher may stop it.'},
    {id:'gamelog',group:'Moderation',label:'Recent game log',rank:1,words:'log',fields:[field('count','Entries','int',{min:1,max:30,initial:10})]},
    {id:'logfilter',group:'Moderation',label:'Review sessions or deaths',rank:1,words:'log',fields:[field('filter','Event type','select',{choices:['sessions','deaths']}),field('count','Entries','int',{min:1,max:30,initial:10})]},
    {id:'audit',group:'Administration',label:'Recent staff audit',rank:1,allow:['implementor','admin','owner'],words:'hstaff audit'},
    {id:'auditname',group:'Administration',label:'Audit a character',rank:1,allow:['implementor','admin','owner'],words:'hstaff audit',fields:[character]},
    {id:'grant',group:'Administration',label:'Assign staff role',rank:2,words:'hstaff grant',fields:[character,field('role','Role','select',{choices:['mod','implementor','admin','owner'],roleChoices:true})],note:'Saved character required. Admins can appoint Admins and manage lower roles; only Owners can appoint Owners or change existing Admin/Owner roles. Founder/self changes are refused.'},
    {id:'revoke',group:'Administration',label:'Revoke staff role',rank:2,words:'hstaff revoke',fields:[character],note:'Room assignments are separate. An Admin, Owner or Implementor may also need to unassign building ranges.'},
    {id:'ranges',group:'Building',label:'My assigned rooms',rank:1,allow:['implementor','admin','owner'],words:'hbuild mine'},
    {id:'roominfo',group:'Building',label:'Inspect current room',rank:2,words:'hbuild info'},
    {id:'goto',group:'Building',label:'Teleport to room',rank:2,words:'hdm goto',fields:[room],note:'Combat and possession restrictions apply.'},
    {id:'restore',group:'Building',label:'Restore my HP and MP',rank:2,words:'hdm restore'},
    {id:'roomcreate',group:'Building',label:'Create vacant room',rank:2,words:'hbuild create',fields:[room],note:'Admin/Owner full-world building in the updated native policy. Native engine rejects overwrites.'},
    {id:'roomname',group:'Building',label:'Rename current room',rank:2,words:'hbuild name',fields:[field('name','New room name','text',{max:79})]},
    {id:'roomdescription',group:'Building',label:'Describe current room',rank:2,words:'hbuild describe',fields:[field('message','Description','text',{max:180})]},
    {id:'roomlink',group:'Building',label:'Link one-way exit',rank:2,words:'hbuild link',fields:[field('direction','Direction','select',{choices:directions}),room],note:'Return exits are independent. Verify native builder authority and both endpoints.'},
    {id:'allranges',group:'Advanced staff',label:'All builder assignments',rank:1,allow:['implementor','admin','owner'],words:'hbuild ranges'},
    {id:'assign',group:'Advanced staff',label:'Assign builder range',rank:1,allow:['implementor','admin','owner'],words:'hbuild assign',fields:[character,field('start','First room','int',{min:2,max:8999}),field('count','Room count','int',{min:1,max:500,initial:50})],note:'Does not create or erase rooms or grant a staff role. Confirm the proposed range is appropriate before running.'},
    {id:'unassign',group:'Advanced staff',label:'Remove builder assignments',rank:1,allow:['implementor','admin','owner'],words:'hbuild unassign',fields:[character]},
    {id:'bring',group:'Advanced staff',label:'Bring online character',rank:2,words:'hdm bring',fields:[character],note:'Lower-role characters only. Combat and possession restrictions apply.'},
    {id:'restoreother',group:'Advanced staff',label:'Restore character HP and MP',rank:2,words:'hdm restore',fields:[character],note:'Lower-role characters only. Existing maximum stats are unchanged.'},
];
export function availableActions(role) {
    if (!Object.hasOwn(roles,role)) return [];
    return actions.filter(action=>action.rank<=roles[role] && (!action.allow || action.allow.includes(role))).map(action=>structuredClone(action));
}
export function fieldsFor(role,actionId) {
    const action=availableActions(role).find(a=>a.id===actionId);
    if (!action) throw new Error('Choose a command for the selected planning role.');
    const rank=roles[role];
    return (action.fields||[]).map(f=>{
        if (f.limit==='multiplier') f.max=rank===1?5:20;
        if (f.limit==='duration') f.max=rank===1?60:1440;
        if (f.roleChoices && rank===2) f.choices=['mod','implementor','admin'];
        return f;
    });
}
export function prepareCommand(role,actionId,values={}) {
    const action=availableActions(role).find(a=>a.id===actionId);
    if (!action) throw new Error('This command is outside the selected planning role.');
    const args=[];
    for (const f of fieldsFor(role,actionId)) {
        const raw=values[f.key];
        if (typeof raw!=='string') throw new Error('Enter '+f.label+'.');
        const value=raw.trim();
        if (f.kind==='name') {
            if (!/^[A-Za-z]{3,19}$/.test(value)) throw new Error('Character names require 3–19 letters.');
        } else if (f.kind==='int') {
            if (!/^[0-9]{1,5}$/.test(value)||Number(value)<f.min||Number(value)>f.max)
                throw new Error(f.label+' must be '+f.min+'–'+f.max+'.');
        } else if (f.kind==='select') {
            if (!f.choices.includes(value)) throw new Error('Choose a valid '+f.label.toLowerCase()+'.');
        } else if (f.kind==='text') {
            if (!value||value.length>f.max||!/^[ -~]+$/.test(value))
                throw new Error(f.label+' requires 1–'+f.max+' printable ASCII characters.');
        } else throw new Error('Unsupported field.');
        args.push(f.kind==='int'?String(Number(value)):value);
    }
    if (actionId==='assign' && Number(args[1])+Number(args[2])-1>8999)
        throw new Error('The room range must end at or before 8999.');
    return [action.words,...args].join(' ');
}

function init() {
    const role=document.getElementById('planning-role'), action=document.getElementById('action');
    const fields=document.getElementById('fields'), note=document.getElementById('action-note');
    const output=document.getElementById('command-output'), status=document.getElementById('status');
    const copy=document.getElementById('copy-command'), prepare=document.getElementById('prepare-command');
    if (!role||!action||!fields||!note||!output||!status||!copy||!prepare) return;
    const clear=()=>{output.value='';copy.disabled=true;status.textContent='';};
    function renderFields() {
        clear();
        fields.replaceChildren();
        const selected=availableActions(role.value).find(a=>a.id===action.value);
        if (!selected) return;
        note.textContent=selected.note||'The game checks the actual signed-in character and command permissions.';
        for (const f of fieldsFor(role.value,action.value)) {
            const label=document.createElement('label');
            const title=document.createElement('span');
            title.textContent=f.label;
            label.append(title);
            const input=document.createElement(f.kind==='select'?'select':'input');
            input.dataset.field=f.key;
            if (f.kind==='select') {
                for (const choice of f.choices) {
                    const option=document.createElement('option');
                    option.value=choice; option.textContent=choice; input.append(option);
                }
            } else {
                input.type=f.kind==='int'?'number':'text';
                input.autocomplete='off';
                if (f.kind==='int') {input.min=f.min; input.max=f.max; input.step=1;}
                else input.maxLength=f.kind==='name'?19:f.max;
            }
            if (f.initial!==undefined) input.value=String(f.initial);
            input.addEventListener('input',clear);
            input.addEventListener('change',clear);
            label.append(input);fields.append(label);
        }
    }
    function renderActions() {
        action.replaceChildren();
        const groups=new Map();
        for (const a of availableActions(role.value)) {
            if (!groups.has(a.group)) {
                const group=document.createElement('optgroup');
                group.label=a.group; groups.set(a.group,group);action.append(group);
            }
            const option=document.createElement('option');option.value=a.id;option.textContent=a.label;
            groups.get(a.group).append(option);
        }
        renderFields();
    }
    role.addEventListener('change',renderActions); action.addEventListener('change',renderFields);
    prepare.addEventListener('click',()=>{
        clear();
        const values=Object.fromEntries(Array.from(fields.querySelectorAll('[data-field]'),f=>[f.dataset.field,f.value]));
        try {
            output.value=prepareCommand(role.value,action.value,values);
            copy.disabled=false;status.textContent='Prepared only. Review the command before pasting into your authenticated MUD session.';
        } catch (error) { status.textContent=error.message; }
    });
    copy.addEventListener('click',async()=>{
        if (!output.value) return;
        const value=output.value;
        try {
            await navigator.clipboard.writeText(value);
            if (output.value===value) status.textContent='Copied. Nothing has been sent to the game.';
        } catch {
            if (output.value===value) {output.focus();output.select();status.textContent='Select and copy the command manually.';}
        }
    });
    renderActions();prepare.disabled=false;
}
if (typeof document!=='undefined') init();

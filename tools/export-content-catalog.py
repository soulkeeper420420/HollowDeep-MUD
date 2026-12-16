#!/usr/bin/env python3
"""Export editable game-design data from the reviewed repository, not the live realm."""
import ast, collections, hashlib, io, json, re, struct, tarfile, sys
from pathlib import Path
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter
ROOT=Path(__file__).resolve().parents[1]
REV=sys.argv[1]
OUT=Path(sys.argv[2])
OUT.mkdir(exist_ok=True,parents=True)
SRC='https://github.com/soulkeeper420420/HollowDeep-MUD/blob/'+REV+'/'
KIT='private/workshop-files/hollowdeep-server-kit.tar.gz'
STOCK='Stock archive'; CUSTOM='Committed definition'; GENERATED='Generated loot'; OPTIONAL='Optional city plan'
TYPES='Sharp weapon,Thrust weapon,Blunt weapon,Pole weapon,Missile weapon,Armor,Potion,Scroll,Wand,Container,Money,Key,Light source,Misc'.split(',')
WEAR={0:'None',1:'Body',2:'Arms',3:'Legs',4:'Neck',5:'Neck 2',6:'Hands',7:'Head',8:'Feet',**{i:'Finger '+str(i-8) for i in range(9,17)},17:'Held',18:'Shield',19:'Face',20:'Wield'}
REALMS={0:'None',1:'Earth',2:'Wind',3:'Fire',4:'Water'}
I=['Catalog key','Native ID','Item name','Type','Wear slot','Rarity','Gold value','Weight','Armor bonus','Adjustment','Dice count','Dice sides','Dice bonus','Damage min','Damage max','Damage avg','Max uses','Current uses','Magic power','Magic realm','Special code','Quest number','Keyword','Key 2','Key 3','Description','Flags hex','Origin','Acquisition / notes','Source URL','Edit status','Edit notes']
M=['Catalog key','Native ID','Monster name','Level','HP','MP','AC','THAC0','XP','Gold','Dice count','Dice sides','Dice bonus','Damage min','Damage max','Damage avg','Pack max','Strength','Dexterity','Constitution','Intelligence','Piety','Class code','Race code','Alignment','Behavior','Spawn kind','Keyword','Description','Flags hex','Known spells (IDs)','Carry slot 1 raw','Carry slots 2-10','Special code','Quest number','Origin','Location / notes','Source URL','Edit status','Edit notes']
S=['Catalog key','Spell ID','Spell name','Realm','Category','MP cost','Dice count','Dice sides','Dice bonus','Damage min','Damage max','Damage avg','Duration sec','Class / target','Effect / help','Acquisition / notes','Origin','Source URL','Edit status','Edit notes']
P=['Entity','Native ID','Name','Room ID','Room name','Placement','Slot count','Respawn seconds','Traffic','Origin','Source URL']
D=['Monster ID','Monster name','Item key / native ID','Item name','Rarity','Drop chance','Notes','Origin','Source URL']
items=[];mobs=[];spells=[];placements=[];drops=[]
def txt(b):return re.sub(r'[^\x20-\x7e]',' ',b.split(b'\0',1)[0].decode('latin1')).strip()
def get(b,fmt,p):return struct.unpack_from('<'+fmt,b,p)[0]
def flag(b,n):return isinstance(n,int) and 0<=n<len(b)*8 and bool(b[n//8]&(1<<(n%8)))
def file(p):return (ROOT/p).read_text(encoding='utf-8')
def literal(p,name):
    for node in ast.parse(file(p)).body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in node.targets):return ast.literal_eval(node.value)
    raise ValueError(f'Missing {p}:{name}')
with tarfile.open(ROOT/KIT,'r:gz') as outer:
    raw=outer.extractfile('hollowdeep-server-kit/Mordor_3.00.tar.gz').read()
assert hashlib.sha256(raw).hexdigest()=='05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0'
with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as tar:
    members={m.name:m for m in tar.getmembers() if m.isfile()}
    read=lambda p:tar.extractfile(members[p]).read()
    defs={k:int(v) for k,v in re.findall(r'^#define\s+(\w+)\s+(\d+)\b',read('src_3.00/mtype.h').decode('latin1'),re.M)}
    for path in sorted(members):
        match=re.fullmatch(r'objmon/([om])([0-9]{2})',path)
        if not match or int(match[2])>=10:continue
        monster=match[1]=='m';width=1184 if monster else 352;data=read(path)
        assert len(data)%width==0
        for j in range(len(data)//width):
            b=data[j*width:(j+1)*width];name=txt(b[:80]);n=int(match[2])*100+j
            if not re.search('[A-Za-z]',name):continue
            i=lambda p:get(b,'b',p);h=lambda p:get(b,'h',p);l=lambda p:get(b,'i',p)
            if monster:
                behavior=', '.join(k for k in ['MAGGRE','MMOBIL','MFOLLO','MMAGIC','MPERMT','MNRGLD','MTRADE','MNOPRE'] if flag(b[412:420],defs.get(k)))
                carry=[h(438+2*k) for k in range(10)]
                mobs.append(dict(zip(M,[f'M-{n:04d}',n,name,i(318),h(332),h(336),i(340),i(341),l(344),l(348),h(352),h(354),h(356),None,None,None,i(322),i(326),i(327),i(328),i(329),i(330),i(320),i(321),h(324),behavior,'See placements',txt(b[255:275]),txt(b[80:160]),b[412:420].hex(),', '.join(str(k) for k in range(128) if flag(b[396:412],k)),carry[0],', '.join(map(str,carry[1:])),h(358),i(436),STOCK,'Raw stock template; not a live snapshot',SRC+KIT+'#'+path,'Review',''])))
            else:
                typ=i(306)
                items.append(dict(zip(I,[f'I-{n:04d}',n,name,TYPES[typ] if 0<=typ<len(TYPES) else f'Code {typ}',WEAR.get(i(319),f'Code {i(319)}'),'Unclassified',l(300),h(304),i(318),i(307),h(312),h(314),h(316),None,None,None,h(308),h(310),i(320),REALMS.get(i(321),f'Code {i(321)}'),h(322),i(332),txt(b[160:180]),txt(b[180:200]),txt(b[200:220]),txt(b[80:160]),b[324:332].hex(),STOCK,'See placements and carry references',SRC+KIT+'#'+path,'Review',''])))
    assert (len(items),len(mobs))==(775,747),(len(items),len(mobs))
    mi={x['Native ID']:x['Monster name'] for x in mobs};ii={x['Native ID']:x['Item name'] for x in items}
    for path in sorted(members):
        if not re.fullmatch(r'rooms/r\d{5}',path):continue
        b=read(path);n=int(path[-5:])
        if len(b)<480 or get(b,'h',0)!=n:continue
        name=txt(b[2:82]);traffic=get(b,'B',212)
        for k,count in collections.Counter(get(b,'h',192+2*k) for k in range(10)).items():
            if k>0:placements.append(['Monster',k,mi.get(k,'Unresolved'),n,name,'Wandering',count,None,traffic,STOCK,SRC+KIT+'#'+path])
        for kind,offset,index in [('Monster',216,mi),('Item',336,ii)]:
            for slot in range(10):
                pos=offset+slot*12;k=get(b,'h',pos+8)
                if k>0:placements.append([kind,k,index.get(k,'Unresolved'),n,name,'Permanent',1,get(b,'i',pos),traffic,STOCK,SRC+KIT+'#'+path])
    for m in mobs:
        for k,count in collections.Counter(map(int,m['Carry slots 2-10'].split(', '))).items():
            if k>0:drops.append([m['Native ID'],m['Monster name'],k,ii.get(k,'Unresolved'),'Unclassified',None,f'{count} raw carry slot(s); may be shop/script data, not a probability',STOCK,m['Source URL']])
    g=read('src_3.00/global.c').decode('latin1');registry=g.split('} spllist[] = {',1)[1].split('};',1)[0];attack=g.split('struct osp_t ospell[] = {',1)[1].split('};',1)[0]
    off={defs[sym]:(realm,int(mp),int(nd),int(sd),int(pd)) for sym,realm,mp,nd,sd,pd in re.findall(r'\{\s*(\w+),\s*(\w+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*\d+\s*\}',attack) if sym in defs}
    magic='\n'.join(read(p).decode('latin1') for p in members if re.fullmatch(r'src_3.00/magic\d+\.c',p))
    for name,sym,handler in re.findall(r'\{\s*"([^"]+)",\s*(\w+),\s*(\w+)\s*\}',registry):
        if sym not in defs:continue
        n=defs[sym];page='help/spell.'+str(n);helptext=read(page).decode('latin1').replace('\r','').strip() if page in members else 'No stock spell help page in archive.'
        helptext=re.sub(r'[^\x09\x0a\x20-\x7e]',' ',helptext)[:3500];realm,mp,nd,sd,pd=off.get(n,(None,None,None,None,None))
        if mp is None:
            fun=re.search(r'(?m)^(?:int\s+)?'+re.escape(handler)+r'\s*\([^;]*?\)\s*[^{}]*\{',magic)
            if fun:
                start=fun.end();depth=1;end=start
                while end<len(magic) and depth:
                    depth+=(magic[end]=='{')-(magic[end]=='}');end+=1
                costs=set(map(int,re.findall(r'->mpcur\s*-=\s*(\d+)\s*;',magic[start:end-1])))
                if len(costs)==1:mp=costs.pop()
        spells.append(dict(zip(S,[f'S-{n:03d}',n,name,realm.title() if realm else 'Not specified','Damage' if n in off else 'Utility / support',mp,nd,sd,pd,None,None,None,None,handler,helptext,'See stock spell help',STOCK,SRC+KIT+'#'+page,'Review',''])))
def add_m(n,m,room,loc,interval,traffic,origin,path):
    lev=m['level'];perm=m['permanent']
    data=dict(zip(M,[f'M-{n:04d}',n,m['name'],lev,m['hp'],0,m['armor'],m['thaco'],m['xp'],m['gold'],m['dice'],m['sides'],0,None,None,None,m.get('pack',1),9+lev//2,9+lev//2,9+lev//2,8,8,0,0,0,'Non-aggressive; fixed gold','Permanent' if perm else 'Wandering',m['keyword'],m.get('description',''),None,'',0,'0, 0, 0, 0, 0, 0, 0, 0, 0',0,0,origin,f'{room}: {loc}',SRC+path,'Review','']))
    mobs.append(data);placements.append(['Monster',n,m['name'],room,loc,data['Spawn kind'],1 if perm else 10,interval if perm else None,traffic,origin,SRC+path]);return data
planpath='content/oceancrest-beginner-hunts.json';plan=json.loads(file(planpath));trail={}
for n,m in enumerate(plan['monsters'],801):
    r=next(r for r in plan['rooms'] if m['key'] in r['wandering']+r['permanent']);trail[m['key']]=add_m(n,m,r['id'],r['name'],r['permanent_respawn_seconds'],35,CUSTOM,planpath)
outpath='deploy/outskirts.py';routes=literal(outpath,'ROUTES');stats=literal(outpath,'STATS');outskirts=[];n=901;room=8950
def tune(name,key,lev,pack,perm,cap=True):
    hp,xp,gold,dice,sides=stats[lev-1]
    if perm:hp,xp,gold=(min(200,hp*3//2),min(500,xp*7//4),gold*2) if cap else (hp*3//2,xp*7//4,gold*2)
    return dict(name=name,keyword=key,level=lev,hp=hp,xp=xp,gold=gold,dice=dice,sides=sides,armor=102-2*lev-3*perm,thaco=20-lev//2-perm,permanent=perm,pack=1 if perm else pack)
for direction,district,rooms in routes:
    for loc,lev,name,key,pack,boss,scene in rooms:
        for perm in range(1+bool(boss)):
            m=tune(boss if perm else name,boss.lower() if perm else key,lev,pack,perm);data=add_m(n,m,room,loc,300+lev*20,65 if pack==1 else 55,CUSTOM,outpath);outskirts.append((district,data));n+=1
        room+=1
assert n==930 and room==8971
streetpath='deploy/oceancrest_streets.py';n=930
for room,loc,lev,name,key,pack,boss in literal(streetpath,'STREETS'):
    for perm in range(1+bool(boss)):
        m=tune(boss if perm else name,boss.lower().split()[-1] if perm else key,lev,pack,perm,False);add_m(n,m,room,loc,300+lev*20,42 if pack>1 else 48,OPTIONAL,streetpath);n+=1
assert n==949
def loot(key,r,grade,path,targets,prob,note):
    name,keyword,slot,typ,sides,plus,ac=r;typemap={'ARMOR':'Armor','SHARP':'Sharp weapon','THRUST':'Thrust weapon','BLUNT':'Blunt weapon','POLE':'Pole weapon','MISSILE':'Missile weapon'}
    levels=[x['Level'] for x in targets];dur=80+10*levels[0] if levels and len(set(levels))==1 else None
    items.append(dict(zip(I,[key,None,name,typemap[typ],slot.title(),grade,0,3 if sides else 1,ac,0,1 if sides else 0,sides,plus,None,None,None,dur,dur,0,'None',0,0,keyword,grade.lower(),'oceancrest','Generated gear; base stats before affixes',None,GENERATED,'Durability 80 + 10 x monster level. '+note,SRC+path,'Review',''])))
    for m in targets:drops.append([m['Native ID'],m['Monster name'],key,name,grade,prob,note,GENERATED,SRC+path])
coastpath='deploy/oceancrest_loot.inc';coast=file(coastpath)
def cgear(name):
    t=coast.split(name+'[] = {',1)[1].split('};',1)[0]
    return [(a,b,c,d,int(e),int(f),int(g)) for a,b,c,d,e,f,g in re.findall(r'\{"([^"]+)",\s*"([^"]+)",\s*(\w+),\s*(\w+),\s*(\d+),\s*(\d+),\s*(\d+)\}',t)]
for j,r in enumerate(cgear('coast_common'),1):loot(f'OC-T{j:02}',r,'Trail',coastpath,[trail[f'wander-{j}']],.20,'Original trail roll; source definition')
for j,r in enumerate(cgear('coast_rare')):loot(f'OC-R{j+1:02}',r,'Rare',coastpath,[trail[f'wander-{2*j+1}'],trail[f'wander-{2*j+2}']],.05,'Original trail roll; source definition')
for j,r in enumerate(cgear('coast_named'),1):loot(f'OC-S{j:02}',r,'Signature',coastpath,[trail[f'permanent-{2*j}']],1,'Original source guarantees named drop; check current private tuning')
gearpath='deploy/outskirts_book_hooks.py';bosses=[m for _,m in outskirts if m['Spawn kind']=='Permanent'];wander=[(d,m) for d,m in outskirts if m['Spawn kind']=='Wandering']
for j,r in enumerate(literal(gearpath,'TRAIL'),1):loot(f'OUT-T{j:02}',r,'Trail',gearpath,[m for _,m in wander if m['Level']==j],.20,'Single equipment roll')
for j,(d,r) in enumerate(zip(literal(gearpath,'DISTRICTS'),literal(gearpath,'RARE')),1):loot(f'OUT-R{j:02}',r,'Rare',gearpath,[m for district,m in wander if district==d],.05,'Single equipment roll')
for j,(m,r) in enumerate(zip(bosses,literal(gearpath,'SIGNATURE')),1):loot(f'OUT-S{j:02}',r,'Signature',gearpath,[m],.02,'Single equipment roll; low unique chance')
huntpath='deploy/oceancrest_hunts.inc';prizepath='deploy/hunt_hooks.py';prizes=re.findall(r'\{"([^"]+)",\s*"([^"]+)",\s*(\w+),\s*(\w+),\s*(\d+),\s*(\d+),\s*(\d+)\}',file(prizepath).split('hunt_prizes[] = {',1)[1].split('};',1)[0])
for j,(lev,name,alias,move) in enumerate([(3,'Shalehide','shalehide','AC improves by 3 at half HP'),(6,'Foamcoil','foamcoil','Heals 1/8 max HP at half HP'),(9,'Galehowl','galehowl','Damage bonus +1 at half HP')],1):
    base=trail[f'wander-{lev}'];m=base.copy();m.update({'Catalog key':f'HUNT-{j}','Native ID':None,'Monster name':name,'Keyword':alias,'Behavior':move,'Spawn kind':'Promoted wandering','Origin':'Generated encounter','Location / notes':f"5% promotion of {base['Monster name']}; {base['Location / notes']}",'Source URL':SRC+huntpath,'Description':''});mobs.append(m)
    a,b,c,d,e,f,g=prizes[j-1];loot(f'HUNT-S{j}',(a,b,c,d,int(e),int(f),int(g)),'Signature',prizepath,[m],1,'Guaranteed on eligible promoted kill; promotion itself 5%')
elemental='deploy/stage-elemental-mastery.py';el=literal(elemental,'SPELLS');bosses_el=[x[5] for x in el]
def spell(n,name,realm,category,mp,nd,sd,pd,duration,target,effect,path,acquisition):
    spells.append(dict(zip(S,[f'S-{n:03d}',n,name,realm,category,mp,nd,sd,pd,None,None,None,duration,target,effect,acquisition,CUSTOM,SRC+path,'Review',''])))
    items.append(dict(zip(I,[f'SCROLL-{n:03d}',None,name+' scroll','Scroll','None','Rare',None,None,None,None,None,None,None,None,None,None,None,None,n+1,realm,None,None,'scroll',None,None,'Generated spell-learning scroll; name and other native fields may vary',None,GENERATED,acquisition,SRC+path,'Review',''])))
for n,(name,sym,realm,room,mid,boss,loc) in enumerate(el,56):spell(n,name,realm.title(),'Damage',32,4,6,36,None,'Target','4d6+36 before proficiency/resistance',elemental,f'Rare scroll: {boss}, room {room} ({loc})')
wards='deploy/stage-wards.py'
for n,(name,cost,dur,boss,roll,effect) in enumerate(literal(wards,'SPELLS'),60):
    if name=='mirror-images':effect='Five images absorb one ordinary monster melee hit each (stage-mirror5.py). Verify current targeting.'
    spell(n,name,'Not specified','Ward / support',cost,None,None,None,dur,'Check native spell help',effect,wards,'Rare scroll: '+bosses_el[boss])
spell(66,'room-heal','Not specified','Healing',30,None,None,None,None,'Cleric; same-room party','Restore up to 40 HP per injured party member','deploy/room-heal.inc','Rare cleric scroll: '+bosses_el[2])
for path,start in [('deploy/stage-voidrealm.py',67),('deploy/stage-void2.py',70),('deploy/stage-voidwards.py',74)]:
    for n,(name,cost,boss,effect) in enumerate(literal(path,'SPELLS'),start):
        match=re.search(r'(\d+)d(\d+)\s*\+\s*(\d+)',effect);nd,sd,pd=map(int,match.groups()) if match else (None,None,None);dur=120 if name=='resist-void' else 60 if name in ('mana-shield','shadowcloak') else None
        spell(n,name,'Void','Damage' if match else 'Ward / utility',cost,nd,sd,pd,dur,'Monster target' if start<74 else 'Self',effect,path,'Rare scroll: '+bosses_el[boss])
data=dict(items=items,monsters=mobs,spells=spells,placements=placements,drops=drops,revision=REV)
assert len({x['Catalog key'] for x in items})==len(items)
assert len({x['Catalog key'] for x in mobs})==len(mobs)
assert len({x['Spell ID'] for x in spells})==len(spells)
(OUT/'catalog-data.json').write_text(json.dumps(data,ensure_ascii=False))
# Format a self-contained editable workbook; data and source links remain in cells.
wb=Workbook();ov=wb.active;ov.title='Start Here';NAVY='172B43';TEAL='147D83';GREEN='187452';BLUE='1D4ED8';GRAY='617083';cache={}
def header(ws,title,subtitle,n):
    ws.sheet_view.showGridLines=False;ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=min(n,10));ws.cell(1,1,title);ws['A1'].font=Font(size=21,bold=True,color='FFFFFF');ws['A1'].fill=PatternFill('solid',fgColor=NAVY);ws.row_dimensions[1].height=34
    ws.merge_cells(start_row=2,start_column=1,end_row=2,end_column=min(n,10));ws['A2']=subtitle;ws['A2'].font=Font(size=11,color=GRAY);ws['A2'].alignment=Alignment(wrap_text=True,vertical='center');ws.row_dimensions[2].height=32
def table(name,heads,rows,draft=False):
    ws=wb.create_sheet(name);header(ws,name.upper(),'Blue = proposed input; green = source value. Blank = unknown or not applicable. No automatic import.',len(heads));ws.append([]);ws.append(heads)
    for ix,rec in enumerate(rows,5):
        vals=[rec.get(h) for h in heads] if isinstance(rec,dict) else rec;ws.append(vals)
        for j,v in enumerate(vals,1):
            c=ws.cell(ix,j);c.font=Font(name='Calibri',size=11,color=BLUE if draft or heads[j-1] in ('Edit status','Edit notes') else GREEN);c.alignment=Alignment(vertical='top',wrap_text=heads[j-1] in ('Description','Effect / help','Acquisition / notes','Location / notes','Notes','Edit notes'))
            if isinstance(v,str) and v.startswith('='):c.data_type='s'
            if heads[j-1]=='Drop chance':c.number_format='0.0%'
        if 'Damage min' in heads:
            idx={h:heads.index(h)+1 for h in ('Dice count','Dice sides','Dice bonus','Damage min','Damage max','Damage avg')};nd,sd,pd=(get_column_letter(idx[h])+str(ix) for h in ('Dice count','Dice sides','Dice bonus'));a,b,c=(ws.cell(ix,idx[h]) for h in ('Damage min','Damage max','Damage avg'))
            isitem=name in ('Items','New Items');guard=f'OR({nd}<=0,{sd}<=0'+(f',ISNUMBER(SEARCH("weapon",{get_column_letter(heads.index("Type")+1)}{ix}))=FALSE' if isitem else '')+')'
            a.value=f'=IF({guard},"",{nd}+{pd})';b.value=f'=IF({guard},"",{nd}*{sd}+{pd})';c.value=f'=IF({guard},"",{nd}*({sd}+1)/2+{pd})';c.number_format='0.0'
            nums=[vals[idx[h]-1] for h in ('Dice count','Dice sides','Dice bonus')];valid=all(isinstance(v,(int,float)) for v in nums[:2]) and nums[0]>0 and nums[1]>0 and (not isitem or 'weapon' in str(vals[heads.index('Type')]))
            nv,sv,pv=(v or 0 for v in nums)
            for cell,v in zip((a,b,c),(nv+pv,nv*sv+pv,nv*(sv+1)/2+pv)):cell.font=Font(size=11,color='000000');cache[(name,cell.coordinate)]=v if valid else ''
    t=Table(displayName=re.sub(r'[^A-Za-z0-9]','',name)+'Table',ref=f'A4:{get_column_letter(len(heads))}{max(5,4+len(rows))}');t.tableStyleInfo=TableStyleInfo(name='TableStyleMedium2',showRowStripes=True);ws.add_table(t);ws.freeze_panes='D5' if 'Catalog key' in heads else 'A5';ws.row_dimensions[4].height=32;ws.sheet_properties.tabColor=BLUE if draft else TEAL
    for j,h in enumerate(heads,1):
        width=45 if h in ('Description','Effect / help','Acquisition / notes','Location / notes','Notes','Edit notes','Source URL') else 29 if h in ('Item name','Monster name','Spell name','Room name','Name') else 23 if h in ('Origin','Behavior','Class / target','Known spells (IDs)','Carry slots 2-10','Type','Catalog key','Wear slot','Rarity','Placement','Spawn kind','Edit status') else 14
        ws.column_dimensions[get_column_letter(j)].width=width;ws.cell(4,j).alignment=Alignment(wrap_text=True,vertical='center')
    for h,choices in [('Rarity',['Unclassified','Common','Trail','Rare','Signature','Unique','Legendary','Other']),('Type',TYPES),('Edit status',['Review','Unchanged','Edit','New','Retire','Approved']),('Spawn kind',['Wandering','Permanent','Promoted wandering','See placements']),('Realm',['Earth','Wind','Fire','Water','Void','Not specified'])]:
        if h in heads:
            v=DataValidation(type='list',formula1='"'+','.join(choices)+'"',allow_blank=True);v.showErrorMessage=True;ws.add_data_validation(v);col=get_column_letter(heads.index(h)+1);v.add(f'{col}5:{col}5000')
for name,heads,key in [('Items',I,'items'),('Monsters',M,'monsters'),('Spells',S,'spells'),('Room Placements',P,'placements'),('Drop Rules',D,'drops')]:table(name,heads,data[key])
for name,heads in [('New Items',I),('New Monsters',M),('New Spells',S)]:table(name,heads,[{'Edit status':'New'} for _ in range(25)],True)
header(ov,'HOLLOWDEEP  /  CONTENT WORKBENCH','Editable source-based game-design catalog; not a live-server export',6)
for col,width in zip('ABCDEF',[31,21,36,25,20,20]):ov.column_dimensions[col].width=width
ov.append([]);ov.append(['CATALOG','SOURCE ROWS','EDITING GUIDE'])
for ix,(name,key) in enumerate([('Items','items'),('Monsters','monsters'),('Spells','spells'),('Room Placements','placements'),('Drop Rules','drops')],5):
    ov.cell(ix,1,name).hyperlink=f"#'{name}'!A1";ov.cell(ix,1).font=Font(bold=True,color=TEAL);ov.cell(ix,2,len(data[key])).font=Font(size=16,bold=True,color=GREEN);ov.row_dimensions[ix].height=27
notes=[('Scope','775 stock items and 747 stock monsters plus committed Oceancrest and spell definitions. Private live edits, inventory instances, other generated rewards, shop stock and artifacts may differ or be absent.'),('Workflow','Filter catalogs. Mark proposed edits in Edit status and Edit notes. Add drafts on New Items / New Monsters / New Spells. Copy approved rows into the master table. No automatic server import.'),('Native ID','Do not reuse native IDs without a complete live reference scan. Generated gear and scrolls have catalog keys, not fixed native IDs.'),('Combat math','Base dice min = count + bonus; max = count x sides + bonus; avg = count x (sides + 1)/2 + bonus. Actual combat modifiers are excluded.'),('Armor / uses','Lower monster AC is stronger. Item armor bonus is separate. Max uses may mean durability or charges.'),('Loot','Native carry slots are raw references, not verified chances. Slot 1 may encode fleeing. Original trail and hunter signatures differ from Outskirts 2% signatures. Affix odds are separate: Trail 25%, Rare/Signature 100% in the committed rarity hook.'),('Rarity','Unclassified is not the same as Common. Blank fields mean not confirmed or not applicable.'),('Source revision',REV),('Safety','No player saves, passwords, live inventories or credentials were read. This workbook does not deploy changes. Review IDs, balance and references in staging.')]
for ix,(title,note) in enumerate(notes,12):
    ov.cell(ix,1,title).font=Font(bold=True,color=NAVY);ov.merge_cells(start_row=ix,start_column=2,end_row=ix,end_column=6);c=ov.cell(ix,2,note);c.alignment=Alignment(wrap_text=True,vertical='center');c.font=Font(size=11,color='AD5B15' if title in ('Scope','Safety','Rarity') else GRAY);ov.row_dimensions[ix].height=49
ov.freeze_panes='A5';ov.sheet_properties.tabColor=NAVY
table('Field Guide',['Sheet','Field','Notes'],[('Items','Type, wear slot, magic power','Native object fields; spell scroll magic power may encode spell ID + 1, not universal item level.'),('Monsters','AC, THAC0, HP, MP, XP, gold','Raw native template values. Pack max 0 is an original raw value.'),('Spells','MP cost and effect','Only known fixed costs populated; blank = not verified. Read effect text for proficiency, duration and targeting.'),('Drop Rules','Drop chance','Blank means no confirmed probability; raw native carry may be merchant/script data.'),('Room Placements','Room references','Saved stock headers and source-defined custom placement; not live loaded rooms.'),('All','Edit status','Review / Unchanged / Edit / New / Retire / Approved. Add reason in Edit notes.')])
xlsx=OUT/'HollowDeep_Content_Workbench.xlsx';wb.save(xlsx)
# Preserve formula caches so the exported workbook is readable before Excel recalculates.
import zipfile
from xml.etree import ElementTree as ET
tmp=xlsx.with_suffix('.tmp');ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main';tag=lambda n:'{'+ns+'}'+n
with zipfile.ZipFile(xlsx) as zin,zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as zout:
    for info in zin.infolist():
        payload=zin.read(info.filename);match=re.fullmatch(r'xl/worksheets/sheet(\d+)\.xml',info.filename)
        if match:
            name=wb.sheetnames[int(match[1])-1];root=ET.fromstring(payload);changed=False
            for cell in root.iter(tag('c')):
                k=(name,cell.attrib.get('r'))
                if k not in cache:continue
                val=cache[k];v=cell.find(tag('v'))
                if v is None:v=ET.SubElement(cell,tag('v'))
                if val=='':cell.set('t','str');v.text=''
                else:cell.set('t','n');v.text=str(val)
                changed=True
            if changed:payload=ET.tostring(root,encoding='utf-8',xml_declaration=True)
        zout.writestr(info,payload)
tmp.replace(xlsx);verified=load_workbook(xlsx,data_only=True);assert len(verified.sheetnames)==10
for (name,coord),value in cache.items():assert verified[name][coord].value==(None if value=='' else value),(name,coord,value)
print('Verified formula caches:',len(cache))
print('Catalog counts:',json.dumps({k:len(data[k]) for k in ('items','monsters','spells','placements','drops')}))
print('Export SHA256:',hashlib.sha256(xlsx.read_bytes()).hexdigest())

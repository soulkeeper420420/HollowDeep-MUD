#!/usr/bin/env python3
"""Private, offline native-record and world-review validator. No extraction or execution."""
import argparse, hashlib, io, json, re, stat, struct, zipfile
from pathlib import Path
import importlib.util
_catalog_spec=importlib.util.spec_from_file_location('hd_native_catalog',Path(__file__).resolve().with_name('native_catalog.py'))
_catalog=importlib.util.module_from_spec(_catalog_spec)
_catalog_spec.loader.exec_module(_catalog)
checked_ids,load_catalog,LIVE_CATALOG=_catalog.checked_ids,_catalog.load,_catalog.LIVE_CATALOG
MAX=15_000_000
SIZES={'room':480,'monster':1184,'item':352,'timer':12}
KINDS=('native-room','native-monsters','native-items','native-bundle','world-review')
SECTIONS=('rooms','monsters','items','spells','spawns','loot','quests','merchants')
PATH_RE=re.compile(r'(?:rooms/r[0-9]{5}|objmon/[mo][0-9]{2}|world-review\.json)\Z')
FIELDS={'room':('random','perm_mon','perm_obj'),'timer':('misc',),
        'monster':('name','type','level','hpcur','hpmax','mpcur','mpmax','experience','gold','ndice','sdice','strength','dexterity','constitution','intelligence','piety','carry'),
        'item':('name','type','weight','value','ndice','sdice','magicpower')}

def validate_layout(layout):
    if layout.get('version')!=1 or layout.get('slots')!=100 or layout.get('spell_slots')!=128:
        raise ValueError('Unsupported native ABI')
    for key,maximum in [('room_max',32767),('monster_max',10000),('item_max',10000),('monster_type',127),('scroll_type',127)]:
        if type(layout.get(key)) is not int or not 1<=layout[key]<=maximum:raise ValueError('Invalid native ABI limit')
    for record,fields in FIELDS.items():
        for f in fields:
            p=layout.get(record,{}).get(f)
            if not isinstance(p,list) or len(p)!=2 or any(type(n) is not int for n in p) or p[0]<0 or p[1]<1 or sum(p)>SIZES[record]:
                raise ValueError('Invalid native ABI field '+record+'.'+f)
            if f not in ('name','random','perm_mon','perm_obj','carry') and p[1] not in (1,2,4):raise ValueError('Invalid scalar ABI')
    if any(layout['room'][f][1]%12 for f in ('perm_mon','perm_obj')) or any(layout[t][f][1]%2 for t,f in [('room','random'),('monster','carry')]):
        raise ValueError('Invalid array ABI')
    return layout

def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('Duplicate JSON key')
        d[k]=v
    return d

def reject_number(_):raise ValueError('Invalid JSON number')

class Cursor:
    def __init__(self,data):self.data=data;self.pos=0
    def take(self,n):
        if n<0 or self.pos+n>len(self.data):raise ValueError('Truncated record')
        result=self.data[self.pos:self.pos+n];self.pos+=n;return result
    def count(self,limit,label):
        n=struct.unpack('<i',self.take(4))[0]
        if not 0<=n<=limit:raise ValueError('Invalid '+label+' count or length')
        return n

class Review:
    def __init__(self,layout,catalog=None,now=None):
        self.l=validate_layout(layout);self.errors=[];self.warnings=[];self.error_total=0;self.warning_total=0
        self.ids={k:set() for k in SECTIONS};self.tables={'monsters':set(),'items':set()}
        self.refs=set();self.counts={k:0 for k in SECTIONS};self.external={k:set() for k in SECTIONS}
        try:self.catalog=checked_ids(catalog,self.l,now) if catalog is not None else None
        except (ValueError,KeyError,TypeError):self.catalog=None
        self.catalog_ids={k:set(v) for k,v in self.catalog['ids'].items()} if self.catalog else {}
        self.reference_counts={'package':0,'catalog':0,'missing_catalog':0,'unresolved':0,'missing_package':0}
    def issue(self,where,message,warning=False):
        arr=self.warnings if warning else self.errors
        if warning:self.warning_total+=1
        else:self.error_total+=1
        if len(arr)<40:arr.append((str(where)+': '+message)[:240])
    def field(self,data,record,key):
        offset,width=self.l[record][key];return data[offset:offset+width]
    def number(self,data,record,key):
        return int.from_bytes(self.field(data,record,key),'little',signed=True)
    def name(self,data,where):
        if b'\0' not in data: self.issue(where,'Name not NUL-terminated');return
        s=data.split(b'\0',1)[0]
        if not s or any(b<32 or b>126 for b in s):self.issue(where,'Name must be printable nonempty ASCII')
    def limit(self,k):
        return {'rooms':self.l['room_max']-1,'monsters':self.l['monster_max']-1,'items':self.l['item_max']-1,'spells':self.l['spell_slots']-1}.get(k,999999)
    def ident(self,k,n):
        return type(n) is int and (0 if k=='spells' else 1)<=n<=self.limit(k)
    def ref(self,k,n,where,optional=False):
        if optional and type(n) is int and n==0:return
        if not self.ident(k,n):self.issue(where,'Invalid '+k+' reference');return
        self.refs.add((k,n,where))
        if len(self.refs)>50000:raise ValueError('Reference limit exceeded')
    def record(self,data,record,where):
        self.name(self.field(data,record,'name'),where)
        n=lambda key:self.number(data,record,key)
        if record=='monster':
            if n('type')!=self.l['monster_type']:self.issue(where,'Not a native monster record')
            if n('level')<1:self.issue(where,'Monster level must be positive')
            for current,maximum in [('hpcur','hpmax'),('mpcur','mpmax')]:
                if n(maximum)<(1 if maximum=='hpmax' else 0) or not 0<=n(current)<=n(maximum):self.issue(where,'Invalid '+current+'/'+maximum)
            for key in ('experience','gold','ndice','sdice'):
                if n(key)<0:self.issue(where,key+' must not be negative')
            for key in ('strength','dexterity','constitution','intelligence','piety'):
                if not 0<=n(key)<=34:self.issue(where,key+' exceeds supported bonus-table range')
            carries=self.field(data,'monster','carry')
            for (item,) in struct.iter_unpack('<h',carries):self.ref('items',item,where+' carry',True)
        else:
            for key in ('weight','value','ndice','sdice'):
                if n(key)<0:self.issue(where,key+' must not be negative')
            if n('type')==self.l['scroll_type']:
                power=n('magicpower')
                if not 1<=power<=min(self.l['spell_slots'],(1<<(8*self.l['item']['magicpower'][1]-1))-1):self.issue(where,'Scroll magicpower must be a representable one-based spell slot')
                else:self.ref('spells',power-1,where+' scroll')
    def object_tree(self,c,where,depth=0):
        if depth>16:raise ValueError('Object nesting too deep')
        self.record(c.take(352),'item',where)
        self.counts['embedded_items']=self.counts.get('embedded_items',0)+1
        if self.counts['embedded_items']>10000:raise ValueError('Embedded object limit exceeded')
        for i in range(c.count(1024,'child object')):self.object_tree(c,where,depth+1)
    def room(self,data,number,where):
        if not self.ident('rooms',number) or len(data)>2*1024*1024:raise ValueError('Room target or size outside native limit')
        c=Cursor(data);header=c.take(480)
        if struct.unpack_from('<h',header)[0]!=number:raise ValueError('Room ID differs from target filename')
        self.name(header[2:82],where)
        self.ids['rooms'].add(number);self.counts['rooms']+=1
        for (n,) in struct.iter_unpack('<h',self.field(header,'room','random')):self.ref('monsters',n,where+' random spawn',True)
        for f,k in [('perm_mon','monsters'),('perm_obj','items')]:
            raw=self.field(header,'room',f);offset,width=self.l['timer']['misc']
            for i in range(0,len(raw),12):
                n=int.from_bytes(raw[i+offset:i+offset+width],'little',signed=True)
                self.ref(k,n,where+' '+f,True)
        exits=set()
        for i in range(c.count(256,'exit')):
            raw=c.take(44);name=raw[:20];self.name(name,where+' exit')
            key=name.split(b'\0',1)[0].lower()
            if key in exits:self.issue(where,'Duplicate exit name')
            exits.add(key);self.ref('rooms',struct.unpack_from('<h',raw,20)[0],where+' exit')
            self.counts['exits']=self.counts.get('exits',0)+1
        for i in range(c.count(1024,'creature')):
            self.record(c.take(1184),'monster',where+' stored creature')
            self.counts['embedded_monsters']=self.counts.get('embedded_monsters',0)+1
            for j in range(c.count(1024,'creature inventory')):self.object_tree(c,where+' inventory')
        for i in range(c.count(1024,'ground object')):self.object_tree(c,where+' ground object')
        for i in range(3):
            raw=c.take(c.count(4096,'description'))
            if raw and (not raw.endswith(b'\0') or b'\0' in raw[:-1] or any(b not in (9,10,13) and not 32<=b<=126 for b in raw[:-1])):
                self.issue(where,'Description is not NUL-terminated printable text')
        if c.pos!=len(data):raise ValueError('Unexpected trailing room data')
    def table(self,data,record,group,where):
        k='monsters' if record=='monster' else 'items';width=SIZES[record]
        if group*100>self.limit(k) or len(data)!=100*width:raise ValueError('Wrong record table size or target range')
        self.tables[k].add(group)
        for i in range(100):
            raw=data[i*width:(i+1)*width]
            if self.field(raw,record,'name')[:1]==b'\0':continue
            number=group*100+i
            if not self.ident(k,number):self.issue(where,'Occupied slot outside native ID limit');continue
            self.ids[k].add(number);self.counts[k]+=1
            self.record(raw,record,where+' #'+str(number))
    def manifest(self,data):
        if len(data)>2_000_000:raise ValueError('World review JSON exceeds 2 MB')
        doc=json.loads(data.decode('utf-8'),object_pairs_hook=unique,parse_constant=reject_number)
        if not isinstance(doc,dict) or doc.get('schema')!='hollowdeep-world-review-v1' or set(doc)-{'schema','external_ids',*SECTIONS}:
            raise ValueError('Unrecognized world-review schema or section')
        ext=doc.get('external_ids',{})
        if not isinstance(ext,dict) or set(ext)-set(SECTIONS):raise ValueError('Invalid external_ids')
        for k,values in ext.items():
            if not isinstance(values,list) or len(values)>16000:raise ValueError('Invalid external ID list')
            for n in values:
                if not self.ident(k,n):raise ValueError('Invalid external ID')
                self.external[k].add(n)
        seen={k:set() for k in SECTIONS}
        for k in SECTIONS:
            rows=doc.get(k,[])
            if not isinstance(rows,list) or len(rows)>16000:raise ValueError('Invalid '+k+' list')
            for row in rows:
                if not isinstance(row,dict) or not self.ident(k,row.get('id')):self.issue(k,'Invalid record ID');continue
                i=row['id'];where=k+' #'+str(i)
                if i in seen[k]:self.issue(where,'Duplicate ID')
                seen[k].add(i)
                if k not in ('spawns','loot') and (not isinstance(row.get('name'),str) or not 1<=len(row['name'].strip())<=150):self.issue(where,'Name required')
                if k in ('rooms','monsters','items') and i not in self.ids[k] and (k=='rooms' or i//100 in self.tables[k]):
                    if k!='rooms':self.issue(where,'Declared ID absent from supplied native table')
                for field,section in {'room_id':'rooms','monster_id':'monsters','item_id':'items','spell_id':'spells','quest_id':'quests','merchant_id':'merchants','scroll_id':'items'}.items():
                    if field in row:self.ref(section,row[field],where+' '+field)
                required={'spawns':('room_id','monster_id'),'loot':('monster_id','item_id'),'merchants':('room_id',),'quests':('room_id',)}.get(k,())
                for field in required:
                    if field not in row:self.issue(where,'Missing '+field)
                if k=='spells':
                    if row.get('status') not in ('live','planned','unlocated'):self.issue(where,'Spell status must be live, planned or unlocated')
                    if row.get('status')=='live' and not any(f in row for f in ('room_id','scroll_id','merchant_id','quest_id','monster_id')):self.issue(where,'No acquisition source specified',True)
                for field in ('level','hp','mp','damage','gold','xp','weight','value','cost'):
                    if field in row and (type(row[field]) is not int or not 0<=row[field]<=2147483647 or field in ('level','hp') and row[field]<1):self.issue(where,'Invalid '+field)
                if 'chance_percent' in row and (type(row['chance_percent']) not in (int,float) or not 0<=row['chance_percent']<=100):self.issue(where,'Invalid chance_percent')
            self.counts['review_'+k]=len(seen[k])
        self.review_ids=seen
    def check_refs(self):
        planned=getattr(self,'review_ids',{})
        for k,n,where in sorted(self.refs):
            if k in self.tables and n//100 in self.tables[k] and n not in self.ids[k]:
                self.reference_counts['missing_package']+=1
                self.issue(where,'Missing '+k+' #'+str(n)+' in supplied table')
            elif n in self.ids[k]:
                self.reference_counts['package']+=1
            elif k in self.catalog_ids and n in self.catalog_ids[k]:
                self.reference_counts['catalog']+=1
            elif k in self.catalog_ids:
                self.reference_counts['missing_catalog']+=1
                qualifier=' (review declaration; not an installed ID)' if n in planned.get(k,set()) else ''
                self.issue(where,'Not found in the recent '+k+' ID catalog: #'+str(n)+qualifier,True)
            else:
                self.reference_counts['unresolved']+=1
                if n in self.external[k]:message='Declared external '+k+' #'+str(n)+' not checked against live world'
                elif n in planned.get(k,set()):message='Review declaration for '+k+' #'+str(n)+' is not a verified native record'
                else:message='Unresolved '+k+' #'+str(n)+' (live catalog not consulted for this section)'
                self.issue(where,message,True)
    def file(self,data,kind,target):
        if kind=='native-room' and re.fullmatch(r'r[0-9]{5}',target):self.room(data,int(target[1:]),target)
        elif kind in ('native-monsters','native-items') and re.fullmatch(('m' if kind=='native-monsters' else 'o')+r'[0-9]{2}',target):
            self.table(data,'monster' if kind=='native-monsters' else 'item',int(target[1:]),target)
        elif kind=='world-review' and not target:self.manifest(data)
        elif kind=='native-bundle' and not target:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                entries=z.infolist()
                if not 1<=len(entries)<=500 or sum(e.file_size for e in entries)>25_000_000:raise ValueError('Native bundle size or member limit exceeded')
                names=set()
                for e in entries:
                    if not PATH_RE.fullmatch(e.filename) or e.filename in names or e.flag_bits&1 or stat.S_IFMT(e.external_attr>>16) not in (0,stat.S_IFREG):
                        raise ValueError('Unsafe, duplicate or unsupported native bundle member')
                    if e.file_size>2*1024*1024:raise ValueError('Native bundle member too large')
                    names.add(e.filename)
                for e in sorted(entries,key=lambda e:e.filename=='world-review.json'):
                    path=e.filename;raw=z.read(e)
                    try:
                        if path.startswith('rooms/'):self.file(raw,'native-room',path[6:])
                        elif path.startswith('objmon/m'):self.file(raw,'native-monsters',path[7:])
                        elif path.startswith('objmon/o'):self.file(raw,'native-items',path[7:])
                        else:self.manifest(raw)
                    except (ValueError,UnicodeError,struct.error,RecursionError) as exc:self.issue(path,str(exc))
        else:raise ValueError('Supply matching rNNNNN, mNN or oNN target; bundles and JSON must have no target')

def validate(data,kind,target,layout,catalog=None,now=None):
    if kind not in KINDS or not 1<=len(data)<=MAX:raise ValueError('Invalid native upload kind or size')
    r=Review(layout,catalog,now)
    try:r.file(data,kind,target);r.check_refs()
    except (ValueError,UnicodeError,struct.error,RecursionError,zipfile.BadZipFile,NotImplementedError,RuntimeError) as e:r.issue('File',str(e))
    return {'valid':not r.error_total,'kind':kind,'target':target,'publication_class':'review-only','sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'counts':r.counts,'errors':r.errors,'warnings':r.warnings,'error_count':r.error_total,'warning_count':r.warning_total,'error':'Native review has errors' if r.error_total else '', 'reference_counts':r.reference_counts,'catalog_generated_at':r.catalog['generated_at'] if r.catalog else None,'catalog_skipped_files':r.catalog['skipped_files'] if r.catalog else None,'scope':'ABI, package and recent ID catalog checks only; no engine loading or publication.' if r.catalog else 'Offline ABI and package checks; no fresh live ID catalog, engine loading or publication.'}

def main():
    p=argparse.ArgumentParser();p.add_argument('kind',choices=KINDS);p.add_argument('file',type=Path);p.add_argument('--target',default='');a=p.parse_args()
    try:
        if a.file.is_symlink() or not a.file.is_file() or a.file.stat().st_size>MAX:raise ValueError('Invalid staged file')
        layout=json.loads(Path(__file__).with_name('native-layout.json').read_text())
        catalog=load_catalog(LIVE_CATALOG,layout)
        result=validate(a.file.read_bytes(),a.kind,a.target,layout,catalog)
    except (ValueError,OSError,TypeError,KeyError) as e:result={'valid':False,'error':'Native validator unavailable or invalid input'}
    print(json.dumps(result,ensure_ascii=True))
    raise SystemExit(0 if result['valid'] else 2)
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Private selected-field baseline: no room text, names, inventories or player saves."""
import argparse, json, os, re, stat, struct, tempfile, time
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_catalog as nc
from native_validator import validate_layout,SIZES
SCHEMA='hollowdeep-world-preview-baseline-v1'
BASELINE=Path('/var/lib/hollowdeep-world-preview/baseline.json')
MAX=4*1024*1024
ROOM_FIELDS={'exits':'rooms','random_monsters':'monsters','permanent_monsters':'monsters','permanent_items':'items'}
STATS={'monsters':('level','hpmax','mpmax','experience','gold','ndice','sdice','strength','dexterity','constitution','intelligence','piety'),
       'items':('type','weight','value','ndice','sdice')}
REF_FIELDS={'rooms':ROOM_FIELDS,'monsters':{'carry':'items'},'items':{'scroll_spell':'spells'}}

def read_bytes(read,n,offset):
    b=read(n,offset)
    if len(b)!=n:raise ValueError('Truncated selected field')
    return b

def select_room(read,number,layout):
    if struct.unpack('<h',read_bytes(read,2,0))[0]!=number:raise ValueError('Room header ID mismatch')
    def field(key):
        off,w=layout['room'][key];return read_bytes(read,w,off)
    def timers(key):
        raw=field(key);off,w=layout['timer']['misc']
        return sorted(n for i in range(0,len(raw),12) if (n:=int.from_bytes(raw[i+off:i+off+w],'little',signed=True))!=0)
    exits=struct.unpack('<i',read_bytes(read,4,480))[0]
    if not 0<=exits<=256:raise ValueError('Unsupported exit count')
    return {'exits':sorted(struct.unpack('<h',read_bytes(read,2,484+44*i+20))[0] for i in range(exits)),
            'random_monsters':sorted(n for (n,) in struct.iter_unpack('<h',field('random')) if n),
            'permanent_monsters':timers('perm_mon'),'permanent_items':timers('perm_obj')}

def select_slot(read,kind,slot,layout):
    record='monster' if kind=='monsters' else 'item';start=SIZES[record]*slot
    def field(k):
        o,w=layout[record][k];return read_bytes(read,w,start+o)
    def num(k):return int.from_bytes(field(k),'little',signed=True)
    # Read one occupancy byte, never the name.
    o,_=layout[record]['name']
    if read_bytes(read,1,start+o)==b'\0':return None
    if kind=='monsters' and num('type')!=layout['monster_type']:raise ValueError('Occupied unsupported creature slot')
    values={k:num(k) for k in STATS[kind]}
    if kind=='monsters':values['carry']=sorted(n for (n,) in struct.iter_unpack('<h',field('carry')) if n)
    else:values['scroll_spell']=[num('magicpower')-1] if num('type')==layout['scroll_type'] else []
    return values

def scan(rooms,objmon,layout,now=None):
    layout=validate_layout(layout)
    records={k:{} for k in nc.KINDS};skipped={k:[] for k in nc.KINDS};groups={'monsters':[],'items':[]};unknown={'monsters':[],'items':[]}
    for path,section in ((rooms,'rooms'),(objmon,'tables')):
        dfd=nc.open_dir(path)
        try:
            names=sorted(os.listdir(dfd));seen={}
            if len(names)>40000:raise ValueError('Baseline directory entry limit exceeded')
            for name in names:
                if section=='rooms':
                    if not re.fullmatch(r'r[0-9]{5}',name):continue
                    id=int(name[1:])
                    if not 1<=id<=nc.limit(layout,'rooms'):continue
                    def room(fd):
                        try:return select_room(lambda n,o:nc.pread(fd,n,o),id,layout)
                        except ValueError:return None
                    data,key=nc.read_record(dfd,name,room,504,2*1024*1024)
                    if data is None:skipped['rooms'].append(id)
                    else:records['rooms'][str(id)]=data
                else:
                    if not re.fullmatch(r'[mo][0-9]{2}',name):continue
                    group=int(name[1:]);kind='monsters' if name[0]=='m' else 'items'
                    if group*100>nc.limit(layout,kind):continue
                    width=SIZES['monster' if kind=='monsters' else 'item']
                    def table(fd):
                        rows={};bad=[]
                        for i in range(100):
                            id=100*group+i
                            if not 1<=id<=nc.limit(layout,kind):continue
                            try:v=select_slot(lambda n,o:nc.pread(fd,n,o),kind,i,layout)
                            except ValueError:bad.append(id);continue
                            if v is not None:rows[str(id)]=v
                        return rows,bad
                    result,key=nc.read_record(dfd,name,table,100*width,100*width)
                    if result is None:skipped[kind].append(group)
                    else:
                        data,bad=result;groups[kind].append(group);records[kind].update(data);unknown[kind].extend(bad)
                seen[name]=key
            if sorted(os.listdir(dfd))!=names:raise ValueError('Baseline directory changed')
            for name,key in seen.items():
                if nc.identity(os.stat(name,dir_fd=dfd,follow_symlinks=False))!=key:raise ValueError('Baseline record changed')
        finally:os.close(dfd)
    generated=int(time.time()) if now is None else now
    return check({'schema':SCHEMA,'generated_at':generated,'layout_sha256':nc.layout_fingerprint(layout),'records':records,
                  'skipped':{k:sorted(v) for k,v in skipped.items()},'groups':groups,'unknown_slots':unknown},layout,generated)

def int_list(x,cap,low,high):
    if not isinstance(x,list) or len(x)>cap or any(type(n) is not int or not low<=n<=high for n in x):raise ValueError('Invalid baseline list')
    return x

def check(doc,layout,now=None):
    now=int(time.time()) if now is None else now
    if not isinstance(doc,dict) or set(doc)!={'schema','generated_at','layout_sha256','records','skipped','groups','unknown_slots'} or doc['schema']!=SCHEMA or doc['layout_sha256']!=nc.layout_fingerprint(layout):raise ValueError('Baseline ABI or schema mismatch')
    if type(doc['generated_at']) is not int or not now-nc.TTL<=doc['generated_at']<=now+30:raise ValueError('Baseline stale or future dated')
    if any(not isinstance(doc[key],dict) or set(doc[key])!=set(nc.KINDS) for key in ('records','skipped')) or any(not isinstance(doc[key],dict) or set(doc[key])!={'monsters','items'} for key in ('groups','unknown_slots')):raise ValueError('Baseline coverage shape')
    for k in nc.KINDS:
        rows=doc['records'][k]
        if not isinstance(rows,dict) or len(rows)>nc.limit(layout,k):raise ValueError('Baseline record limit')
        skips=int_list(doc['skipped'][k],40000,1 if k=='rooms' else 0,nc.limit(layout,k) if k=='rooms' else nc.limit(layout,k)//100)
        if skips!=sorted(set(skips)):raise ValueError('Duplicate baseline skips')
        if k!='rooms':
            g=int_list(doc['groups'][k],100,0,nc.limit(layout,k)//100)
            u=int_list(doc['unknown_slots'][k],nc.limit(layout,k),1,nc.limit(layout,k))
            if g!=sorted(set(g)) or u!=sorted(set(u)) or set(g)&set(skips) or any(n//100 not in g for n in u):raise ValueError('Ambiguous table coverage')
        for ident,row in rows.items():
            if not isinstance(ident,str) or not ident.isascii() or not ident.isdigit() or len(ident)>5 or str(int(ident))!=ident or not 1<=int(ident)<=nc.limit(layout,k):raise ValueError('Invalid baseline ID')
            n=int(ident)
            if k=='rooms' and n in skips or k!='rooms' and (n//100 not in g or n in u):raise ValueError('Ambiguous baseline record')
            stats=STATS.get(k,())
            if not isinstance(row,dict) or set(row)!=set(stats)|set(REF_FIELDS[k]):raise ValueError('Invalid selected fields')
            for field in stats:
                if type(row[field]) is not int or not -2147483648<=row[field]<=2147483647:raise ValueError('Invalid baseline numeric field')
            for field in REF_FIELDS[k]:
                v=int_list(row[field],256 if field=='exits' else 32,-32768,32767)
                if v!=sorted(v):raise ValueError('Unordered baseline references')
    return doc

def load(path,layout,now=None):
    fd=None
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC);s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_mode&0o022 or not 1<=s.st_size<=MAX:raise ValueError('Invalid baseline file')
        raw=nc.pread(fd,s.st_size,0)
        if nc.identity(os.fstat(fd))!=nc.identity(s):raise ValueError('Baseline changed')
        from native_validator import unique
        return check(json.loads(raw,object_pairs_hook=unique),layout,now)
    except (OSError,ValueError,TypeError,KeyError,RecursionError):return None
    finally:
        if fd is not None:os.close(fd)

def write(path,doc):
    path=Path(path);raw=json.dumps(doc,separators=(',',':')).encode()
    if len(raw)>MAX or path.is_symlink() or path.parent.is_symlink():raise ValueError('Unsafe baseline output')
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.baseline-',delete=False) as out:
        tmp=Path(out.name)
        try:
            out.write(raw);out.flush();os.fchmod(out.fileno(),0o640);os.fsync(out.fileno());os.replace(tmp,path)
            fd=nc.open_dir(path.parent)
            try:os.fsync(fd)
            finally:os.close(fd)
        finally:tmp.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser()
    for n in ('rooms','objmon','layout','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();layout=validate_layout(json.loads(a.layout.read_text()))
    doc=scan(a.rooms,a.objmon,layout);write(a.output,doc)
    print('Private selected-field baseline refreshed: '+', '.join(k+'='+str(len(v)) for k,v in doc['records'].items()))
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Bounded ID-only native catalog. No names, descriptions, saves, or gameplay writes."""
import argparse, hashlib, json, os, re, stat, struct, tempfile, time
from pathlib import Path
SCHEMA='hollowdeep-native-catalog-v1'
KINDS=('rooms','monsters','items')
TTL=300
MAX=512*1024
LIVE_CATALOG=Path('/var/lib/hollowdeep-native-catalog/catalog.json')

def layout_fingerprint(layout):
    return hashlib.sha256(json.dumps(layout,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def limit(layout,kind):
    return layout[{'rooms':'room_max','monsters':'monster_max','items':'item_max'}[kind]]-1

def checked_ids(doc,layout,now=None):
    now=int(time.time()) if now is None else now
    if not isinstance(doc,dict) or set(doc)!={'schema','generated_at','layout_sha256','ids','skipped_files'} or doc['schema']!=SCHEMA or doc['layout_sha256']!=layout_fingerprint(layout):
        raise ValueError('Catalog schema or ABI differs')
    generated=doc['generated_at']
    if type(generated) is not int or not now-TTL<=generated<=now+30:
        raise ValueError('Catalog is stale or future-dated')
    if not isinstance(doc['ids'],dict) or set(doc['ids'])!=set(KINDS):
        raise ValueError('Catalog sections differ')
    if not isinstance(doc['skipped_files'],dict) or set(doc['skipped_files'])!=set(KINDS) or any(type(n) is not int or not 0<=n<=40000 for n in doc['skipped_files'].values()):
        raise ValueError('Invalid skipped-file counts')
    for k,ids in doc['ids'].items():
        if not isinstance(ids,list) or len(ids)>limit(layout,k) or any(type(n) is not int or not 1<=n<=limit(layout,k) for n in ids):
            raise ValueError('Invalid catalog ID list')
        if ids!=sorted(set(ids)):raise ValueError('Duplicate or unordered catalog IDs')
    return doc

def identity(s):
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

def open_dir(p):
    return os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)

def read_record(dfd,name,read,size_min,size_max):
    fd=os.open(name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=dfd)
    try:
        a=os.fstat(fd)
        if not stat.S_ISREG(a.st_mode) or a.st_nlink!=1:
            raise ValueError('Unexpected native catalog record type or link')
        # Do not read out-of-format files. Retain their identity as a skipped entry.
        b=read(fd) if size_min<=a.st_size<=size_max else None
        if identity(os.fstat(fd))!=identity(a) or identity(os.stat(name,dir_fd=dfd,follow_symlinks=False))!=identity(a):
            raise ValueError('Native record changed during catalog scan')
        return b,identity(a)
    finally:os.close(fd)

def pread(fd,n,offset):
    data=os.pread(fd,n,offset)
    if len(data)!=n:raise ValueError('Truncated native catalog record')
    return data

def scan(rooms,objmon,layout,now=None):
    """Inspect only numeric room headers and fixed monster/item table occupancy/type."""
    ids={k:set() for k in KINDS};skipped={k:0 for k in KINDS}
    observed={}
    for directory,kind in ((rooms,'rooms'),(objmon,'tables')):
        dfd=open_dir(directory)
        try:
            names=sorted(os.listdir(dfd));chosen=[]
            if len(names)>40000:raise ValueError('Catalog directory entry limit exceeded')
            for name in names:
                if kind=='rooms':
                    if not re.fullmatch(r'r[0-9]{5}',name):continue
                    n=int(name[1:])
                    if not 1<=n<=limit(layout,'rooms'):continue
                    def room(fd):
                        # Read only two-byte ID; no room text or player data.
                        if struct.unpack('<h',pread(fd,2,0))[0]!=n:
                            return None
                        return n
                    number,key=read_record(dfd,name,room,504,2*1024*1024)
                    if number is None:skipped['rooms']+=1
                    else:ids['rooms'].add(number)
                else:
                    if not re.fullmatch(r'[mo][0-9]{2}',name):continue
                    group=int(name[1:]);record='monster' if name[0]=='m' else 'item'
                    k='monsters' if record=='monster' else 'items'
                    if group*100>limit(layout,k):continue
                    width=1184 if record=='monster' else 352
                    name_offset=layout[record]['name'][0];type_offset,type_width=layout[record]['type']
                    def table(fd):
                        found=[]
                        for i in range(100):
                            n=group*100+i
                            if not 1<=n<=limit(layout,k):continue
                            if pread(fd,1,i*width+name_offset)==b'\0':continue
                            if record=='monster' and int.from_bytes(pread(fd,type_width,i*width+type_offset),'little',signed=True)!=layout['monster_type']:
                                # Do not count other creature types as monsters.
                                continue
                            found.append(n)
                        return found
                    values,key=read_record(dfd,name,table,100*width,100*width)
                    if values is None:skipped[k]+=1
                    else:ids[k].update(values)
                chosen.append(name);observed[(kind,name)]=key
            # Verify the set and identities once more before publishing a snapshot.
            # New acquisitions after this scan are unknown until refresh.
            if sorted(os.listdir(dfd))!=names:raise ValueError('Native directory changed during catalog scan')
            for name in chosen:
                if identity(os.stat(name,dir_fd=dfd,follow_symlinks=False))!=observed[(kind,name)]:
                    raise ValueError('Native record changed during catalog scan')
        finally:os.close(dfd)
    generated=int(time.time()) if now is None else now
    return checked_ids({'schema':SCHEMA,'generated_at':generated,'layout_sha256':layout_fingerprint(layout),'ids':{k:sorted(v) for k,v in ids.items()},'skipped_files':skipped},layout,generated)

def load(path,layout,now=None):
    """Fail closed to offline warnings if the private snapshot is unavailable or stale."""
    fd=None
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
        a=os.fstat(fd)
        if not stat.S_ISREG(a.st_mode) or a.st_nlink!=1 or a.st_mode&0o022 or not 1<=a.st_size<=MAX:
            raise ValueError('Unsafe catalog snapshot')
        raw=pread(fd,a.st_size,0)
        if identity(os.fstat(fd))!=identity(a):raise ValueError('Catalog changed')
        def unique(pairs):
            d={}
            for k,v in pairs:
                if k in d:raise ValueError('Duplicate catalog key')
                d[k]=v
            return d
        return checked_ids(json.loads(raw,object_pairs_hook=unique),layout,now)
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        return None
    finally:
        if fd is not None:os.close(fd)

def write(path,doc):
    """Only the dedicated snapshot directory is writable by the service."""
    path=Path(path)
    data=json.dumps(doc,separators=(',',':')).encode()
    if len(data)>MAX:raise ValueError('Catalog exceeds byte limit')
    if path.is_symlink() or path.parent.is_symlink():raise ValueError('Unsafe snapshot destination')
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.catalog-',delete=False) as out:
        tmp=Path(out.name)
        try:
            out.write(data);out.flush();os.fchmod(out.fileno(),0o640);os.fsync(out.fileno())
            os.replace(tmp,path)
            dfd=open_dir(path.parent)
            try:os.fsync(dfd)
            finally:os.close(dfd)
        finally:tmp.unlink(missing_ok=True)

def main():
    # No paths supplied by PHP or users; systemd runs fixed operator-controlled paths.
    p=argparse.ArgumentParser()
    p.add_argument('--rooms',type=Path,required=True);p.add_argument('--objmon',type=Path,required=True)
    p.add_argument('--layout',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    import importlib.util
    spec=importlib.util.spec_from_file_location('hd_validator',Path(__file__).resolve().with_name('native_validator.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    layout=module.validate_layout(json.loads(a.layout.read_text()))
    doc=scan(a.rooms,a.objmon,layout)
    write(a.output,doc)
    print('Native ID catalog refreshed: '+', '.join(f'{k}={len(v)}' for k,v in doc['ids'].items())+'; skipped files='+str(sum(doc['skipped_files'].values())))
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Compare staged native records to a fresh, private selected-field baseline; never publish."""
import argparse, hashlib, io, json, os, re, stat, sys, zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_catalog as nc
import native_validator as nv
import world_baseline as wb
KINDS=('native-room','native-monsters','native-items','native-bundle')
STATUSES=('added','changed','removed','unverified','same_selected')
ROW_LIMIT=30
IMPACT_LIMIT=60

def staged(data,kind,target,layout):
    result={k:{} for k in nc.KINDS};groups={'monsters':set(),'items':set()};manifest=False
    def one(raw,k,name):
        if k=='native-room':
            n=int(name[1:]);result['rooms'][str(n)]=wb.select_room(lambda count,off:raw[off:off+count],n,layout)
        elif k in ('native-monsters','native-items'):
            g=int(name[1:]);section='monsters' if k=='native-monsters' else 'items';groups[section].add(g)
            for i in range(100):
                n=g*100+i
                if not 1<=n<=nc.limit(layout,section):continue
                v=wb.select_slot(lambda count,off:raw[off:off+count],section,i,layout)
                if v is not None:result[section][str(n)]=v
    if kind=='native-bundle':
        # This is called only after the existing bounded package validator succeeds.
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for e in z.infolist():
                p=e.filename
                if p=='world-review.json':manifest=True;continue
                if p.startswith('rooms/'):one(z.read(e),'native-room',p[6:])
                elif p.startswith('objmon/m'):one(z.read(e),'native-monsters',p[7:])
                else:one(z.read(e),'native-items',p[7:])
    else:one(data,kind,target)
    return result,groups,manifest

def catalog_for_baseline(base):
    return {'schema':nc.SCHEMA,'generated_at':base['generated_at'],'layout_sha256':base['layout_sha256'],
            'ids':{k:sorted(map(int,rows)) for k,rows in base['records'].items()},
            'skipped_files':{k:len(base['skipped'][k]) for k in nc.KINDS}}

def display(v):
    if v is None:return '—'
    if isinstance(v,list):
        if not v:return 'None'
        head=', '.join(map(str,v[:20]))
        return head+(' … ('+str(len(v))+' entries)' if len(v)>20 else '')
    return str(v)

def compare(data,kind,target,layout,base,now=None):
    if kind not in KINDS:raise ValueError('Select a native binary or native world bundle')
    base=wb.check(base,layout,now)
    validation=nv.validate(data,kind,target,layout,catalog_for_baseline(base),now)
    if not validation['valid']:return {'valid':False,'error':'Staged native data no longer passes validation','errors':validation['errors'][:10],'publication_class':'review-only'}
    proposed,groups,manifest=staged(data,kind,target,layout)
    live=base['records'];coverage={k:len(base['skipped'][k]) for k in nc.KINDS}
    unknown={k:set(base['unknown_slots'][k]) for k in ('monsters','items')}
    skipped={k:set(base['skipped'][k]) for k in nc.KINDS}
    known={k:set(base['groups'][k]) for k in ('monsters','items')}
    summary={k:{s:0 for s in STATUSES} for k in nc.KINDS}
    rows=[];removals=set();unverified_groups=0
    def row(k,n,status,before,after):
        summary[k][status]+=1
        if status=='removed':removals.add((k,n))
        if status=='same_selected':return
        fields=[]
        for f in sorted(set(before or {})|set(after or {})):
            a=(before or {}).get(f);b=(after or {}).get(f)
            if a!=b:fields.append({'field':f,'before':display(a),'after':display(b)})
        rows.append({'section':k,'id':n,'status':status,'fields':fields})
    for k,next_rows in proposed.items():
        for key,after in next_rows.items():
            n=int(key);before=live[k].get(key)
            if k=='rooms':
                uncertain=n in skipped[k]
            else:
                uncertain=n//100 in skipped[k] or n in unknown[k]
            if uncertain:status='unverified'
            elif before is None:status='added'
            elif before==after:status='same_selected'
            else:status='changed'
            row(k,n,status,before,after)
        if k=='rooms':continue
        for group in groups[k]:
            if group in skipped[k]:
                unverified_groups+=1
            if group not in known[k]:continue
            for key,before in live[k].items():
                n=int(key)
                if n//100==group and key not in next_rows:row(k,n,'removed',before,None)
            for n in unknown[k]:
                if n//100==group and str(n) not in next_rows:row(k,n,'unverified',None,None)
    # Compute the effective selected baseline after the proposed replacement. Replaced tables
    # may omit occupied slots; omitted room files NEVER imply deletion.
    effective={k:dict(v) for k,v in live.items()}
    for k in ('monsters','items'):
        for key in list(effective[k]):
            if int(key)//100 in groups[k]:effective[k].pop(key)
    for k in nc.KINDS:effective[k].update(proposed[k])
    impact=[];impact_total=0
    for k,records in effective.items():
        for key,values in records.items():
            for field,dest_kind in wb.REF_FIELDS[k].items():
                for n in sorted(set(values[field])):
                    if (dest_kind,n) in removals:
                        impact_total+=1
                        if len(impact)<IMPACT_LIMIT:impact.append({'from_section':k,'from_id':int(key),'field':field,'to_section':dest_kind,'to_id':n})
    order={'unverified':0,'removed':1,'changed':2,'added':3}
    rows.sort(key=lambda x:(order[x['status']],x['section'],x['id']))
    total=len(rows)
    return {'valid':True,'publication_class':'review-only','baseline_generated_at':base['generated_at'],
            'sha256':validation['sha256'],'summary':summary,'rows':rows[:ROW_LIMIT],
            'detail_total':total,'detail_shown':min(total,ROW_LIMIT),'impacts':impact,'impact_total':impact_total,
            'skipped_files':coverage,'unknown_slots':{k:len(v) for k,v in unknown.items()},
            'unverified_groups':unverified_groups,'reference_counts':validation['reference_counts'],
            'manifest_planning_only':manifest,'warnings':validation['warnings'][:10]}

def read_staged(path,expected):
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or not 1<=s.st_size<=nv.MAX:raise ValueError('Unsafe staged file')
        b=nc.pread(fd,s.st_size,0)
        if nc.identity(os.fstat(fd))!=nc.identity(s) or hashlib.sha256(b).hexdigest()!=expected:raise ValueError('Staged checksum no longer matches')
        return b
    finally:os.close(fd)

def main():
    p=argparse.ArgumentParser();p.add_argument('kind',choices=KINDS);p.add_argument('file',type=Path);p.add_argument('--target',default='');p.add_argument('--sha256',required=True);a=p.parse_args()
    try:
        if not re.fullmatch(r'[0-9a-f]{64}',a.sha256):raise ValueError('Invalid checksum')
        layout=nv.validate_layout(json.loads(Path(__file__).with_name('native-layout.json').read_text()))
        baseline=wb.load(wb.BASELINE,layout)
        if baseline is None:raise ValueError('No fresh, compatible private preview baseline; try again after refresh')
        result=compare(read_staged(a.file,a.sha256),a.kind,a.target,layout,baseline)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,zipfile.BadZipFile,RecursionError,UnicodeError) as exc:
        result={'valid':False,'error':str(exc)[:240] if isinstance(exc,ValueError) else 'World preview unavailable','publication_class':'review-only'}
    raw=json.dumps(result,ensure_ascii=True,separators=(',',':'))
    if len(raw)>200000:raw=json.dumps({'valid':False,'error':'Preview output exceeds bounded response size','publication_class':'review-only'})
    print(raw)
    raise SystemExit(0 if result['valid'] else 2)
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Offline-only validation. Uploaded bytes are never executed or extracted."""
import argparse, csv, hashlib, io, json, re, stat, zipfile
from pathlib import Path, PurePosixPath

MAX=15_000_000
HELP_TARGET=re.compile(r'(?:help|spell)\.[0-9]{1,4}\Z')
SAFE_ARCHIVE_LIMIT=100_000_000
KINDS=('help','spell-help','json','csv','xlsx','zip','source-text')

def parse_text(data,limit=MAX):
    if len(data)>limit: raise ValueError('Text exceeds size limit')
    text=data.decode('utf-8-sig')
    if '\0' in text or any((ord(c)<32 and c not in '\n\r\t') or 127<=ord(c)<=159 for c in text):
        raise ValueError('Text contains terminal or binary control characters')
    if not text.strip():raise ValueError('Empty file')
    return text

def help_text(data,target,kind):
    if not HELP_TARGET.fullmatch(target) or not target.startswith('help.' if kind=='help' else 'spell.'):
        raise ValueError('Target must be an existing numbered help or spell file')
    text=parse_text(data,65536)
    if any(len(line)>500 for line in text.splitlines()):raise ValueError('Help line exceeds 500 characters')
    return {'lines':len(text.splitlines()),'publication_class':'existing-help-text'}

def archive(data,kind):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries=z.infolist()
        if not entries or len(entries)>3000:raise ValueError('Archive entry limit exceeded')
        if sum(e.file_size for e in entries)>SAFE_ARCHIVE_LIMIT:raise ValueError('Expanded archive exceeds size limit')
        seen=set()
        for e in entries:
            p=PurePosixPath(e.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in e.filename or ':' in e.filename or not p.parts:raise ValueError('Unsafe archive path')
            if e.filename in seen:raise ValueError('Duplicate archive member')
            seen.add(e.filename)
            mode=e.external_attr>>16
            if stat.S_IFMT(mode) not in (0,stat.S_IFREG,stat.S_IFDIR):raise ValueError('Archive links or special files are not accepted')
            if e.flag_bits&1:raise ValueError('Encrypted archive rejected')
        if kind=='xlsx':
            if not {'[Content_Types].xml','xl/workbook.xml'}<=seen:raise ValueError('Not an XLSX workbook')
            if any('vbaproject' in n.lower() or 'externallinks/' in n.lower() for n in seen):raise ValueError('XLSX macros or external links rejected')
        if z.testzip() is not None:raise ValueError('Archive integrity check failed')
        return {'entries':len(entries),'expanded_bytes':sum(e.file_size for e in entries),'publication_class':'review-only'}

def validate(data,kind,target=''):
    if kind not in KINDS:raise ValueError('Unsupported file kind')
    if not 0<len(data)<=MAX:raise ValueError('File size outside allowed range')
    if kind in ('help','spell-help'):details=help_text(data,target,kind)
    elif target:raise ValueError('Only numbered help files may specify a publication target')
    elif kind=='json':
        text=parse_text(data)
        def unique(pairs):
            obj={}
            for k,v in pairs:
                if k in obj:raise ValueError('Duplicate JSON key')
                obj[k]=v
            return obj
        obj=json.loads(text,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Non-finite JSON number')))
        if not isinstance(obj,(dict,list)):raise ValueError('Expected JSON object or array')
        details={'entries':len(obj),'publication_class':'review-only'}
    elif kind=='csv':
        text=parse_text(data);rows=csv.reader(io.StringIO(text),strict=True)
        header=next(rows)
        if len(header)>150 or any(not h.strip() for h in header) or len(set(header))!=len(header):raise ValueError('Invalid CSV headers')
        n=0
        for row in rows:
            n+=1
            if len(row)!=len(header):raise ValueError('Inconsistent CSV column count')
            if n>100000:raise ValueError('CSV row limit exceeded')
        details={'rows':n,'columns':len(header),'publication_class':'review-only'}
    elif kind in ('xlsx','zip'):details=archive(data,kind)
    else:
        text=parse_text(data)
        details={'lines':len(text.splitlines()),'publication_class':'review-only','note':'Text/integrity only; no syntax/build or game-compatibility claim'}
    return {'valid':True,'kind':kind,'target':target,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),**details}

def main():
    p=argparse.ArgumentParser();p.add_argument('kind',choices=KINDS);p.add_argument('file',type=Path);p.add_argument('--target',default='');a=p.parse_args()
    try:
        if a.file.is_symlink() or not a.file.is_file() or a.file.stat().st_size>MAX:raise ValueError('Invalid staged file')
        print(json.dumps(validate(a.file.read_bytes(),a.kind,a.target),ensure_ascii=False))
    except (ValueError,UnicodeError,zipfile.BadZipFile,csv.Error,RecursionError) as e:
        print(json.dumps({'valid':False,'error':str(e)[:200]}));raise SystemExit(2)
if __name__=='__main__':main()

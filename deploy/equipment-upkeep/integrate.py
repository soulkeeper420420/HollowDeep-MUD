#!/usr/bin/env python3
"""Exact-anchor transform for an independently reviewed native staging tree."""
from pathlib import Path
import sys
def one(s,old,new):
    if s.count(old)!=1:raise ValueError("Expected one anchor: "+old[:80])
    return s.replace(old,new,1)
def transform(eq,repair,make):
    eq=one(eq,'int equipment(crt_ptr, cmnd)','#include "native_maintenance.h"\n\nint equipment(crt_ptr, cmnd)')
    start=eq.index('int equipment(crt_ptr, cmnd)')
    head,body=eq[:start],eq[start:]
    body=one(body,'\tint\ti, found=0;\n','\tint\ti, found=0;\n\n    if(hd_condition_command(crt_ptr,cmnd))return 0;\n')
    eq=head+body
    repair=one(repair,'int repair(ply_ptr, cmnd)','#include "native_maintenance.h"\n\nint repair(ply_ptr, cmnd)')
    start=repair.index('int repair(ply_ptr, cmnd)')
    end=repair.index('int prt_time(',start)
    head,body,tail=repair[:start],repair[start:end],repair[end:]
    body=one(body,'\tfd = ply_ptr->fd;','    { int service_result;\n      if(hd_maintenance_command(ply_ptr,cmnd,&service_result))return service_result; }\n\tfd = ply_ptr->fd;')
    repair=head+body+tail
    if 'native_maintenance.o' in make:raise ValueError('Already integrated')
    # Extend the existing initial object list rather than append after a target's
    # prerequisites have been expanded. Both public and private use OBJECTS =.
    import re
    pattern=r'(?m)^OBJECTS[ \t]*[:+]?=[ \t]*'
    matches=list(re.finditer(pattern,make))
    if not matches:raise ValueError('Missing OBJECTS list')
    m=matches[0]
    make=make[:m.end()]+'native_maintenance.o '+make[m.end():]
    make+='\ncommand3.o command8.o: native_maintenance.h\nnative_maintenance.o: maintenance_policy.h native_maintenance.h\n'
    return eq,repair,make
def main():
    root=Path(sys.argv[1]).resolve(strict=True)
    paths=[root/n for n in ('command3.c','command8.c','Makefile')]
    outputs=transform(*(p.read_text() for p in paths))
    here=Path(__file__).resolve().parent
    names=('native_maintenance.c','native_maintenance.h','maintenance_policy.h')
    for n in names:
        if (root/n).exists():raise ValueError('Source collision: '+n)
    for p,s in zip(paths,outputs):p.write_text(s)
    for n in names:(root/n).write_bytes((here/n).read_bytes())
if __name__=='__main__':main()

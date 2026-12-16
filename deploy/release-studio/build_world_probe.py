#!/usr/bin/env python3
"""Build a standalone native loader probe from a fresh pinned public engine tree."""
import argparse, importlib.util, os, re, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent

def build(engine,archive,build_dir,room_max=9000):
    if os.geteuid()==0:raise RuntimeError('Build only as disposable unprivileged user')
    spec=importlib.util.spec_from_file_location('hd_manage',engine/'manage.py')
    manage=importlib.util.module_from_spec(spec);spec.loader.exec_module(manage)
    world=manage.prepare_archive(archive,build_dir/'world','Realmkeeper')
    if room_max not in (9000,16000):raise RuntimeError('Unreviewed disposable room capacity')
    if room_max!=9000:
        header=world/manage.SOURCE_DIR/'mtype.h';original=header.read_text(encoding='latin-1')
        updated,count=re.subn(r'(?m)^(#define[ \t]+RMAX[ \t]+)9000(?=[ \t]|$)',lambda m:m[1]+str(room_max),original)
        if count!=1:raise RuntimeError('Expected stock room capacity declaration')
        header.write_text(updated,encoding='latin-1')
    executable=manage.build(world,'gcc')
    source=executable.parent
    # Link the exact same objects used for frp.new; keep main.o's other symbols.
    main=build_dir/'native-main.o'
    subprocess.run(['objcopy','--redefine-sym','main=hd_unused_engine_main',str(source/'main.o'),str(main)],check=True)
    objects=sorted(p for p in source.glob('*.o') if p.name!='main.o')
    if len(objects)<30:raise RuntimeError('Incomplete native object set')
    out=build_dir/'world-load-probe'
    subprocess.run(['gcc','-m32','-std=gnu99','-O2','-Wall','-Wextra','-Werror','-I',str(source),str(HERE/'world_load_probe.c'),*(str(p) for p in objects),str(main),'-lm','-o',str(out)],check=True)
    if out.read_bytes()[:5]!=b'\x7fELF\x01':raise RuntimeError('Not ELF32')
    return out,source

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--engine',type=Path,required=True);p.add_argument('--archive',type=Path,required=True);p.add_argument('--build-dir',type=Path,required=True);p.add_argument('--room-max',type=int,choices=(9000,16000),default=9000)
    a=p.parse_args();out,source=build(a.engine.resolve(),a.archive.resolve(),a.build_dir.resolve(),a.room_max);print('WORLD_NATIVE_PROBE_BUILD_OK')

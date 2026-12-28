"""Source-only native pairing staging, requiring an audited private predecessor.
Never opens native saves, starts the MUD, or changes input files.
"""
import argparse
import re
import hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
# Account Native exact predecessor at merged #125.
PREDECESSOR={'account_native.c': 'e254565b7b9543387b5e2560ef2946636e4b99a4cb91ce85cdbd9cd67bdcacd6', 'account_native.h': '6561b7c5e985845c90ac246532d0abee6893ca3f50d37a484b0db8815551489f'}
def once(text,old,new):
    if text.count(old)!=1:raise ValueError("Native source anchor changed; review before staging.")
    return text.replace(old,new,1)
def regular(path):
    if path.is_symlink() or not path.is_file():raise ValueError(f"Not a regular source: {path.name}")
    return path.read_bytes()
def stage(source,output,number):
    source=source.resolve(strict=True);output=output.absolute()
    if output.exists() or output.is_symlink() or source in output.resolve().parents:raise ValueError("Require fresh output outside source")
    if not 267<=number<=299:raise ValueError("Choose a reviewed unused native command ID 267–299")
    for file in ("account_native.c","account_native.h"):
        original=regular(source/file)
        if hashlib.sha256(original).hexdigest()!=PREDECESSOR[file]:raise ValueError(f"Account-map predecessor differs: {file}")
    for name in ("native_pair.c","native_pair.h"):
        if (source/name).exists() or (source/name).is_symlink():raise ValueError("Pairing files already exist")
    global_code=regular(source/"global.c").decode("latin-1")
    tables=re.findall(r"(?ms)\bcmdlist\s*\[\s*\]\s*=\s*\{(.*?)^[ \t]*\};",global_code)
    if len(tables)!=1:raise ValueError("Expected one command table")
    entry=r'\{\s*"([^"\\]*)"\s*,\s*(-?\d+)\s*,\s*(\w+|0)\s*\}'
    if re.sub(r"[\s,]","",re.sub(entry,"",tables[0])):raise ValueError("Unexpected command entry")
    entries=re.findall(entry,tables[0])
    if any(abs(int(n))==number or name.startswith("weblink") or (len(name)>=4 and "weblink".startswith(name)) for name,n,_ in entries if name):raise ValueError("Command collision")
    anchor=re.search(r'\{\s*"exploration"\s*,\s*\d+\s*,\s*hd_map_native_command\s*\}',tables[0])
    if not anchor:raise ValueError("Reviewed authenticated account-map command not found")
    global_code=once(global_code,anchor.group(),anchor.group()+f',\n    {{ "weblink", {number}, hd_map_native_web_link }}')
    # Add declaration immediately after the native header; do not change
    # existing command handlers or table entries.
    global_code=once(global_code,'#include "mstruct.h"','#include "mstruct.h"\nextern int hd_map_native_web_link(creature *,cmd *);')
    make=regular(source/"Makefile").decode("latin-1")
    make,count=re.subn(r"(?m)^(OBJECTS\s*=.*\baccount_native\.o\b.*)$",r"\1 native_pair.o",make)
    if count!=1:raise ValueError("Reviewed native account-map object registration missing")
    make+="\naccount_native.o: native_pair.h\nnative_pair.o: native_pair.h\n"
    account=regular(ROOT/"deploy/account-map/account_native.c").replace(b"#define _GNU_SOURCE\n",b"#define _GNU_SOURCE\n#define HD_WEB_ACCOUNT_PAIRING 1\n",1)
    staged={"global.c":global_code.encode("latin-1"),"Makefile":make.encode("latin-1"),
        "account_native.c":account,"account_native.h":regular(ROOT/"deploy/account-map/account_native.h"),
        "native_pair.c":regular(HERE/"native_pair.c"),"native_pair.h":regular(HERE/"native_pair.h")}
    output.mkdir(mode=0o700)
    for name,data in staged.items():(output/name).write_bytes(data)
    (output/f"help.{number}").write_text("WEBLINK - Link your website account\n\nUsage: weblink <code from your own website account>\nUse only a code generated while signed into your own HollowDeep website account.\nReturn to the website and confirm your character. This does not change game login.\n")
    return staged
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--source",type=Path,required=True);parser.add_argument("--output",type=Path,required=True);parser.add_argument("--command-id",type=int,required=True)
    a=parser.parse_args();stage(a.source,a.output,a.command_id)

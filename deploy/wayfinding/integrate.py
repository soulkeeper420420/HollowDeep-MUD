#!/usr/bin/env python3
"""Exact-anchor source transform for a reviewed isolated HollowDeep source tree."""
from pathlib import Path
import argparse
def one(s,old,new):
    if s.count(old)!=1: raise ValueError("Expected one source anchor: "+old[:90])
    return s.replace(old,new,1)
def transform(command,help_source,make,talk=None):
    command=one(command,'int process_cmd(fd, cmnd)','''#include "native_wayfinding.inc"
int process_cmd(fd, cmnd)''')
    # Set the existing command-table index, then cross all existing checks.
    command=one(command,'\tif(match == 0) {\n', '''
    /* A native command or abbreviation always wins. Unknown commands may
       become a literal visible exit, dispatched as the existing go command. */
    if(match == 0) {
        for(c=0;cmdlist[c].cmdno;c++)
            if(cmdlist[c].cmdno==30 && !strcmp(cmdlist[c].cmdstr,"go")) {
                if(hd_way_rewrite_exit(Ply[fd].ply,cmnd)) { match=1; cmdno=c; }
                break;
            }
    }
\tif(match == 0) {\n''')
    help_source=one(help_source,'int help(creature *player, cmd *command)', '#include "native_help_suggest.inc"\n\nint help(creature *player, cmd *command)')
    anchor='    print(player->fd, found ? "Spell name not unique.\\n" : "No matching command or spell. Use help search <text>.\\n");'
    needle='spell_name' if 'spell_lookup:' in help_source else 'token[1]'
    only='spell_name != token[1]' if needle=='spell_name' else '0'
    help_source=one(help_source,anchor,anchor+'\n    if (!found) hd_way_help_suggest(player, '+needle+', '+only+');')
    # Make tracks explicit header dependencies without changing build flags.
    if 'native_wayfinding.inc' in make:raise ValueError('Already integrated')
    make += '\ncommand1.o: native_wayfinding.inc wayfinding_policy.h\nhollowdeep_help.o: native_help_suggest.inc wayfinding_policy.h\n'
    if talk is not None:
        talk=one(talk,'int talk(ply_ptr, cmnd)', '#include "native_fountain_healer.inc"\n\nint talk(ply_ptr, cmnd)')
        start=talk.index('int talk(ply_ptr, cmnd)')
        a,b=talk[:start],talk[start:]
        end=b.index('void talk_action(');body,tail=b[:end],b[end:]
        body=one(body,'\tF_CLR(ply_ptr, PHIDDN);','\tF_CLR(ply_ptr, PHIDDN);\n    if(hd_fountain_healer(ply_ptr,crt_ptr,cmnd))return 0;')
        talk=a+body+tail
        make+='\ncommand8.o: native_fountain_healer.inc\n'
        return command,help_source,make,talk
    return command,help_source,make
def main():
    ap=argparse.ArgumentParser();ap.add_argument('stage',type=Path);a=ap.parse_args()
    p=a.stage.resolve(strict=True)
    if not p.is_dir():raise ValueError('Not a source staging directory')
    paths=[p/'command1.c',p/'hollowdeep_help.c',p/'Makefile',p/'command8.c']
    outputs=transform(*(x.read_text() for x in paths))
    here=Path(__file__).resolve().parent
    headers=['native_wayfinding.inc','native_help_suggest.inc','wayfinding_policy.h','native_fountain_healer.inc']
    for n in headers:
        if (p/n).exists():raise ValueError('Existing destination '+n)
    for x,v in zip(paths,outputs):x.write_text(v)
    for n in headers:(p/n).write_bytes((here/n).read_bytes())
if __name__=='__main__':main()

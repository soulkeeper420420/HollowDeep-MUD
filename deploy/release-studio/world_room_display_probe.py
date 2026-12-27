#!/usr/bin/env python3
"""Private Room 1005 visible-runtime verification, not a commissioned probe.

Verify fresh command frames from a separately authorized, already-positioned
private inspection session. No connection addresses, credentials, account
creation, teleports, saves, player mutations, commands supplied by the web,
or production session factory are included. The real host adapter must prove
its session is private and drained while the ingress fence is held.
"""
from dataclasses import dataclass
import re
import struct

import native_validator as nv
import world_publish_transaction as tx
import world_room_pilot as pilot

MAX_FRAME = 64 * 1024
ROOM_NAME = 'Main Street'
SGR = re.compile(r'\x1b\[[0-9;]*m')
MARKER = pilot.ADDITION.decode('ascii')


@dataclass(frozen=True)
class ExpectedRoom:
    sha256: str
    description: str
    candidate: bool
    exits: tuple


def normalize(text):
    return ' '.join(text.split())


def visible_frame(frame):
    """Accept bounded printable native output with optional ANSI SGR colors.

    A transport must provide one complete command-response frame, not a
    concatenated history or partial segment. Unsupported terminal controls
    are rejected rather than interpreted into ambiguous visible text.
    """
    tx.require(isinstance(frame,str) and 0 < len(frame) <= MAX_FRAME,
               'Missing or oversized private runtime frame')
    text=SGR.sub('',frame).replace('\r\n','\n').replace('\r','\n')
    tx.require(all(c in ('\n','\t') or 32 <= ord(c) <= 126 for c in text),
               'Unsupported private terminal controls')
    return text


def expected_room(raw, candidate):
    """Extract the long description and named exits from an exact native record.

    The caller first checks the full approved original/candidate pair via the
    existing exact-room proof. This does not accept arbitrary room IDs.
    """
    c=nv.Cursor(raw)
    header=c.take(480)
    tx.require(struct.unpack_from('<h',header)[0]==pilot.RECORD
               and header[2:82].split(b'\0',1)[0]==ROOM_NAME.encode('ascii'),
               'Unexpected runtime room identity')
    count=c.count(2,'exit')
    tx.require(count==2,'Unexpected runtime exit count')
    exits=[]
    for _ in range(count):
        row=c.take(44)
        name=row[:20].split(b'\0',1)[0].decode('ascii')
        dest=struct.unpack_from('<h',row,20)[0]
        tx.require(name==name.strip() and name and all(32<=ord(ch)<=126 for ch in name)
                   and dest>0,'Invalid reviewed exit')
        exits.append((name,dest))
    tx.require(len({x[0].casefold() for x in exits})==2,'Ambiguous reviewed exit names')
    tx.require(c.count(0,'stored creature')==0 and c.count(0,'ground object')==0,
               'Unexpected stored runtime entities')
    c.take(c.count(4096,'short description'))
    raw_desc=c.take(c.count(4096,'long description'))
    tx.require(bool(raw_desc) and raw_desc.endswith(b'\0') and b'\0' not in raw_desc[:-1],
               'Invalid reviewed long description')
    desc=raw_desc[:-1].decode('ascii')
    tx.require(all(ch in ('\n','\r','\t') or 32<=ord(ch)<=126 for ch in desc),
               'Unexpected reviewed description controls')
    c.take(c.count(4096,'alternate description'))
    tx.require(c.pos==len(raw),'Unexpected runtime room trailing data')
    desc=normalize(desc)
    tx.require(desc.count(MARKER)==int(candidate),'Reviewed description marker differs')
    return ExpectedRoom(pilot.digest(raw),desc,candidate,tuple(sorted(exits)))


def verify_identity(frame, expected):
    lines=[line.strip() for line in visible_frame(frame).splitlines()]
    headings=[line for line in lines if line.startswith('ROOM CHECK #')]
    tx.require(headings==[f'ROOM CHECK #{pilot.RECORD}: {ROOM_NAME}'],
               'Private probe is not at Room 1005')
    exits=[]
    for line in lines:
        if not line.startswith('Exit '):
            continue
        m=re.fullmatch(r'Exit ([ -~]{1,19}) -> ([1-9][0-9]*)',line)
        tx.require(m is not None,'Incomplete or ambiguous private exit report')
        exits.append((m.group(1),int(m.group(2))))
    tx.require(tuple(sorted(exits))==expected.exits,'Private exit mapping differs from reviewed room')


def verify_look(frame, expected):
    text=visible_frame(frame)
    lines=[line.strip() for line in text.splitlines()]
    headings=[i for i,line in enumerate(lines)
              if line in (ROOM_NAME,f'{pilot.RECORD} - {ROOM_NAME}')]
    exits=[i for i,line in enumerate(lines) if line.startswith('Obvious exits:')]
    tx.require(len(headings)==len(exits)==1 and headings[0]<exits[0],
               'Long room display is missing or ambiguous')
    # The complete long description must occur between the title and the
    # visible exits. A correct marker elsewhere (chat, prompt, old history)
    # is not enough, and extra unrecognized content fails closed.
    desc=normalize(' '.join(lines[headings[0]+1:exits[0]]))
    tx.require(desc==expected.description,'Visible long description differs from review')
    tx.require(normalize(text).count(MARKER)==int(expected.candidate),
               'Visible description marker missing, duplicated or out of position')
    m=re.fullmatch(r'Obvious exits: ([ -~]{1,512})\.',lines[exits[0]])
    tx.require(m is not None,'Incomplete visible exit report')
    found=[] if m.group(1)=='none' else [x.strip().casefold() for x in m.group(1).split(',')]
    allowed={x[0].casefold() for x in expected.exits}
    tx.require(len(found)==len(set(found)) and set(found)<=allowed,
               'Unexpected visible exit names')
    return True


class RoomDisplayProbe:
    """Callable for RoomGate.verify_visible_room; no production factory default.

    session_factory must provide a context manager for a private, already
    authorized inspection session at Room 1005. exchange(command) returns
    exactly one fresh complete command response; leaving the context must
    close it. drained() independently verifies the probe and all other
    nonterminal native connections are gone. The only commands used are
    the read-only *rcheck here and look. No movement or save is performed.
    """
    def __init__(self, *, before, candidate, session_factory, drained):
        pilot.description_only(before,candidate)
        first=expected_room(before,False)
        second=expected_room(candidate,True)
        tx.require(first.exits==second.exits,'Reviewed exit mapping changed')
        self.rooms={first.sha256:first,second.sha256:second}
        self.session_factory=session_factory
        self.drained=drained

    def __call__(self,target,sha):
        tx.require(target==pilot.TARGET and isinstance(sha,str) and sha in self.rooms,
                   'Runtime probe target or hash not reviewed')
        tx.require(self.drained() is True,'Private probe requires a drained realm')
        room=self.rooms[sha]
        verified=False
        try:
            with self.session_factory() as session:
                verify_identity(session.exchange('*rcheck here'),room)
                verify_look(session.exchange('look'),room)
                verify_identity(session.exchange('*rcheck here'),room)
                verified=True
        finally:
            tx.require(self.drained() is True,'Private runtime session did not drain')
        tx.require(verified,'Private runtime evidence was not completed')
        return True

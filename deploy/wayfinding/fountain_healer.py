"""Read-only original healer placement plan for a reviewed Oceancrest fountain."""
import hashlib,re,struct
ROOM=1000;HEADER=480;EXIT=44;CREATURE=1184
EXITS={'north':1001,'east':1002,'south':1003,'west':1004,'hunttrail':8920,'academy':8971}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def text(b):return b.split(b'\0',1)[0]
def patch_fountain(raw,npc,expected_sha):
    need(re.fullmatch('[0-9a-f]{64}',expected_sha or '') and sha(raw)==expected_sha,'Fountain baseline drift')
    need(492<=len(raw)<=2*1024*1024 and struct.unpack_from('<h',raw,0)[0]==ROOM and text(raw[2:82])==b'Oceancrest Memorial Fountain','Wrong room')
    need(raw[96:104]==bytes(8) and not int.from_bytes(raw[184:192],'little')&((1<<21)|(1<<22)|(1<<24)|(1<<25)),'Hazard or level restriction')
    count=struct.unpack_from('<i',raw,HEADER)[0];need(count==len(EXITS),'Exit inventory differs')
    end=HEADER+4+count*EXIT;need(end+8<=len(raw),'Truncated exits')
    seen={}
    for i in range(count):
        pos=HEADER+4+i*EXIT
        key=text(raw[pos:pos+20]).decode('ascii')
        need(key not in seen,'Duplicate exit')
        seen[key]=struct.unpack_from('<h',raw,pos+20)[0]
    need(seen==EXITS,'Existing exit destinations differ')
    need(struct.unpack_from('<ii',raw,end)==(0,0),'Unexpected existing embedded creatures or items')
    pos=end+8
    for _ in range(3):
        need(pos+4<=len(raw),'Truncated text')
        n=struct.unpack_from('<i',raw,pos)[0];pos+=4
        need(0<=n<=65536 and pos+n<=len(raw),'Invalid text length')
        if n:need(raw[pos+n-1]==0,'Unterminated text')
        pos+=n
    need(pos==len(raw),'Unexpected trailing data')
    need(len(npc)==CREATURE and text(npc[:80])==b'Sister Veyra','Unexpected NPC record')
    # Zero existing NPCs verified. Only the monster count and one creature
    # with zero carried objects change; all other bytes remain identical.
    result=raw[:end]+struct.pack('<i',1)+npc+bytes(4)+raw[end+4:]
    need(result[:end]==raw[:end] and result[end+4+CREATURE+4:]==raw[end+4:],'Non-target bytes changed')
    return result

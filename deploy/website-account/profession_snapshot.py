"""Private generation-bound committed profession action totals."""
from map_snapshot import SnapshotError, identity_valid, current_identity, read_file, integer
from profile_snapshot import bounded

MAX_PROFESSION=512
FIELDS=("recorded","state","fishing","foraging","cooking")
LIMITS=(4102444800,3,0xffffffff,0xffffffff,0xffffffff)

def validate_profession(data):
    if not isinstance(data,dict) or set(data)!=set(FIELDS):raise SnapshotError("Invalid profession schema")
    for key,maximum in zip(FIELDS,LIMITS):bounded(data[key],maximum,int(key in ("recorded","state")))
    has_actions=any(data[k] for k in FIELDS[2:])
    if (data["state"]==1)!=has_actions:raise SnapshotError("Invalid profession state")
    return data

def decode_profession(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<MAX_PROFESSION or not raw.endswith(b"\n") or raw.count(b"\n")!=1:raise SnapshotError("Invalid profession record")
    parts=raw[:-1].split(b" ")
    if len(parts)!=6 or parts[0]!=b"HDPROFESSION1":raise SnapshotError("Invalid profession header")
    return validate_profession({k:integer(v,m) for k,v,m in zip(FIELDS,parts[1:],LIMITS)})

def profession_snapshot(dirfd,name,generation,native_uid):
    if not identity_valid(name,generation):raise SnapshotError("Invalid identity")
    current_identity(dirfd,name,generation,native_uid)
    try:raw=read_file(dirfd,generation+".profession",native_uid,MAX_PROFESSION)
    except FileNotFoundError:data=None
    else:data=decode_profession(raw)
    current_identity(dirfd,name,generation,native_uid)
    return data

def progress(actions):
    level=1
    while level<10 and actions>=5*level*(level+1)//2:level+=1
    return f"Level {level} (mastery) · {actions:,} successful actions" if level==10 else f"Level {level} · {actions:,}/{5*level*(level+1)//2} successful actions"

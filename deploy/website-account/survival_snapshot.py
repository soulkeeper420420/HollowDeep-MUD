"""Strict reader for committed native survival snapshots, not a tick simulator."""
from map_snapshot import SnapshotError, identity_valid, current_identity, read_file, integer
from profile_snapshot import bounded

MAX_SURVIVAL=512
FIELDS=("recorded","state","food","water","food_empty","water_empty","gather_wait")
LIMITS=(4102444800,4,3600,2700,900,900,180)

def validate_survival(data):
    if not isinstance(data,dict) or set(data)!=set(FIELDS):
        raise SnapshotError("Invalid survival schema")
    for key,maximum in zip(FIELDS,LIMITS):
        bounded(data[key],maximum,int(key in ("recorded","state")))
    if data["state"]!=1 and any(data[k] for k in FIELDS[2:]):
        raise SnapshotError("Unexpected reserves in unavailable snapshot")
    if data["food"] and data["food_empty"] or data["water"] and data["water_empty"]:
        raise SnapshotError("Invalid empty reserve duration")
    return data

def decode_survival(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<MAX_SURVIVAL or not raw.endswith(b"\n") or raw.count(b"\n")!=1:
        raise SnapshotError("Invalid survival record")
    parts=raw[:-1].split(b" ")
    if len(parts)!=8 or parts[0]!=b"HDSURVIVAL1":
        raise SnapshotError("Invalid survival header")
    return validate_survival({k:integer(v,m) for k,v,m in zip(FIELDS,parts[1:],LIMITS)})

def survival_snapshot(dirfd,name,generation,native_uid):
    if not identity_valid(name,generation):raise SnapshotError("Invalid identity")
    current_identity(dirfd,name,generation,native_uid)
    try:raw=read_file(dirfd,generation+".survival",native_uid,MAX_SURVIVAL)
    except FileNotFoundError:data=None
    else:data=decode_survival(raw)
    current_identity(dirfd,name,generation,native_uid)
    return data

def points(seconds,capacity):
    hundredths=seconds*1000//capacity
    return "<0.01" if seconds and not hundredths else f"{hundredths//100}.{hundredths%100:02d}"

def reserve_text(seconds,capacity,empty):
    condition=("critical" if empty==900 else f"empty; {(900-empty)//60}m {(900-empty)%60:02d}s grace") if not seconds else ("low" if seconds<=capacity//4 else "normal")
    return f"{points(seconds,capacity)}/10 ({condition})"

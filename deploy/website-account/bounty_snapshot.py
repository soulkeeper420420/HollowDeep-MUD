"""Bounded self-only native bounty summary; no raw player files."""
from map_snapshot import (SnapshotError, identity_valid, current_identity, read_file,
                          integer, label, valid_label)
from profile_snapshot import bounded

MAX_BOUNTY = 512
FIELDS = ("recorded", "completed", "reputation", "active_id", "progress", "required")
LIMITS = (4102444800, 0xffffffff, 0xffffffff, 9, 255, 255)

def validate_bounty(data):
    if not isinstance(data, dict) or set(data) != {*FIELDS, "rank", "title"}:
        raise SnapshotError("Invalid bounty schema")
    for key, limit in zip(FIELDS, LIMITS):
        bounded(data[key], limit, int(key == "recorded"))
    if data["reputation"] < data["completed"] or (not data["completed"] and data["reputation"]):
        raise SnapshotError("Invalid claims")
    expected_rank = ("Applicant" if not data["completed"] else "Warden" if data["reputation"] >= 150
                     else "Veteran" if data["reputation"] >= 75 else "Hunter" if data["reputation"] >= 30
                     else "Tracker" if data["reputation"] >= 10 else "Novice")
    if data["rank"] != expected_rank:
        raise SnapshotError("Invalid guild rank")
    if data["active_id"]:
        if not 0 < data["required"] or data["progress"] > data["required"] or not valid_label(data["title"], 80):
            raise SnapshotError("Invalid active contract")
    elif data["progress"] or data["required"] or data["title"] != "":
        raise SnapshotError("Unexpected active contract")
    return data

def decode_bounty(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) < MAX_BOUNTY or not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise SnapshotError("Invalid bounty record")
    parts = raw[:-1].split(b" ")
    if len(parts) != 9 or parts[0] != b"HDBOUNTY1":
        raise SnapshotError("Invalid bounty header")
    data = {key: integer(value, limit) for key, value, limit in zip(FIELDS, parts[1:7], LIMITS)}
    data["rank"] = label(parts[7], 16)
    data["title"] = "" if parts[8] == b"-" else label(parts[8], 80)
    return validate_bounty(data)

def bounty_snapshot(dirfd, name, generation, native_uid):
    if not identity_valid(name, generation):
        raise SnapshotError("Invalid identity")
    current_identity(dirfd, name, generation, native_uid)
    try:
        raw = read_file(dirfd, generation + ".bounty", native_uid, MAX_BOUNTY)
    except FileNotFoundError:
        value = None
    else:
        value = decode_bounty(raw)
    current_identity(dirfd, name, generation, native_uid)
    return value

"""Bounded self-only native bounty summary; no raw player files."""
from map_snapshot import (SnapshotError, identity_valid, current_identity, read_file,
                          integer, label, valid_label)
from profile_snapshot import bounded

MAX_BOUNTY = 512
FIELDS = ("recorded", "completed", "reputation", "active_id", "progress", "required")
LIMITS = (4102444800, 0xffffffff, 0xffffffff, 9, 255, 255)
FACTIONS = (
    ("Brownhaven", "Brownhaven Ward", "Town Square", "brownhaven",
     (("lantern", "Brownhaven Lantern Cloak"), ("havenring", "Brownhaven Watch Ring"))),
    ("Oceancrest", "Oceancrest Tidewatch", "Oceancrest Memorial Fountain", "oceancrest",
     (("saltwatch", "Oceancrest Saltwatch Mantle"), ("tidering", "Oceancrest Tide Ring"))),
    ("Kista", "Kista Trailwardens", "Kista Stables and Exercise Yard", "kista",
     (("trailguard", "Kista Trailguard Cloak"), ("ridgering", "Kista Ridge Ring"))),
)
RANKS = ("Visitor", "Recognized", "Trusted", "Honored", "Venerated", "Paragon")
THRESHOLDS = (0, 1, 10, 20, 50, 100)
REWARD_THRESHOLDS = (10, 20)

def faction_rank(points):
    bounded(points, 0xffffffff)
    i = max(i for i, threshold in enumerate(THRESHOLDS) if points >= threshold)
    return RANKS[i], THRESHOLDS[i + 1] if i + 1 < len(THRESHOLDS) else None

def validate_factions(data):
    points, redeemed = data["standing"], data["redeemed"]
    if not isinstance(points, list) or len(points) != 3:
        raise SnapshotError("Invalid regional standings")
    for point in points:
        bounded(point, 0xffffffff)
    bounded(redeemed, 63)
    if sum(points) > data["reputation"]:
        raise SnapshotError("Regional standing exceeds global reputation")
    for i in range(6):
        if redeemed & (1 << i) and points[i // 2] < REWARD_THRESHOLDS[i % 2]:
            raise SnapshotError("Invalid regional redemption")


def validate_bounty(data):
    base = {*FIELDS, "rank", "title"}
    if not isinstance(data, dict) or set(data) not in (base, base | {"standing", "redeemed"}):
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
    if "standing" in data:
        validate_factions(data)
    return data

def decode_bounty(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) < MAX_BOUNTY or not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise SnapshotError("Invalid bounty record")
    parts = raw[:-1].split(b" ")
    v1 = len(parts) == 9 and parts[0] == b"HDBOUNTY1"
    v2 = len(parts) == 13 and parts[0] == b"HDBOUNTY2"
    if not (v1 or v2):
        raise SnapshotError("Invalid bounty header")
    data = {key: integer(value, limit) for key, value, limit in zip(FIELDS, parts[1:7], LIMITS)}
    data["rank"] = label(parts[7], 16)
    data["title"] = "" if parts[8] == b"-" else label(parts[8], 80)
    if v2:
        data["standing"] = [integer(x, 0xffffffff) for x in parts[9:12]]
        data["redeemed"] = integer(parts[12], 63)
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

"""Website-only connection to the confined native map broker."""
import os
import socket
import stat
import struct
from pathlib import Path
from map_snapshot import identity_valid, validate_graph
from profile_snapshot import validate_profile, MAX_PROFILE
from bounty_snapshot import validate_bounty, MAX_BOUNTY
from survival_snapshot import validate_survival, MAX_SURVIVAL
from profession_snapshot import validate_profession, MAX_PROFESSION
from map_wire import MAX_REQUEST, MAX_REPLY, send_frame, read_frame

def _fetch(path, native_uid, group_gid, character, generation, version):
    if not identity_valid(character, generation) or native_uid <= 0 or native_uid == os.geteuid():
        return {"status": "unavailable"}
    try:
        path = Path(path)
        parent = path.parent.lstat()
        info = path.lstat()
        if not path.is_absolute() or not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o022:
            raise ValueError("Unsafe socket directory")
        if not stat.S_ISSOCK(info.st_mode) or (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) != (native_uid, group_gid, 0o660):
            raise ValueError("Unsafe socket")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(2.5)
            conn.connect(str(path))
            _, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
            # The listening socket is created by root systemd; the native UID
            # is also permitted for a privately controlled replay fixture.
            if uid not in (0, native_uid):
                raise ValueError("Unexpected socket peer")
            send_frame(conn, {"v": version, "character": character, "generation": generation}, MAX_REQUEST)
            result = read_frame(conn, {1: MAX_REPLY, 2: MAX_PROFILE, 3: MAX_BOUNTY, 4: MAX_SURVIVAL, 5: MAX_PROFESSION}[version])
        key = {1: "graph", 2: "profile", 3: "bounty", 4: "survival", 5: "profession"}[version]
        if isinstance(result, dict) and set(result) == {"status", key} and result["status"] == "ok":
            return {"status": "ok", key: {1: validate_graph, 2: validate_profile, 3: validate_bounty, 4: validate_survival, 5: validate_profession}[version](result[key])}
        if isinstance(result, dict) and set(result) == {"status"} and result["status"] in (("not-current", "unavailable", "not-recorded") if version != 1 else ("not-current", "unavailable")):
            return result
    except (OSError, ValueError, RecursionError):
        pass
    return {"status": "unavailable"}


def fetch_map(path, native_uid, group_gid, character, generation):
    return _fetch(path, native_uid, group_gid, character, generation, 1)


def fetch_profile(path, native_uid, group_gid, character, generation):
    return _fetch(path, native_uid, group_gid, character, generation, 2)


def fetch_bounty(path, native_uid, group_gid, character, generation):
    return _fetch(path, native_uid, group_gid, character, generation, 3)


def fetch_survival(path,native_uid,group_gid,character,generation):
    return _fetch(path,native_uid,group_gid,character,generation,4)


def fetch_profession(path,native_uid,group_gid,character,generation):
    return _fetch(path,native_uid,group_gid,character,generation,5)

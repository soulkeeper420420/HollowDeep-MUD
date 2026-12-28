#!/usr/bin/env python3
"""Native-UID, read-only broker. Production accepts only a systemd Unix socket."""
import argparse
import os
import socket
import struct
from map_snapshot import (SnapshotError, RetiredLink, open_map_dir, snapshot, identity_valid)
from profile_snapshot import profile_snapshot
from bounty_snapshot import bounty_snapshot
from survival_snapshot import survival_snapshot
from profession_snapshot import profession_snapshot
from map_wire import MAX_REQUEST, MAX_REPLY, read_frame, send_frame

def serve_connection(conn, dirfd, native_uid, website_uid):
    if native_uid == website_uid or native_uid <= 0 or website_uid <= 0:
        return
    conn.settimeout(2.0)
    try:
        _, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
        if uid != website_uid:
            return
        request = read_frame(conn, MAX_REQUEST)
        if not isinstance(request, dict) or set(request) != {"v", "character", "generation"} or type(request["v"]) is not int or request["v"] not in (1,2,3,4,5) or not identity_valid(request["character"], request["generation"]):
            raise ValueError("Invalid request")
        try:
            reader = {1: snapshot, 2: profile_snapshot, 3: bounty_snapshot, 4: survival_snapshot, 5: profession_snapshot}[request["v"]]
            data = reader(dirfd, request["character"], request["generation"], native_uid)
        except RetiredLink:
            result = {"status": "not-current"}
        except (OSError, SnapshotError):
            result = {"status": "unavailable"}
        else:
            if request["v"] in (2,3,4,5):
                key = {2: "profile", 3: "bounty", 4: "survival", 5: "profession"}[request["v"]]
                result = {"status": "not-recorded"} if data is None else {"status": "ok", key: data}
            else:
                result = {"status": "ok", "graph": data}
        send_frame(conn, result, MAX_REPLY)
    except (OSError, ValueError, UnicodeError, RecursionError):
        # Never log or echo supplied character names, opaque generations, or data.
        return

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--maps", required=True)
    ap.add_argument("--website-uid", required=True, type=int)
    args = ap.parse_args()
    native_uid = os.geteuid()
    if native_uid <= 0 or args.website_uid <= 0 or args.website_uid == native_uid:
        raise SystemExit("Require distinct non-root identities")
    if os.environ.get("LISTEN_PID") != str(os.getpid()) or os.environ.get("LISTEN_FDS") != "1":
        raise SystemExit("Require exact systemd socket activation")
    listener = socket.socket(fileno=3)
    if listener.family != socket.AF_UNIX or listener.type != socket.SOCK_STREAM or not listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN):
        raise SystemExit("Require Unix stream listening socket")
    dirfd = open_map_dir(args.maps, native_uid)
    try:
        while True:
            conn, _ = listener.accept()
            with conn:
                serve_connection(conn, dirfd, native_uid, args.website_uid)
    finally:
        os.close(dirfd)
        listener.close()

if __name__ == "__main__":
    main()

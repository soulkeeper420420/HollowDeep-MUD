"""Bounded local-only wire protocol; no identifiers in browser-facing URLs."""
import json
import struct
import time

MAX_REQUEST = 128
MAX_REPLY = 4 * 1024 * 1024

def read_exact(conn, length, deadline):
    chunks = bytearray()
    while len(chunks) < length:
        remaining=deadline-time.monotonic()
        if remaining<=0:raise TimeoutError("Frame deadline expired")
        conn.settimeout(remaining)
        chunk = conn.recv(length - len(chunks))
        if not chunk:
            raise ValueError("Incomplete frame")
        chunks.extend(chunk)
    return bytes(chunks)

def read_frame(conn, limit):
    timeout=conn.gettimeout()
    deadline=time.monotonic()+min(timeout if timeout is not None else 2.5,2.5)
    size = struct.unpack("!I", read_exact(conn, 4,deadline))[0]
    if not 0 < size <= limit:
        raise ValueError("Frame size rejected")
    raw = read_exact(conn, size,deadline)
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)

def send_frame(conn, payload, limit):
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")
    if not 0 < len(raw) <= limit:
        raise ValueError("Frame size rejected")
    conn.sendall(struct.pack("!I", len(raw)) + raw)

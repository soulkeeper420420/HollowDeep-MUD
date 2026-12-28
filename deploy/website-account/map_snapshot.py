"""Strict read-only decoder for the native HDID1/HDMAP1 discovery files."""
import hmac
import os
import re
import stat
from collections import deque
from pathlib import Path

MAX_BYTES = 4 * 1024 * 1024
MAX_ROOMS = 4096
MAX_LINKS = 16000
ID = re.compile(r"[A-Za-z]{3,19}\Z", re.ASCII)
KEY = re.compile(r"[a-f0-9]{32}\Z", re.ASCII)
NUMBER = re.compile(rb"(?:0|[1-9][0-9]{0,9})\Z")
HEX = re.compile(rb"[a-f0-9]+\Z")
class SnapshotError(ValueError):
    pass
class RetiredLink(SnapshotError):
    pass

def identity_valid(name, generation):
    return isinstance(name, str) and isinstance(generation, str) and bool(ID.fullmatch(name) and KEY.fullmatch(generation))

def integer(value, maximum=0xffffffff):
    if not NUMBER.fullmatch(value):
        raise SnapshotError("Invalid number")
    number = int(value)
    if number > maximum:
        raise SnapshotError("Out of range")
    return number

def label(value, maximum):
    if not value or len(value) % 2 or len(value) >= maximum * 2 or not HEX.fullmatch(value):
        raise SnapshotError("Invalid label")
    raw = bytes.fromhex(value.decode("ascii"))
    if any(c < 32 or c >= 127 for c in raw):
        raise SnapshotError("Invalid label")
    return raw.decode("ascii")

def valid_label(value, maximum):
    return isinstance(value, str) and 0 < len(value) < maximum and all(32 <= ord(c) < 127 for c in value)

def valid_id(value):
    return type(value) is int and 1 <= value <= 32767

def validate_graph(graph):
    if not isinstance(graph, dict) or set(graph) != {"revision", "rooms", "links"}:
        raise SnapshotError("Invalid graph")
    rev, rooms, links = graph["revision"], graph["rooms"], graph["links"]
    if type(rev) is not int or not 0 <= rev <= 0xffffffff or not isinstance(rooms, list) or not isinstance(links, list):
        raise SnapshotError("Invalid graph")
    if len(rooms) > MAX_ROOMS or len(links) > MAX_LINKS or (not rev and (rooms or links)):
        raise SnapshotError("Invalid bounds")
    known = set()
    for row in rooms:
        if not isinstance(row, dict) or set(row) != {"id", "name"} or not valid_id(row["id"]) or not valid_label(row["name"], 80) or row["id"] in known:
            raise SnapshotError("Invalid room")
        known.add(row["id"])
    edges = set()
    for row in links:
        if not isinstance(row, dict) or set(row) != {"from", "to", "direction"}:
            raise SnapshotError("Invalid link")
        a, b, direction = row["from"], row["to"], row["direction"]
        if not valid_id(a) or not valid_id(b) or a == b or a not in known or b not in known or not valid_label(direction, 20):
            raise SnapshotError("Invalid link")
        key = (a, b, direction)
        if key in edges:
            raise SnapshotError("Duplicate link")
        edges.add(key)
    return graph

def decode_graph(data):
    if not isinstance(data, bytes) or not data or len(data) >= MAX_BYTES or not data.endswith(b"\n"):
        raise SnapshotError("Invalid snapshot")
    rows = data[:-1].split(b"\n")
    if any(not row or len(row) >= 255 for row in rows):
        raise SnapshotError("Invalid record size")
    header = rows[0].split(b" ")
    if len(header) != 4 or header[0] != b"HDMAP1":
        raise SnapshotError("Invalid header")
    rev, nr, nl = integer(header[1]), integer(header[2], MAX_ROOMS), integer(header[3], MAX_LINKS)
    if len(rows) != 1 + nr + nl:
        raise SnapshotError("Invalid count")
    rooms, links = [], []
    for record in rows[1:1+nr]:
        p = record.split(b" ")
        if len(p) != 3 or p[0] != b"R":
            raise SnapshotError("Invalid room")
        rooms.append({"id": integer(p[1], 32767), "name": label(p[2], 80)})
    for record in rows[1+nr:]:
        p = record.split(b" ")
        if len(p) != 4 or p[0] != b"L":
            raise SnapshotError("Invalid link")
        links.append({"from": integer(p[1], 32767), "to": integer(p[2], 32767), "direction": label(p[3], 20)})
    return validate_graph({"revision": rev, "rooms": rooms, "links": links})

def open_map_dir(directory, native_uid):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != native_uid or info.st_mode & 0o077:
        os.close(fd)
        raise SnapshotError("Unsafe map directory")
    return fd

def read_file(dirfd, filename, native_uid, maximum):
    fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=dirfd)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != native_uid or info.st_nlink != 1 or info.st_mode & 0o077 or not 0 <= info.st_size < maximum:
            raise SnapshotError("Unsafe snapshot")
        with os.fdopen(os.dup(fd), "rb") as stream:
            result = stream.read(maximum)
        after = os.fstat(fd)
        if len(result) != info.st_size or len(result) >= maximum or after.st_size != info.st_size or after.st_mtime_ns != info.st_mtime_ns:
            raise SnapshotError("Snapshot changed")
        return result
    finally:
        os.close(fd)

def current_identity(dirfd, name, generation, native_uid):
    try:
        raw = read_file(dirfd, "id-" + name.lower(), native_uid, 41)
    except FileNotFoundError as exc:
        raise RetiredLink("Character generation unavailable") from exc
    expected = b"HDID1 " + generation.encode("ascii") + b"\n\n"
    if len(raw) != 40 or raw[:6] != b"HDID1 " or raw[-2:] != b"\n\n" or not KEY.fullmatch(raw[6:38].decode("ascii", errors="replace")):
        raise SnapshotError("Invalid generation record")
    if not hmac.compare_digest(raw, expected):
        raise RetiredLink("Character generation changed")

def snapshot(dirfd, name, generation, native_uid):
    if not identity_valid(name, generation):
        raise SnapshotError("Invalid identity")
    current_identity(dirfd, name, generation, native_uid)
    try:
        raw = read_file(dirfd, generation + ".map", native_uid, MAX_BYTES)
    except FileNotFoundError:
        graph = {"revision": 0, "rooms": [], "links": []}
    else:
        graph = decode_graph(raw)
    # Native replacement/retirement during a read must never reveal the old graph.
    current_identity(dirfd, name, generation, native_uid)
    return graph

def known_route(graph, start, end):
    """Shortest confirmed directional route. Never infer a reverse edge."""
    ids = {room["id"] for room in graph["rooms"]}
    if start not in ids or end not in ids:
        return None
    if start == end:
        return []
    adjacent = {i: [] for i in ids}
    for edge in graph["links"]:
        adjacent[edge["from"]].append(edge)
    queue, seen, previous = deque([start]), {start}, {}
    while queue:
        at = queue.popleft()
        for edge in adjacent[at]:
            to = edge["to"]
            if to in seen:
                continue
            seen.add(to)
            previous[to] = edge
            if to == end:
                result = []
                while to != start:
                    edge = previous[to]
                    result.append(edge)
                    to = edge["from"]
                return result[::-1]
            queue.append(to)
    return None

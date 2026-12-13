"""Export only guild tags, leaders and current character names."""
import json
import os
import re
import stat
from pathlib import Path

def roster(raw):
    lines = iter(raw.splitlines())
    head = next(lines).split()
    if head[0] != 'HOLLOWDEEP_CLANS' or head[1] not in ('1','2','3','4','5'):
        raise ValueError('unknown format')
    if len(head) != (7 if head[1] == '1' else 8) or not all(x.isdigit() for x in head[2:]):
        raise ValueError('invalid header')
    count, size = map(int, head[4:6])
    if count > 24 or size > 192:
        raise ValueError('invalid counts')
    groups = []
    seen = set()
    for _ in range(count):
        fields = next(lines).split()
        tag, leader = fields[:2]
        if len(fields) != (7 if int(head[1]) >= 3 else 5) or not re.fullmatch('[a-z][a-z0-9]{2,15}', tag) or any(g['tag'] == tag for g in groups):
            raise ValueError('invalid guild')
        groups.append(dict(tag=tag, leader=leader, members=[]))
    for _ in range(size):
        index, name = next(lines).split()
        if not index.isdigit() or int(index) >= count or name in seen or not re.fullmatch('[A-Z][a-z]{2,18}', name):
            raise ValueError('invalid member')
        groups[int(index)]['members'].append(name)
        seen.add(name)
    for g in groups:
        if g['leader'] not in g['members'] or len(g['members']) > 16:
            raise ValueError('invalid roster')
        g['members'].sort()
    return sorted(groups, key=lambda g: g['tag'])

def export(source, dest):
    if not source.parent.is_dir():
        raise RuntimeError('missing game data directory')
    try:
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        data = []
    else:
        with os.fdopen(fd, 'rb') as f:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError('invalid file')
            raw = f.read(262145)
            if len(raw) > 262144:
                raise ValueError('oversized')
            data = roster(raw.decode('ascii'))
    temp = dest.with_suffix('.tmp')
    temp.unlink(missing_ok=True)
    with temp.open('x') as f:
        json.dump(data, f)
    temp.replace(dest)

if __name__ == '__main__':
    export(Path('/srv/hollowdeep/world/hollowdeep-data/clans.db'),
           Path('/run/hollowdeep-directory/guilds.json'))

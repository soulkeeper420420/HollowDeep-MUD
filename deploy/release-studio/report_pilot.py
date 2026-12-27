#!/usr/bin/env python3
"""Fixed-capability REPORT pilot: no request-supplied paths, config or shell."""
import grp, os, pwd, stat
from contextlib import ExitStack
from pathlib import Path
from publish_help import dirfd
from worker import run

TARGET='help.242'
HELP=Path('/srv/hollowdeep/world/help')
WEB=Path('/var/www/hollowdeep/app/hollowdeep-release-studio')
BACKUPS=Path('/var/lib/hollowdeep-report-publisher/backups')
RUNTIME=Path('/run/hollowdeep-report-publisher')
FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW

def pin_path(path,owners,private=False):
    """Open each component without following links; validate the actual opened inode."""
    path=Path(path)
    if not path.is_absolute() or '..' in path.parts:raise ValueError('Invalid absolute directory')
    fd=os.open('/',FLAGS);current=Path('/')
    try:
        for part in path.parts[1:]:
            new=os.open(part,FLAGS,dir_fd=fd);os.close(fd);fd=new;current=current/part
            s=os.fstat(fd)
            expected=owners.get(current,0)
            if s.st_uid!=expected or s.st_mode&0o022:raise ValueError('Unexpected directory owner or permission: '+str(current))
        if private and stat.S_IMODE(os.fstat(fd).st_mode)!=0o700:raise ValueError('Backup directory is not private')
        return fd
    except BaseException:
        os.close(fd);raise

def main():
    if os.geteuid()!=0:raise SystemExit('Operator-controlled service only')
    game=pwd.getpwnam('hollowdeep');web=pwd.getpwnam('www-data')
    with ExitStack() as stack:
        def opened(path,owners,private=False):
            fd=pin_path(path,owners,private);stack.callback(os.close,fd);return fd
        # Pin the game-owned path inside the service's read-only mount namespace.
        # Never change game directory or file ownership to enable the pilot.
        hf=opened(HELP,{HELP.parent:game.pw_uid,HELP:game.pw_uid})
        staging=opened(WEB/'staging',{WEB/'staging':web.pw_uid})
        requests=opened(WEB/'requests',{WEB/'requests':web.pw_uid})
        results=opened(WEB/'results',{})
        backup=opened(BACKUPS,{},True)
        run({'enabled':True,'allowlist':[TARGET],'help_directory':hf,'staging_directory':staging,
             'requests_directory':requests,'results_directory':results,'backup_directory':backup,
             'live_owner':(game.pw_uid,game.pw_gid)})
if __name__=='__main__':main()

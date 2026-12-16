#!/usr/bin/env python3
"""Install the staff workspace on the reviewed official website only."""
import argparse
import fcntl
import os
from pathlib import Path
import stat
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linode-browser"))
from publish import capture, publish_file, replace_once, run

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ADMIN = Path("/var/www/hollowdeep/public/admin")
PRIVATE = Path("/var/www/hollowdeep/app/hollowdeep-admin-staff")
DASHBOARD = ADMIN / "dashboard.php"
HOME = Path("/var/www/hollowdeep/public/hollowdeep-site/index.php")
HOME_ANCHOR = '<a href="/browser-play/">Play in your browser with your HollowDeep character.</a>'
HOME_LINK = '<a href="/admin/dashboard.php">Admin Panel</a>'
PAGE = ADMIN / "staff-tools.php"
LINK = '<p><a href="/admin/staff-tools.php">Staff Operations</a></p>'


def existing(path):
    try:
        attrs = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(attrs.st_mode) or attrs.st_uid != 0 or attrs.st_mode & 0o022:
        raise RuntimeError(f"Unexpected file owner, permissions or type: {path}")
    return path.read_text(), attrs


def dashboard_update(text):
    if "require_admin()" not in text:
        raise RuntimeError("The existing dashboard authorization guard changed.")
    if LINK in text:
        return text
    return replace_once(text, "page_end();", f"echo '{LINK}';\npage_end();")


def home_update(text):
    # Link to the existing authenticated dashboard, not an unauthenticated tool.
    if HOME_LINK in text:
        return text
    return replace_once(text, HOME_ANCHOR, HOME_ANCHOR + " · " + HOME_LINK)


def same_snapshot(path, previous):
    current = existing(path)
    if (current is None) != (previous is None):
        return False
    if current is None:
        return True
    return (current[0] == previous[0] and
            (current[1].st_dev, current[1].st_ino, current[1].st_mtime_ns, current[1].st_mode) ==
            (previous[1].st_dev, previous[1].st_ino, previous[1].st_mtime_ns, previous[1].st_mode))


def smoke():
    for host in ("hollowdeepmud.com", "www.hollowdeepmud.com"):
        public = capture("curl", "-fsS", "--max-time", "8", "--resolve",
                         f"{host}:443:127.0.0.1", f"https://{host}/")
        if HOME_LINK not in public:
            raise RuntimeError("Public Admin Panel link was not found.")
        status = capture("curl", "-sS", "--max-time", "8", "--resolve",
                         f"{host}:443:127.0.0.1", "-o", "/dev/null", "-w", "%{http_code}",
                         f"https://{host}/admin/dashboard.php")
        if status != "303":
            raise RuntimeError("Existing admin dashboard must still require sign-in.")
        for query in ("", "?asset=css", "?asset=js"):
            status = capture("curl", "-sS", "--max-time", "8", "--resolve",
                             f"{host}:443:127.0.0.1", "-o", "/dev/null", "-w", "%{http_code}",
                             f"https://{host}/admin/staff-tools.php{query}")
            if status != "303":
                raise RuntimeError(f"Expected existing sign-in redirect for {host}{query}, got {status}")


def install(commit):
    if os.geteuid() != 0 or "172.233.176.81/" not in capture("ip", "-o", "addr", "show"):
        raise RuntimeError("Run on the authorized HollowDeep website host as root.")
    if capture("git", "-C", REPO, "rev-parse", "HEAD") != commit or capture("git", "-C", REPO, "status", "--porcelain"):
        raise RuntimeError("Use a clean checkout of the reviewed commit.")
    for path in (ADMIN, PRIVATE.parent, HOME.parent):
        attrs = path.lstat()
        if not stat.S_ISDIR(attrs.st_mode) or attrs.st_uid != 0 or attrs.st_mode & 0o022:
            raise RuntimeError(f"Unexpected directory owner or permissions: {path}")
    pid = capture("systemctl", "show", "-p", "MainPID", "--value", "hollowdeep.service")
    if not pid.isdecimal() or pid == "0":
        raise RuntimeError("The live native MUD is not running.")
    if not PRIVATE.exists() and not PRIVATE.is_symlink():
        PRIVATE.mkdir(mode=0o755)
    attrs = PRIVATE.lstat()
    if not stat.S_ISDIR(attrs.st_mode) or attrs.st_uid != 0 or attrs.st_mode & 0o022:
        raise RuntimeError("Unexpected private staff assets directory.")
    assets = {PRIVATE / name: (HERE / name).read_text() for name in ("staff-tools.mjs", "staff-tools.css")}
    files = {**assets, PAGE: (HERE / PAGE.name).read_text()}
    before = {path: existing(path) for path in (*files, DASHBOARD, HOME)}
    if before[DASHBOARD] is None:
        raise RuntimeError("Existing administrator dashboard not found.")
    files[DASHBOARD] = dashboard_update(before[DASHBOARD][0])
    if before[HOME] is None:
        raise RuntimeError("Existing public homepage not found.")
    files[HOME] = home_update(before[HOME][0])
    # Validate both proposed PHP pages before touching the website.
    with tempfile.TemporaryDirectory(prefix="hollowdeep-staff-lint-") as temp:
        for path in (PAGE, DASHBOARD, HOME):
            staged = Path(temp) / path.name
            staged.write_text(files[path])
            run("php", "-l", staged)
    backup = Path(tempfile.mkdtemp(prefix="hollowdeep-staff-backup-", dir="/root"))
    backup.chmod(0o700)
    for path, old in before.items():
        if old:
            saved = backup / path.name
            saved.write_text(old[0])
            saved.chmod(0o600)
    changed = []
    try:
        for path, contents in files.items():
            old = before[path]
            if not same_snapshot(path, old):
                raise RuntimeError(f"Live file changed during preparation: {path}")
            if old and old[0] == contents:
                continue
            publish_file(path, contents, old[1] if old else None)
            changed.append(path)
        run("php", "-l", PAGE)
        run("php", "-l", DASHBOARD)
        run("php", "-l", HOME)
        smoke()
        if pid != capture("systemctl", "show", "-p", "MainPID", "--value", "hollowdeep.service"):
            raise RuntimeError("Native game process changed during website publication.")
        print(f"Staff Operations website installed; native PID unchanged. Private backup: {backup}")
    except BaseException:
        for path in reversed(changed):
            old = before[path]
            if old:
                publish_file(path, old[0], old[1])
            else:
                path.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", help="Reviewed checkout commit SHA")
    args = parser.parse_args()
    with open("/run/lock/hollowdeep-browser-update", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        install(args.commit)

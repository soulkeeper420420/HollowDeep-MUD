#!/usr/bin/env python3
"""Publish the atlas to the HollowDeep Admin Control Center."""
import fcntl
import grp
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linode-browser"))
from publish import capture, publish_file, replace_once, run

HERE = Path(__file__).resolve().parent
ADMIN = Path("/var/www/hollowdeep/public/admin")
PRIVATE = Path("/var/www/hollowdeep/app/hollowdeep-admin-atlas")
DATA = Path("/var/lib/hollowdeep-atlas")
SYSTEMD = Path("/etc/systemd/system")
TIMER = "hollowdeep-atlas.timer"
SERVICE = "hollowdeep-atlas.service"
PAGE = ADMIN / "world-atlas.php"
DASHBOARD = ADMIN / "dashboard.php"
LINK = '<a href="/admin/world-atlas.php">World Atlas</a>'


def existing_file(path):
    if not path.exists() and not path.is_symlink():
        return None
    attrs = path.lstat()
    if path.is_symlink() or not path.is_file() or attrs.st_uid != 0 or attrs.st_mode & 0o022:
        raise RuntimeError(f"Unexpected file owner or type: {path}")
    return path.read_text(), attrs


def smoke():
    for host in ("hollowdeepmud.com", "www.hollowdeepmud.com"):
        for query in ("", "?room=2002", "?asset=js", "?asset=css"):
            code = capture("curl", "-sS", "--max-time", "8", "--resolve", f"{host}:443:127.0.0.1",
                           "-o", "/dev/null", "-w", "%{http_code}", f"https://{host}/admin/world-atlas.php{query}")
            if code != "303":
                raise RuntimeError(f"Expected sign-in redirect for {host}{query}, got {code}.")


def install():
    if os.geteuid() != 0 or "172.233.176.81/" not in capture("ip", "-o", "addr", "show"):
        raise RuntimeError("Run on the authorized HollowDeep Linode as root.")
    pid = capture("systemctl", "show", "-p", "MainPID", "--value", "hollowdeep.service")
    if not pid.isdecimal() or pid == "0":
        raise RuntimeError("The live MUD is not running.")
    for path, owner, group, mode in ((PRIVATE, "root", "root", 0o755),
                                     (DATA, "hollowdeep", "www-data", 0o2750)):
        if not path.exists() and not path.is_symlink():
            run("install", "-d", "-o", owner, "-g", group, "-m", f"{mode:o}", path)
        attrs = path.lstat()
        if (path.is_symlink() or not path.is_dir() or attrs.st_uid != pwd.getpwnam(owner).pw_uid
                or attrs.st_gid != grp.getgrnam(group).gr_gid or attrs.st_mode & 0o7777 != mode):
            raise RuntimeError(f"Unexpected directory permissions: {path}")

    files = {PRIVATE / name: (HERE / name).read_text()
             for name in ("export.py", "layout.json", "atlas.css", "atlas.js", "atlas-view.php")}
    files.update({SYSTEMD / name: (HERE / name).read_text() for name in (SERVICE, TIMER)})
    files[PAGE] = (HERE / PAGE.name).read_text()
    before = {path: existing_file(path) for path in (*files, DASHBOARD)}
    previous_dashboard = before[DASHBOARD]
    if previous_dashboard is None or "require_admin()" not in previous_dashboard[0]:
        raise RuntimeError("The existing dashboard authorization guard changed.")
    dashboard = previous_dashboard[0]
    if LINK not in dashboard:
        dashboard = replace_once(dashboard, "page_end();", f"echo '<p>{LINK}</p>';\npage_end();")
    files[DASHBOARD] = dashboard
    for name in ("world-atlas.php", "atlas-view.php"):
        run("php", "-l", HERE / name)
    run("systemd-analyze", "verify", HERE / SERVICE, HERE / TIMER)
    timer_was_enabled = subprocess.run(["systemctl", "is-enabled", "--quiet", TIMER], timeout=10).returncode == 0
    timer_was_running = subprocess.run(["systemctl", "is-active", "--quiet", TIMER], timeout=10).returncode == 0
    changed = []
    try:
        for path, contents in files.items():
            old = before[path]
            if old and old[0] == contents:
                continue
            current = existing_file(path)
            if (current[0] if current else None) != (old[0] if old else None):
                raise RuntimeError(f"Live file changed during preparation: {path}")
            publish_file(path, contents, old[1] if old else None)
            changed.append(path)
        run("systemctl", "daemon-reload")
        run("systemctl", "start", SERVICE)
        snapshot = json.loads(capture("runuser", "-u", "www-data", "--", "cat", DATA / "world.json"))
        if not snapshot["rooms"]:
            raise RuntimeError("The web service cannot read populated atlas data.")
        run("systemctl", "enable", "--now", TIMER)
        smoke()
        if pid != capture("systemctl", "show", "-p", "MainPID", "--value", "hollowdeep.service"):
            raise RuntimeError("The native game process changed during publication.")
        print(f"ADMIN WORLD ATLAS LIVE: {len(snapshot['rooms'])} rooms, {len(snapshot['groups'])} groups; "
              f"native PID {pid} unchanged", flush=True)
    except BaseException:
        if not timer_was_running:
            subprocess.run(["systemctl", "stop", TIMER], timeout=15)
        if not timer_was_enabled:
            subprocess.run(["systemctl", "disable", TIMER], timeout=15)
        for path in reversed(changed):
            old = before[path]
            if old:
                publish_file(path, *old)
            else:
                path.unlink(missing_ok=True)
        run("systemctl", "daemon-reload")
        raise


if __name__ == "__main__":
    with open("/run/lock/hollowdeep-browser-update", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        install()

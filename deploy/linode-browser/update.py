"""Update the installed browser client from a clean, reviewed GitHub checkout."""
import argparse
import ctypes
import fcntl
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from publish import BASE, HERE, SITE, SOURCE, UNIT, capture, publish_file, replace_once, run, wait_for_bridge

NODE = BASE / "node/bin/node"
NPM = BASE / "node/lib/node_modules/npm/bin/npm-cli.js"
STATIC = BASE / "app/dist/linode-browser"
RUNTIME = BASE / "app/deploy/linode-browser/server.mjs"
HOME = SITE / "index.php"
PLAY_LINK = '<a href="/browser-play/">Play in your browser with your HollowDeep character.</a>'
STUDIO_LINK = '<a href="/browser-play/workshop">Design an area</a>'


def exchange(a, b):
    """Keep the live asset path available while replacing the directory."""
    libc = ctypes.CDLL(None, use_errno=True)
    rename = libc.renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    if rename(-100, os.fsencode(a), -100, os.fsencode(b), 2):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def require_idle():
    if capture("ss", "-Htn", "state", "established", "( sport = :8788 )"):
        raise RuntimeError("Browser connections are active. Wait for them to close before replacing the browser service.")


def smoke():
    for host in ("hollowdeepmud.com", "www.hollowdeepmud.com"):
        run(NODE, BASE / "app/deploy/linode-browser/smoke.mjs", host, timeout=30)
    args = ("curl", "-fsS", "--max-time", "8", "--resolve", "hollowdeepmud.com:443:127.0.0.1")
    origin = "https://hollowdeepmud.com"
    html = capture(*args, origin + "/browser-play/workshop")
    asset = re.search(r'src="(/browser-play/assets/[^"]+\.js)"', html)
    bundle = capture(*args, origin + asset.group(1)) if asset else ""
    if "Area Studio" not in bundle or "Explorer map" not in bundle:
        raise RuntimeError("The official client did not serve the studio and exploration tools.")


def update(commit):
    if os.geteuid() != 0 or "172.233.176.81/" not in capture("ip", "-o", "addr", "show"):
        raise RuntimeError("Run on the authorized HollowDeep Linode as root.")
    if capture("git", "-C", SOURCE, "rev-parse", "HEAD") != commit or capture("git", "-C", SOURCE, "status", "--porcelain"):
        raise RuntimeError("Use a clean checkout of the reviewed commit.")
    if not NODE.is_file() or not STATIC.is_dir() or STATIC.is_symlink() or not RUNTIME.is_file():
        raise RuntimeError("The expected official browser installation is missing.")
    run("systemctl", "is-active", "--quiet", UNIT.name)
    game_pid = capture("systemctl", "show", "-p", "MainPID", "--value", "hollowdeep.service")
    build_env = {**os.environ, "PATH": f"{NODE.parent}:" + os.environ["PATH"]}
    run(NODE, NPM, "ci", "--ignore-scripts", "--no-audit", "--no-fund", cwd=SOURCE, env=build_env, timeout=240)
    run(NODE, SOURCE / "node_modules/vite/bin/vite.js", "build", "--config", HERE / "vite.config.ts", cwd=SOURCE, timeout=90)

    backup = BASE / ".updates"
    backup.mkdir(mode=0o700, exist_ok=True)
    rollout = Path(tempfile.mkdtemp(prefix="area-studio-", dir=backup))
    staged = rollout / "linode-browser"
    old_runtime = RUNTIME.read_text()
    new_runtime = (HERE / "server.mjs").read_text()
    runtime_changed = old_runtime != new_runtime
    home_attrs = HOME.lstat()
    if not HOME.is_file() or HOME.is_symlink() or home_attrs.st_uid != 0 or home_attrs.st_mode & 0o022:
        raise RuntimeError("The official homepage owner or file type changed.")
    old_home = HOME.read_text()
    new_home = old_home if STUDIO_LINK in old_home else replace_once(old_home, PLAY_LINK, f"{PLAY_LINK} · {STUDIO_LINK}")
    if runtime_changed:
        require_idle()
    shutil.copytree(SOURCE / "dist/linode-browser", staged)
    for asset in (STATIC / "assets").iterdir():
        previous = staged / "assets" / asset.name
        if asset.is_file() and not asset.is_symlink() and not previous.exists():
            shutil.copy2(asset, previous)
    (rollout / "server.mjs").write_text(old_runtime)
    (rollout / "index.php").write_text(old_home)
    candidate = rollout / "index.php.candidate"
    candidate.write_text(new_home)
    run("php", "-l", candidate)
    exchanged = False
    runtime_replaced = False
    home_replaced = False
    try:
        if runtime_changed:
            require_idle()
        exchange(STATIC, staged)
        exchanged = True
        if runtime_changed:
            publish_file(RUNTIME, new_runtime, RUNTIME.stat())
            runtime_replaced = True
            run("systemctl", "restart", UNIT.name)
        wait_for_bridge()
        smoke()
        if new_home != old_home:
            if HOME.read_text() != old_home:
                raise RuntimeError("The official homepage changed while building.")
            publish_file(HOME, new_home, home_attrs)
            home_replaced = True
        home_live = capture("curl", "-fsS", "--max-time", "8", "--resolve", "hollowdeepmud.com:443:127.0.0.1",
                            "https://hollowdeepmud.com/hollowdeep-site/index.php")
        if STUDIO_LINK not in home_live:
            raise RuntimeError("The official homepage did not show the Area Studio link.")
        if game_pid != capture("systemctl", "show", "-p", "MainPID", "--value", "hollowdeep.service"):
            raise RuntimeError("The native game service changed during publication.")
        print("HOLLOWDEEP WEBSITE PUBLISHED")
    except BaseException:
        if home_replaced:
            publish_file(HOME, old_home, home_attrs)
        if exchanged:
            exchange(STATIC, staged)
        if runtime_replaced:
            publish_file(RUNTIME, old_runtime, RUNTIME.stat())
            run("systemctl", "restart", UNIT.name)
            wait_for_bridge()
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", help="Exact reviewed GitHub commit SHA")
    args = parser.parse_args()
    with open("/run/lock/hollowdeep-browser-update", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        update(args.commit)

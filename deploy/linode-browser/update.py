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
ADMIN = SITE.parent / "admin"
DASHBOARD = ADMIN / "dashboard.php"
TOOLS = ADMIN / "browser-tools.php"
PRIVATE_TOOLS = SITE.parents[1] / "app/hollowdeep-admin-browser-tools"
WORKFLOW_DATA = SITE.parents[1] / "app/area-workflow-data"
ADMIN_LINK = '<p><a href="/admin/browser-tools.php">Area Studio</a> · <a href="/admin/browser-tools.php?view=code">Server Workshop</a></p>'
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
        args = ("curl", "-sS", "--max-time", "8", "--resolve", f"{host}:443:127.0.0.1")
        origin = "https://" + host
        denied = {
            "/browser-play/workshop": "404",
            "/browser-play/workshop-files/index.json": "404",
            "/browser-play/workshop-files/hollowdeep-server-kit.tar.gz": "404",
            "/admin/browser-tools.php": "303",
            "/admin/browser-tools.php?workflow=kista": "303",
            "/admin/browser-tools.php?file=index.json": "303",
            "/admin/browser-tools.php?file=hollowdeep-server-kit.tar.gz": "303",
        }
        asset = next((PRIVATE_TOOLS / "assets").glob("index-*.js")).name
        denied["/admin/browser-tools.php?asset=" + asset] = "303"
        for route, status in denied.items():
            if capture(*args, "-o", "/dev/null", "-w", "%{http_code}", origin + route) != status:
                raise RuntimeError(f"Unauthenticated access check failed: {host}{route}")
        html = capture(*args, "-f", origin + "/browser-play/")
        public_asset = re.search(r'src="(/browser-play/assets/[^"]+\.js)"', html)
        bundle = capture(*args, "-f", origin + public_asset.group(1)) if public_asset else ""
        if "Explorer map" not in bundle or "Load server kit" in bundle or "/admin/browser-tools.php" in bundle:
            raise RuntimeError("The public browser bundle unexpectedly contains builder tools.")


def root_file(path):
    attrs = path.lstat()
    if not path.is_file() or path.is_symlink() or attrs.st_uid != 0 or attrs.st_mode & 0o022:
        raise RuntimeError(f"Unexpected file owner or type: {path}")
    return attrs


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

    run(NODE, SOURCE / "node_modules/vite/bin/vite.js", "build", "--config",
        SOURCE / "deploy/admin-tools/vite.config.ts", cwd=SOURCE, env=build_env, timeout=90)
    # Prefer a temporary directory alongside the final directories. Each exchange
    # stays on its own filesystem, including installations with a separate /var.
    backup = BASE / ".updates"
    backup.mkdir(mode=0o700, exist_ok=True)
    rollout = Path(tempfile.mkdtemp(prefix="restricted-workshop-", dir=backup))
    public_stage = rollout / "linode-browser"
    private_stage = Path(tempfile.mkdtemp(prefix=".admin-tools-", dir=PRIVATE_TOOLS.parent))
    old_runtime, new_runtime = RUNTIME.read_text(), (HERE / "server.mjs").read_text()
    if old_runtime != new_runtime:
        require_idle()

    original = {}
    for path in (HOME, DASHBOARD, RUNTIME, TOOLS):
        if path in (HOME, DASHBOARD, RUNTIME) or path.exists() or path.is_symlink():
            attrs = root_file(path)
            original[path] = path.read_text(), attrs
            (rollout / (path.name + ".previous")).write_text(original[path][0])
    old_home = original[HOME][0]
    new_home = old_home.replace(" · " + STUDIO_LINK, "").replace(STUDIO_LINK, "")
    old_dashboard = original[DASHBOARD][0]
    if 'require_admin()' not in old_dashboard:
        raise RuntimeError("The existing dashboard authorization guard changed.")
    new_dashboard = old_dashboard if ADMIN_LINK in old_dashboard else replace_once(
        old_dashboard, "page_end();", f"echo '{ADMIN_LINK}';\npage_end();")
    controller = (SOURCE / "deploy/admin-tools/browser-tools.php").read_text()
    if PRIVATE_TOOLS.is_symlink() or (PRIVATE_TOOLS.exists() and not PRIVATE_TOOLS.is_dir()):
        raise RuntimeError("Unexpected private asset directory type.")

    # Public asset versions from before this migration may contain the whole
    # coding application. A fresh tree removes all previous hashed URLs.
    shutil.copytree(SOURCE / "dist/linode-browser", public_stage)
    shutil.copytree(SOURCE / "dist/admin-tools", private_stage, dirs_exist_ok=True)
    shutil.copytree(SOURCE / "private/workshop-files", private_stage / "kit")
    workflow = private_stage / "workflow"
    (workflow / "lib").mkdir(parents=True, mode=0o755)
    for name in ("area-workflow.php", "area-workflow.mjs"):
        shutil.copyfile(SOURCE / "deploy/admin-tools" / name, workflow / name)
    for name in ("area-studio.mjs", "studio-playtest.mjs", "area-workflow.mjs"):
        shutil.copyfile(SOURCE / "lib" / name, workflow / "lib" / name)
    run("php", "-l", workflow / "area-workflow.php")
    if not WORKFLOW_DATA.exists() and not WORKFLOW_DATA.is_symlink():
        run("install", "-d", "-m", "0700", "-o", "www-data", "-g", "www-data", WORKFLOW_DATA)
    attrs = WORKFLOW_DATA.lstat()
    if not WORKFLOW_DATA.is_dir() or WORKFLOW_DATA.is_symlink() or attrs.st_mode & 0o077:
        raise RuntimeError("Unexpected area workflow storage permissions.")
    private_stage.chmod(0o755)

    for name, contents in (("index.php", new_home), ("dashboard.php", new_dashboard), ("browser-tools.php", controller)):
        check = rollout / name
        check.write_text(contents)
        run("php", "-l", check)
    old_private = PRIVATE_TOOLS.exists()
    switched = set()
    changed = []
    try:
        if old_runtime != new_runtime:
            require_idle()
        exchange(STATIC, public_stage)
        switched.add("public")
        if old_private:
            exchange(PRIVATE_TOOLS, private_stage)
        else:
            private_stage.rename(PRIVATE_TOOLS)
        switched.add("private")
        for path, content in ((TOOLS, controller), (DASHBOARD, new_dashboard), (HOME, new_home), (RUNTIME, new_runtime)):
            if path in original and original[path][0] == content:
                continue
            if path in original and path.read_text() != original[path][0]:
                raise RuntimeError(f"The live file changed during staging: {path}")
            publish_file(path, content, original[path][1] if path in original else None)
            changed.append(path)
        if RUNTIME in changed:
            run("systemctl", "restart", UNIT.name)
        wait_for_bridge()
        smoke()
        if game_pid != capture("systemctl", "show", "-p", "MainPID", "--value", "hollowdeep.service"):
            raise RuntimeError("The native game service changed during publication.")
        print("HOLLOWDEEP WEBSITE PUBLISHED — ADMIN TOOLS RESTRICTED")
    except BaseException:
        for path in reversed(changed):
            if path in original:
                content, attrs = original[path]
                publish_file(path, content, attrs)
            else:
                path.unlink(missing_ok=True)
        if "private" in switched:
            if old_private:
                exchange(PRIVATE_TOOLS, private_stage)
            else:
                PRIVATE_TOOLS.rename(private_stage)
        if "public" in switched:
            exchange(STATIC, public_stage)
        if RUNTIME in changed:
            run("systemctl", "restart", UNIT.name)
            wait_for_bridge()
        raise
    finally:
        if private_stage.exists():
            private_stage.chmod(0o700)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", help="Exact reviewed GitHub commit SHA")
    args = parser.parse_args()
    with open("/run/lock/hollowdeep-browser-update", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        update(args.commit)

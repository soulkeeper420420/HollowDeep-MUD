"""Stage the pinned browser client and publish behind HollowDeep's HTTPS vhost."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import time
import urllib.request

BASE = Path("/srv/hollowdeep-browser")
CONFIG = Path("/etc/nginx/sites-available/hollowdeep")
SITE = Path("/var/www/hollowdeep/public/hollowdeep-site")
SNIPPET = Path("/etc/nginx/snippets/hollowdeep-browser-play.conf")
UNIT = Path("/etc/systemd/system/hollowdeep-browser.service")
ENV = Path("/etc/hollowdeep-browser.env")
NODE_VERSION = "22.23.4"
NODE_SHA256 = "1805bcd35e6815559bd2eb97db438d3fdb0eb3a5e6a977b7c1badca76337e9ce"
HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1]


def run(*args, **kwargs):
    return subprocess.run(args, check=True, timeout=kwargs.pop("timeout", 45), **kwargs)


def capture(*args, **kwargs):
    return run(*args, text=True, stdout=subprocess.PIPE, **kwargs).stdout.strip()


def replace_once(text, former, updated):
    if text.count(former) != 1:
        raise RuntimeError("The live page or nginx baseline changed.")
    return text.replace(former, updated, 1)


def publish_file(path, text, previous=None, mode=0o644):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        staged = Path(stream.name)
        stream.write(text)
    try:
        if previous:
            os.chown(staged, previous.st_uid, previous.st_gid)
            mode = stat.S_IMODE(previous.st_mode)
        staged.chmod(mode)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def load_baseline():
    if CONFIG.resolve() != Path("/etc/nginx/sites-enabled/hollowdeep").resolve():
        raise RuntimeError("The official nginx vhost does not use the expected configuration.")
    originals = {}
    for path in (CONFIG, SITE / "play.php", SITE / "index.php"):
        attrs = path.lstat()
        if not stat.S_ISREG(attrs.st_mode) or attrs.st_uid != 0 or attrs.st_mode & 0o022:
            raise RuntimeError("Unexpected live file owner or type.")
        originals[path] = (path.read_text(), attrs)
    proposals = {
        CONFIG: replace_once(originals[CONFIG][0], "root /var/www/hollowdeep/public;",
                            "include /etc/nginx/snippets/hollowdeep-browser-play.conf;\n    root /var/www/hollowdeep/public;"),
        SITE / "play.php": replace_once(
            replace_once(originals[SITE / "play.php"][0],
                "<p>The browser terminal requires an authenticated, TLS-protected WebSocket-to-Telnet bridge. It is not enabled by this preview.</p>",
                "<p>Sign in with the same character name and password you use in a MUD client.</p>"),
            '<span class="notice">Integration pending — no live character login on this page.</span>',
            '<a class="button primary" href="/browser-play/">Play in your browser</a>'),
        SITE / "index.php": replace_once(originals[SITE / "index.php"][0],
            "Browser gameplay requires a separately configured secure connection bridge.",
            '<a href="/browser-play/">Play in your browser with your HollowDeep character.</a>'),
    }
    return originals, proposals


def stage_runtime(stage):
    archive = stage / "node.tar.xz"
    target = f"https://nodejs.org/dist/v{NODE_VERSION}/node-v{NODE_VERSION}-linux-x64.tar.xz"
    with urllib.request.urlopen(target, timeout=40) as response, archive.open("wb") as stream:
        shutil.copyfileobj(response, stream)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != NODE_SHA256:
            raise RuntimeError("The official Node archive differs from the pinned checksum.")
    node_root = stage / "node"
    node_root.mkdir()
    run("tar", "-xJf", archive, "--strip-components=1", "-C", node_root)
    archive.unlink()
    node = node_root / "bin/node"
    npm = node_root / "lib/node_modules/npm/bin/npm-cli.js"
    build_env = {**os.environ, "PATH": f"{node.parent}:" + os.environ["PATH"]}
    run(node, npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund", cwd=SOURCE, env=build_env, timeout=240)
    run(node, npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--prefix", "server",
        cwd=SOURCE, env=build_env, timeout=90)
    run(node, SOURCE / "node_modules/vite/bin/vite.js", "build", "--config", HERE / "vite.config.ts", cwd=SOURCE, timeout=90)
    for directory in ("deploy/linode-browser", "server", "lib"):
        (stage / "app" / directory).mkdir(parents=True)
    for relative in ("deploy/linode-browser/server.mjs", "deploy/linode-browser/smoke.mjs",
                     "server/index.mjs", "server/protocol.mjs", "lib/browser-bridge.mjs", "lib/session-ticket.mjs"):
        shutil.copyfile(SOURCE / relative, stage / "app" / relative)
    shutil.copytree(SOURCE / "server/node_modules/ws", stage / "app/server/node_modules/ws")
    shutil.copytree(SOURCE / "dist/linode-browser", stage / "app/dist/linode-browser")
    stage.chmod(0o755)


def wait_for_bridge():
    for _ in range(20):
        result = subprocess.run(["curl", "-fsS", "--max-time", "2", "http://127.0.0.1:8788/health"],
                                capture_output=True)
        if result.returncode == 0 and b'"engine":true' in result.stdout:
            return
        time.sleep(0.25)
    raise RuntimeError("The staged browser service could not reach the native game.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", help="Exact reviewed GitHub commit SHA")
    args = parser.parse_args()
    if os.geteuid() != 0 or "172.233.176.81/" not in capture("ip", "-o", "addr", "show"):
        raise RuntimeError("Run on the authorized HollowDeep Linode as root.")
    if capture("git", "-C", SOURCE, "rev-parse", "HEAD") != args.commit or capture("git", "-C", SOURCE, "status", "--porcelain"):
        raise RuntimeError("Use a clean checkout of the reviewed commit.")
    if any(path.exists() or path.is_symlink() for path in (BASE, ENV, UNIT, SNIPPET)):
        raise RuntimeError("A browser rollout is already installed or staged.")
    run("nginx", "-t")
    run("systemctl", "is-active", "--quiet", "hollowdeep.service")
    game_pid = capture("systemctl", "show", "-p", "MainPID", "--value", "hollowdeep.service")
    originals, proposals = load_baseline()
    stage = Path(tempfile.mkdtemp(prefix=".hollowdeep-browser-", dir="/srv"))
    backup = Path(tempfile.mkdtemp(prefix="hollowdeep-browser-backup-", dir="/root"))
    changed = []
    try:
        for path in originals:
            shutil.copy2(path, backup / path.name)
        stage_runtime(stage)
        for path, proposed in proposals.items():
            if path.suffix != ".php":
                continue
            candidate = backup / (path.name + ".candidate")
            candidate.write_text(proposed)
            run("php", "-l", candidate)
        stage.rename(BASE)
        node = BASE / "node/bin/node"
        keys = capture(node, "-e", """const {generateKeyPairSync}=require('node:crypto');
const {publicKey,privateKey}=generateKeyPairSync('ed25519');
console.log('BRIDGE_PUBLIC_KEY_SPKI='+publicKey.export({type:'spki',format:'der'}).toString('base64'));
console.log('BRIDGE_SIGNING_KEY_PKCS8='+privateKey.export({type:'pkcs8',format:'der'}).toString('base64'));""")
        publish_file(ENV, keys + "\n", mode=0o600)
        publish_file(UNIT, (HERE / UNIT.name).read_text())
        publish_file(SNIPPET, (HERE / "nginx.conf").read_text())
        run("systemctl", "daemon-reload")
        run("systemctl", "start", UNIT.name)
        wait_for_bridge()
        if any(path.read_text() != old for path, (old, _) in originals.items()):
            raise RuntimeError("A web file changed while the release was building.")
        publish_file(CONFIG, proposals[CONFIG], originals[CONFIG][1])
        changed.append(CONFIG)
        run("nginx", "-t")
        run("systemctl", "reload", "nginx")
        for host in ("hollowdeepmud.com", "www.hollowdeepmud.com"):
            run(node, BASE / "app/deploy/linode-browser/smoke.mjs", host, timeout=30)
        for path in (SITE / "index.php", SITE / "play.php"):
            publish_file(path, proposals[path], originals[path][1])
            changed.append(path)
        for page in ("index.php", "play.php"):
            html = capture("curl", "-fsS", "--max-time", "8", "--resolve", "hollowdeepmud.com:443:127.0.0.1",
                           "https://hollowdeepmud.com/hollowdeep-site/" + page)
            if 'href="/browser-play/"' not in html:
                raise RuntimeError("The official site did not show the browser-play link.")
        if game_pid != capture("systemctl", "show", "-p", "MainPID", "--value", "hollowdeep.service"):
            raise RuntimeError("The native game service changed during publication.")
        run("systemctl", "enable", UNIT.name)
        print("HOLLOWDEEP BROWSER PLAY PUBLISHED")
    except BaseException:
        for path in reversed(changed):
            publish_file(path, *originals[path])
        if CONFIG in changed:
            run("nginx", "-t")
            run("systemctl", "reload", "nginx")
        subprocess.run(["systemctl", "disable", "--now", UNIT.name], timeout=20)
        for path in (UNIT, ENV, SNIPPET):
            path.unlink(missing_ok=True)
        run("systemctl", "daemon-reload")
        if BASE.exists():
            BASE.rename(backup / "failed-runtime")
        raise
    finally:
        if stage.exists():
            shutil.rmtree(stage)


if __name__ == "__main__":
    main()

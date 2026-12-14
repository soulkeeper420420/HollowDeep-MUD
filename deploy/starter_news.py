"""Publish the official starter notice only after the verified binary is installed."""
import argparse
from pathlib import Path
import os
import subprocess
import tempfile

from stage_starters import BINARY, WORLD, support

SITE = Path("/var/www/hollowdeep/public/hollowdeep-site")
NOTICE = '''<article class="timeline-item" id="starter-kits"><span class="timeline-tag">LIVE &middot; 14 DECEMBER 2026</span><h2>Oceancrest starter kits</h2>
<p>All twelve classes now begin with practice gear. Check <code>inv</code> and wield your weapon after login. Monks start in pilgrim boots and can fight bare-handed.</p>
<p>Bards, Clerics and Paladins learn Vigor. Mages, Necromancers and Warlocks learn Burn. Always name your target, as in <code>cast burn rat</code>. New Rangers can try <code>haste</code> immediately, and new Clerics and Paladins can try <code>pray</code>. Normal cooldowns follow.</p>
<p>Existing characters keep their gear and spells. <a href="https://github.com/soulkeeper420420/HollowDeep-MUD/blob/main/docs/PLAYER_GUIDE.md#oceancrest-starter-kits">Find your class and equipment command</a>.</p></article>
'''
START = '''<section class="v6-beginner-link"><span>New character? Check <code>inv</code> for your class gear and <code>spells</code> for starting magic. Monks can check <code>equipment</code> for their boots.</span> <a href="news.php#starter-kits">Oceancrest starter kits</a></section>
'''
EDITS = {
    "news.php": ("e614a92d6e33728e3e107a4944c9825243184594e8fad4deceb7e973e7ee38be",
                 '<article class="timeline-item" id="fatal-hit">', NOTICE),
    "start.php": ("f6dc5c608fe92e249c2e53121bec328173bc3dbf8434fdb5607de9da95011a63",
                  '<section class="v6-welcome">', START),
}


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=SITE, suffix=".php", delete=False) as tmp:
        tmp.write(data)
    try:
        os.chmod(tmp.name, 0o644)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def publish(backup, binary, edits=EDITS):
    if backup.exists() or SITE in backup.parents:
        raise ValueError("Use a new private backup folder")
    backup.mkdir(mode=0o700)
    updates = {}
    for name, (sha, anchor, new) in edits.items():
        data = support.regular(SITE/name)
        if support.digest(data) != sha or data.count(anchor.encode()) != 1:
            raise ValueError("Website changed")
        (backup/name).write_bytes(data)
        updated = data.replace(anchor.encode(), (new+anchor).encode())
        preview = backup/("preview-"+name)
        preview.write_bytes(updated)
        subprocess.run(["php", "-l", str(preview)], check=True)
        updates[name] = updated
    if not binary:
        return
    if support.digest(support.regular(WORLD/BINARY)) != binary:
        raise ValueError("Update the game first")
    written = []
    try:
        for name, data in updates.items():
            if support.regular(SITE/name) != (backup/name).read_bytes():
                raise ValueError("Concurrent edit")
            replace(SITE/name, data)
            written.append(name)
            if support.regular(SITE/name) != data:
                raise ValueError("Readback mismatch")
    except Exception:
        for name in reversed(written):
            replace(SITE/name, (backup/name).read_bytes())
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--apply", metavar="BINARY_SHA256")
    args = parser.parse_args()
    publish(args.backup.resolve(), args.apply)

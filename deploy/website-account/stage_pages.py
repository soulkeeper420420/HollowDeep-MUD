"""Stage the separate PHP account entry pages against a reviewed snapshot.
No installation, server access, or private secrets required.
"""
import argparse
from pathlib import Path
import hashlib

HERE=Path(__file__).resolve().parent
OLD='<a href="account.php" <?= $active===\'account\'?\'aria-current="page"\':\'\' ?>>Login / Register</a>'
NEW='<a href="account.php" <?= $active===\'account\'?\'aria-current="page"\':\'\' ?>>Website Account</a>\n<a href="game-account.php" <?= $active===\'game-account\'?\'aria-current="page"\':\'\' ?>>Game Login / Signup</a>'
INTRO='<span>Use your MUD character or create one in the game.</span>\n<a href="account.php">Log in or register →</a>'
GAME=INTRO.replace('href="account.php"','href="game-account.php"')
def read(path):
    if not path.is_file() or path.is_symlink():raise ValueError(f"Require regular snapshot file: {path.name}")
    return path.read_text()
def stage(source,output):
    source=source.resolve(strict=True);output=output.absolute()
    if output.exists() or output.is_symlink() or source in output.resolve().parents:raise ValueError("Require new output outside source")
    original=read(source/"account.php")
    if original!=read(HERE.parent/"community"/"account.php"):raise ValueError("Account page differs from reviewed predecessor")
    if (source/"game-account.php").exists() or (source/"game-account.php").is_symlink():raise ValueError("Game account page already exists")
    common=read(source/"common.php")
    if common.count(OLD)!=1:raise ValueError("Navigation differs from reviewed predecessor")
    files={"common.php":common.replace(OLD,NEW), "account.php":read(HERE/"account.php"),"game-account.php":read(HERE/"game-account.php")}
    for name in ("portal.php","play.php"):
        text=read(source/name)
        if text.count(INTRO)!=1:raise ValueError(f"{name}: prior game login link differs")
        files[name]=text.replace(INTRO,GAME)
    output.mkdir(mode=0o700)
    for name,value in files.items():
        (output/name).write_text(value)
    return {name:hashlib.sha256((output/name).read_bytes()).hexdigest() for name in files}
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--source",type=Path,required=True);ap.add_argument("--output",type=Path,required=True)
    a=ap.parse_args();print(stage(a.source,a.output))

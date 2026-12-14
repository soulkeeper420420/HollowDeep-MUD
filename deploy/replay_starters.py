"""Private character creation, equipment, reconnect and level-matched melee."""
import argparse
import json
from pathlib import Path
import re
import secrets
import subprocess

from oceancrest_tiers import CLASSES, iso, runtime, trail, run
from stage_starters import BINARY, KITS, WORLD, manifest, support


def create(root, folder, profession):
    _, name, key, _, die, spell, _ = KITS[profession]
    password = secrets.token_hex(6)
    port = runtime.available_port(None)
    with (folder / "game.log").open("xb") as log:
        proc = subprocess.Popen(["/bin/hollowdeep", str(port), "-r"], cwd=root,
            stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=iso.child_environment(),
            preexec_fn=iso.jail(root))
    client = None
    record = {}

    def check(command, pattern, phase="first"):
        answer = client.command(command, re.compile(r"\S"), paginate=True)
        value = " ".join(iso.PROMPT.sub("", answer).split())
        if not re.search(pattern, value, re.I):
            raise ValueError(f"{profession} {phase} {command}: {value[:200]}")
        record[phase+" "+command] = value

    try:
        for phase in ("first", "return"):
            client = runtime.connect(port, proc, [password], prompt_pattern=iso.PROMPT)
            if phase == "first":
                trail.create_fighter(client, "Trailhero", password, iso, profession=profession)
            else:
                client.read_until("Please enter name: ")
                client.send("Trailhero")
                client.read_until("Please enter password: ")
                client.send(password)
                client.read_until(iso.PROMPT)
            if die:
                check("inv", name, phase + " before")
                check("wield " + key, name, phase)
            check("equipment", name, phase)
            check("inv", "You have: nothing", phase)
            check("spells", "Spells known: 0" if not spell else r"\b"+spell+r"\b", phase)
            if phase == "first" and profession in ("cleric", "paladin", "ranger"):
                skill = "haste" if profession == "ranger" else "pray"
                check(skill, "moving faster|hasten failed|extremely pious|not answered")
                check(skill, "already|please wait", "repeat")
            if phase == "return" and spell:
                # In this disposable room the synthetic caster is the target.
                check("cast " + spell, "vigor spell cast|spell did [0-9]+ damage", phase)
            client.quit()
            client.close()
            client = None
            runtime.wait_for_completed_quit(port, proc, [password])
        return record
    finally:
        if client:
            client.close()
        iso.stop(proc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("parent", "engine", "candidate", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--classes", nargs="+", choices=CLASSES, default=CLASSES)
    args = parser.parse_args()
    engine = args.engine.resolve(strict=True)
    actual = manifest(WORLD, args.parent, engine)
    if actual != json.loads(support.regular(engine / "manifest.json")):
        raise ValueError("Stale build")
    binary = actual["candidate"][BINARY]
    output = args.output.resolve()
    run(engine, args.candidate.resolve(strict=True), output, args.classes, binary=binary, create=create)
    receipt = dict(binary=binary, trials=support.digest((output/"trials.json").read_bytes()))
    (output/"receipt.json").write_text(json.dumps(receipt))

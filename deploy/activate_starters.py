"""Verify the private starter replay before invoking the empty-realm installer."""
import argparse
import json
from pathlib import Path

from oceancrest_tiers import MANIFEST
from stage_starters import BASE, BINARY, KITS, TARGETS, WORLD, manifest, party, support


def proofs(args, world):
    for directory in (args.engine, args.restart, *args.groups):
        support.protected_dir(directory)
    raw = support.regular(args.engine / "manifest.json")
    if support.digest(raw) != args.digest or json.loads(raw) != manifest(world, args.parent, args.engine):
        raise ValueError("Candidate differs from the reviewed build")
    binary = json.loads(raw)["candidate"][BINARY]
    restart = json.loads(support.regular(args.restart / "result.json"))
    if restart != dict(binary=binary, manifest=MANIFEST, status="passed", test="oceancrest-restart"):
        raise ValueError("Missing matching world replay")
    classes = {}
    for directory in args.groups:
        data = support.regular(directory / "trials.json")
        receipt = json.loads(support.regular(directory / "receipt.json"))
        if receipt != dict(binary=binary, trials=support.digest(data)):
            raise ValueError("Invalid replay receipt")
        for role, result in json.loads(data).items():
            if role in classes or result["saved_items_after_commands"] != 1:
                raise ValueError("Repeated class or unexpected inventory")
            _, name, key, _, die, spell, _ = KITS[role]
            cmds = result["commands"]
            for phase in ("first", "return"):
                if name not in cmds[phase+" equipment"] or "You have: nothing" not in cmds[phase+" inv"]:
                    raise ValueError("Equipment mismatch")
                if die and name not in cmds[phase+" wield "+key]:
                    raise ValueError("Cannot wield gear")
                if spell and spell not in cmds[phase+" spells"].lower():
                    raise ValueError("Missing learned spell")
            if spell and not cmds["return cast "+spell]:
                raise ValueError("Missing cast")
            if role in ("cleric", "paladin", "ranger"):
                skill = "haste" if role == "ranger" else "pray"
                if "wait" in cmds["first "+skill].lower() or not cmds["repeat "+skill]:
                    raise ValueError("Invalid first-use timer")
            for field in ("wins", "kit_wins"):
                if len(result[field]) != 15 or any(type(n) is not int or not 0 <= n <= 100 for n in result[field]):
                    raise ValueError("Invalid encounter results")
            classes[role] = result
    if classes.keys() != KITS.keys():
        raise ValueError("Incomplete class coverage")
    return support.digest(json.dumps([restart, classes], sort_keys=True).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("parent", "engine", "restart", "helpers"):
        parser.add_argument(name, type=Path)
    parser.add_argument("digest")
    parser.add_argument("groups", nargs="+", type=Path)
    parser.add_argument("--apply", metavar="PROOF_SHA256")
    args = parser.parse_args()
    if not args.apply:
        print(proofs(args, WORLD))
    else:
        def check(world):
            if proofs(args, world) != args.apply:
                raise ValueError("Replay changed")
        check(WORLD)
        party.activate(args.engine, args.digest, args.helpers, targets=TARGETS, baseline_binary=BASE,
                       journal="starter-kits", allow_existing_clans=True, verify_world=check)

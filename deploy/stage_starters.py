"""Stage level-one kits on the reviewed native fatal-hit release."""
import argparse
import json
from pathlib import Path
import subprocess

from stage_fatal_hit import BINARY, WORLD, items, party, support

PARENT = "8379fd43172081f9be44885302839a33883efdb93fb9c6e5eef0a9d6858245be"
BASE = "aba48c59b4bdd8f95f8efab5e679a2f610bb5b548921d8170f2096dd3f7dba70"
TARGETS = {BINARY, "src_3.00/command1.c"}

# Class, name, keyword, native type, damage die, spell, optional role.
KITS = {
    "assassin": ("ASSASSIN", "quayside knife", "knife", "SHARP", 6, None, ""),
    "barbarian": ("BARBARIAN", "breakwater hatchet", "hatchet", "SHARP", 7, None, ""),
    "bard": ("BARD", "minstrel foil", "foil", "THRUST", 6, "vigor", ""),
    "cleric": ("CLERIC", "chapel mace", "mace", "BLUNT", 6, "vigor", ""),
    "fighter": ("FIGHTER", "watch sword", "sword", "SHARP", 7, None, ""),
    "mage": ("MAGE", "tidewood staff", "staff", "BLUNT", 5, "burn", ""),
    "monk": ("MONK", "pilgrim boots", "boots", "ARMOR", 0, None, ""),
    "necromancer": ("MAGE", "gravewood rod", "rod", "BLUNT", 5, "burn", "n"),
    "paladin": ("PALADIN", "oathkeeper blade", "blade", "SHARP", 6, "vigor", ""),
    "ranger": ("RANGER", "shorewarden spear", "spear", "POLE", 6, None, ""),
    "thief": ("THIEF", "dockside dirk", "dirk", "THRUST", 6, None, ""),
    "warlock": ("MAGE", "cinder wand", "wand", "BLUNT", 5, "burn", "w"),
}


def grant():
    cases = []
    for cls, name, key, kind, die, spell, role in KITS.values():
        condition = "hero->class == " + cls
        if cls == "MAGE":
            condition += " && Ply[fd].extr->tempstr[1][0] == " + (f"'{role}'" if role else "0")
        learn = {"burn": "S_SET(hero, SBURNS);", "vigor": "S_SET(hero, SVIGOR);", None: ""}[spell]
        action = f"Type wield {key} after login." if die else "Check equipment. Keep your hands free."
        hint = f" Your first spell is {spell}. Type spells." if spell else ""
        cases.append(f'''if ({condition}) {{
            strcpy(kit->name, "{name}");
            strcpy(kit->key[0], "{key}");
            kit->type = {kind};
            kit->wearflag = {"WIELD" if die else "FEET"};
            kit->armor = {0 if die else 3};
            kit->ndice = kit->pdice = {1 if die else 0};
            kit->sdice = {die};
            {learn}
            starter_hint = "Oceancrest supplies: {name}. {action}{hint}\\n";
        }}''')
    return '''
        const char *starter_hint = NULL;
        {
            creature *hero = Ply[fd].ply;
            object *kit = calloc(1, sizeof *kit);
            if (!kit) { disconnect(fd); return; }
            ''' + " else ".join(cases) + '''
            if (!starter_hint) { free(kit); disconnect(fd); return; }
            kit->weight = 1;
            kit->shotscur = kit->shotsmax = 80;
            strcpy(kit->key[1], "starter");
            strcpy(kit->description, "Practice gear issued to newcomers at Oceancrest.");
            add_obj_crt(kit, hero);
        }
'''


def transform(data):
    text = data.decode("latin1")
    for anchor, extra in [
        ("up_level(Ply[fd].ply);", grant()),
        ("init_ply(Ply[fd].ply);", """
        /* Only the creation path may clear first-use delays. */
        if (Ply[fd].ply->class == RANGER)
            Ply[fd].ply->lasttime[LT_HASTE].ltime = time(0) - 600L;
        if (Ply[fd].ply->class == CLERIC || Ply[fd].ply->class == PALADIN)
            Ply[fd].ply->lasttime[LT_PRAYD].ltime = time(0) - 600L;
        print(fd, "%s", starter_hint);
""")]:
        pos = text.index("strncpy(Ply[fd].ply->password, str, 14);")
        if text[pos:].count(anchor) != 1 or "starter_hint" in text[:pos]:
            raise ValueError("Unexpected creation path")
        start = text.index(anchor, pos) + len(anchor)
        text = text[:start] + extra + text[start:]
    if not text.index("starter_hint") < text.index("hd_store_create_player(", pos) < text.index("/* Only the creation"):
        raise ValueError("Unexpected save ordering")
    return ("#include <stdlib.h>\n#include <time.h>\n" + text).encode("latin1")


def inputs(world, parent):
    raw = support.regular(parent)
    if support.digest(raw) != PARENT:
        raise ValueError("Wrong parent manifest")
    snap = items.verify_world(world, json.loads(raw))
    snap["command1.c"] = transform(snap["command1.c"])
    return snap


def manifest(world, parent, output):
    snapshot = inputs(world, parent)
    if items.sources.snapshot_source(output) != snapshot:
        raise ValueError("Source mismatch")
    items.validate_binary(output / BINARY, world / BINARY)
    def hashes(root):
        return {k: party.hash_at(root, k) for k in TARGETS}
    return dict(baseline=hashes(world), candidate=hashes(output), parent=PARENT,
                candidate_source_inputs=items.sources.source_hashes(snapshot))


def stage(parent, output):
    if output.exists() or WORLD in output.parents:
        raise ValueError("Use a new private directory")
    snapshot = inputs(WORLD, parent)
    output.mkdir(mode=0o700)
    src = output / "src_3.00"
    src.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (src / name).write_bytes(data)
    with (output / "build.log").open("xb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(src), *(f+"=1" for f in party.FLAGS),
                        "frp.new"], check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    result = manifest(WORLD, parent, output)
    raw = (json.dumps(result, sort_keys=True, indent=2)+"\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print(support.digest(raw), result["candidate"][BINARY])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stage(args.parent, args.output.resolve())

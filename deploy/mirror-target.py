"""Narrow successor transform for the existing five-image ward.

Keep the historical self-only ward installers and their reviewed hashes intact.
Apply this transform only to a reviewed native source containing the current
five-image and Void ward implementation.
"""
from pathlib import Path


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("Unexpected Mirror Images source anchor: " + old[:80])
    return text.replace(old, new, 1)


def transform_magic(text):
    start = text.index("static int ward_cast(")
    end = text.index("static void backlash(", start)
    ward = text[start:end]
    if ward.count("if (index == 3) state->images = 5;") != 1:
        raise RuntimeError("The reviewed five-image implementation is required")
    old = """    } else if (command->num > 2) {
        print(p->fd, "Cast this ward on yourself without a target.\\n");
        return 0;
    } else if (state->ward_until[index] > now) {"""
    new = """    } else if (index == 3 && command->num > 2) {
        if (command->num != 3 || !command->str[2][0]) {
            print(p->fd, "Use cast mirror-images [player].\\n");
            return 0;
        }
        command->str[2][0] = up(command->str[2][0]);
        recipient = find_crt(p, p->parent_rom->first_ply, command->str[2], command->val[2]);
        state = ward_state(recipient);
        if (!state || recipient->hpcur < 1 || recipient->parent_rom != p->parent_rom) {
            print(p->fd, "Choose a living player here.\\n");
            return 0;
        }
    } else if (command->num > 2) {
        print(p->fd, "Cast this ward on yourself without a target.\\n");
        return 0;
    }
    if (index != 5 && state->ward_until[index] > now) {"""
    ward = replace_once(ward, old, new)
    ward = replace_once(ward, """        print(p->fd, "You invoke %s for %d seconds.\\n", ward_table[index].name,
              duration);""", """        if (index == 3 && recipient != p) {
            print(recipient->fd, "%s surrounds you with five mirror images for %d seconds.\\n",
                  p->name, duration);
            print(p->fd, "You invoke mirror-images on %s for %d seconds.\\n",
                  recipient->name, duration);
        } else {
            print(p->fd, "You invoke %s for %d seconds.\\n", ward_table[index].name,
                  duration);
        }""")
    return text[:start] + ward + text[end:]


def transform_help(text):
    if "Five images each absorb one monster melee hit." not in text:
        raise RuntimeError("The reviewed five-image spell help is required")
    text = replace_once(text, "Syntax: cast mirror-images\n",
                        "Syntax: cast mirror-images [player]\n"
                        "Without a target, protect yourself. Choose a living player in the same room.\n"
                        "The recipient's effect command shows their remaining images.\n"
                        "An already-active Mirror Images ward cannot be refreshed or stacked.\n")
    return replace_once(text, "Ends on death or disconnect.",
                        "Ends when the recipient dies or disconnects.")


def transform(snapshot):
    result = dict(snapshot)
    result["magic1.c"] = transform_magic(snapshot["magic1.c"].decode("latin-1")).encode("latin-1")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Reviewed private magic1.c")
    parser.add_argument("help_page", type=Path, help="Reviewed private spell.63")
    parser.add_argument("output", type=Path, help="Fresh directory for reviewed changed files only")
    args = parser.parse_args()
    # This utility never edits the supplied source or help files in place.
    source = transform_magic(args.source.read_text(encoding="latin-1"))
    help_page = transform_help(args.help_page.read_text(encoding="latin-1"))
    args.output.mkdir(mode=0o700, exist_ok=False)
    (args.output / "magic1.c").write_text(source, encoding="latin-1")
    (args.output / "spell.63").write_text(help_page, encoding="latin-1")

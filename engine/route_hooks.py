"""Checked native hooks for ordinary directional and named exit movement."""
import re

MODULES = ("command2.c", "command6.c")


def patch(name, text):
    if name == "command2.c":
        function, edge, anchor = "move", "xp->ext", "\tif(F_ISSET(xp->ext, XPLSEL)) {\n"
    elif name == "command6.c":
        function, edge, anchor = "go", "ext_ptr", "\tif(F_ISSET(ext_ptr, XLOCKD)) {\n"
    else:
        raise ValueError("Unreviewed route module: " + name)
    matches = list(re.finditer(r"(?ms)^int " + function + r"\(.*?^\}", text))
    if len(matches) != 1 or matches[0].group().count(anchor) != 1:
        raise ValueError("Expected the reviewed native movement boundary: " + name)
    if text.count('#include "mstruct.h"') != 1 or '#include "hd_flags.h"' in text:
        raise ValueError("Unexpected native route includes: " + name)
    match = matches[0]
    guard = (
        "\tif (ply_ptr->type == PLAYER && ply_ptr->parent_rom) {\n"
        "\t\tint policy = hd_route_status(ply_ptr->parent_rom->rom_num, "
        + edge + "->name, sizeof " + edge + "->name, " + edge + "->room);\n"
        "\t\tif (policy != HD_ROUTE_OPEN) {\n"
        '\t\t\tprint(fd, "%s\\n", hd_route_message(policy));\n'
        "\t\t\treturn 0;\n\t\t}\n\t}\n"
    )
    body = match.group().replace(anchor, guard + anchor)
    text = text[:match.start()] + body + text[match.end():]
    return text.replace('#include "mstruct.h"', '#include "mstruct.h"\n#include "hd_flags.h"', 1)

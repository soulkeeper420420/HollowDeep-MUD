#!/usr/bin/env python3
"""Offline policy and native riding-probe tests, with synthetic store records.

The native mount codecs and private realm are not substituted by this fixture.
It verifies the read-only policy decisions and exact patch boundaries; the
separate private ELF32 multiplayer replay is still required.
"""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def patch_tests():
    spec = importlib.util.spec_from_file_location("mount_route", HERE / "mount-route-policy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    header = (ROOT / "engine/extensions/hd_flags.h").read_bytes()
    snapshot = {
        "hd_flags.h": header.replace(b"#define HD_ROOM_NO_MOUNTS 3\n", b"").replace(
            b"#define HD_EXIT_NO_MOUNTS 2\n", b""),
        "hd_home_store.inc": b"int hd_home_travel_ready(void) { return hd79_ad_four_snapshot(); }\n",
        "hd_player_store.c": b'#include "hd_home_store.inc"\n',
        "combat.c": b"unchanged combat",
    }
    for name, edge in (("command2.c", "xp->ext"), ("command6.c", "ext_ptr")):
        snapshot[name] = ('#include "mstruct.h"\n#include "hd_flags.h"\n'
                          "int policy = hd_route_status(ply_ptr->parent_rom->rom_num, "
                          + edge + "->name, sizeof " + edge + "->name, " + edge + "->room);\n").encode()
    before = dict(snapshot)
    updated = module.transform(snapshot)
    assert snapshot == before
    assert set(updated) == set(snapshot)
    assert {name for name in updated if updated[name] != snapshot[name]} == {
        "command2.c", "command6.c", "hd_flags.h", "hd_home_store.inc"}
    for name in module.MODULES:
        assert updated[name].count(b"hd_route_checked(") == 1
        assert b"hd_mount_route_state, ply_ptr);" in updated[name]
    assert updated[module.STORE].count(b"int hd_mount_route_state(") == 1
    for altered in (
        updated,
        {**snapshot, "command2.c": b"unexpected movement"},
        {**snapshot, "hd_player_store.c": b"unexpected store"},
        {**snapshot, "hd_flags.h": b"unexpected header"},
        {name: value for name, value in snapshot.items() if name != module.STORE},
    ):
        try:
            module.transform(altered)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Unexpected or repeated private route transformation accepted")
    print("PASS: exact mount-route transformation, unchanged input and five rejected variants")


PREAMBLE = r'''
#define _GNU_SOURCE
#include "hd_flags.h"
#include <assert.h>
#include <sys/file.h>
#define PLAYER 1
#define PLAYERPATH "player"
#define HD_RAW_CAPACITY 4096
#define HD79_MOUNT_PRESENCE_ID "presence"
#define HD79_AD_DEATH_RECEIPT_ID "death"
typedef struct { int type; char name[24]; } creature;
typedef struct { struct { char manifest_sha256[65]; } entries[1]; } hd_receipt_set;
typedef struct { char epoch[25]; } hd_breath_record;
typedef struct { unsigned active_id; } hd79_mount_roster;
typedef struct { unsigned active_id; } hd79_mount_presence;
typedef struct { unsigned unused; } hd79_ad_death_receipt;
static const char *hd79_mount_a_id = "mount-a", *hd79_mount_b_id = "mount-b";
static creature owner, saved;
static int bad_read, pending, has_mounts, no_breath, bad_breath, bad_snapshot, short_record;
static unsigned active_roster, active_presence, reads, checks;
#define CHECK(x) do { assert(x); ++checks; } while (0)
static int home_store_name(const char *name) { return !strcmp(name, "Rider"); }
static int read_record(const char *name, unsigned char *raw, size_t *used,
                       size_t *native, hd_receipt_set *set) {
    CHECK(!strcmp(name, "Rider")); ++reads;
    if (bad_read) return -1;
    memcpy(raw, &saved, sizeof saved);
    *native = *used = short_record ? 1 : sizeof saved;
    memset(set, 0, sizeof *set);
    return 0;
}
static int hd79_ad_spawn_idle_in(const hd_receipt_set *set) { (void)set; return !pending; }
static int hd79_mount_find(const hd_receipt_set *set, const char *id) {
    (void)set;
    return has_mounts && !strcmp(id, hd79_mount_a_id) ? 0 : -1;
}
static int hd_breath_entry(const hd_receipt_set *set) { (void)set; return no_breath ? -1 : 0; }
static int hd_breath_record_decode(const char *wire, hd_breath_record *breath) {
    (void)wire; strcpy(breath->epoch, "fixture"); return bad_breath;
}
static int hd79_ad_four_snapshot(const hd_receipt_set *set, const char *epoch,
                                 hd79_mount_roster *mounts, hd79_mount_presence *presence,
                                 hd79_ad_death_receipt *death) {
    (void)set; (void)death; CHECK(!strcmp(epoch, "fixture"));
    mounts->active_id = active_roster; presence->active_id = active_presence;
    return bad_snapshot;
}
'''

TESTS = r'''
int main(void) {
    unsigned n;
    CHECK(!mkdir(PLAYERPATH, 0700));
    owner.type = PLAYER; strcpy(owner.name, "Rider"); saved = owner;
    CHECK(hd_mount_route_state(NULL) == -1);
    CHECK(hd_route_checked(10,"east",5,20,hd_mount_route_state,&owner) == HD_ROUTE_OPEN && !reads);
    CHECK(hd_bank_update('X',"10-east",HD_EXIT_NO_MOUNTS,1));
    CHECK(hd_route_checked(10,"east",5,20,hd_mount_route_state,&owner) == HD_ROUTE_OPEN && reads == 1);
    has_mounts = 1;
    CHECK(hd_mount_route_state(&owner) == 0);
    active_roster = 1;
    CHECK(hd_route_checked(10,"east",5,20,hd_mount_route_state,&owner) == HD_ROUTE_MOUNT_CLOSED);
    CHECK(hd_route_checked(20,"west",5,10,hd_mount_route_state,&owner) == HD_ROUTE_OPEN);
    active_roster = 0; active_presence = 2;
    CHECK(hd_mount_route_state(&owner) == 1);
    CHECK(hd_bank_update('R',"20",HD_ROOM_NO_MOUNTS,1));
    CHECK(hd_route_checked(10,"long exit",10,20,hd_mount_route_state,&owner) == HD_ROUTE_MOUNT_CLOSED);
    active_presence = 0;
    CHECK(hd_route_checked(10,"east",5,20,hd_mount_route_state,&owner) == HD_ROUTE_OPEN);
    pending = 1;
    CHECK(hd_route_checked(10,"east",5,20,hd_mount_route_state,&owner) == HD_ROUTE_UNAVAILABLE);
    n = reads;
    CHECK(hd_bank_update('R',"20",HD_ROOM_NO_ENTRY,1));
    CHECK(hd_route_checked(10,"east",5,20,hd_mount_route_state,&owner) == HD_ROUTE_ROOM_CLOSED && reads == n);
    CHECK(hd_bank_update('R',"20",HD_ROOM_NO_ENTRY,0));
    CHECK(hd_bank_update('X',"10-east",HD_EXIT_NO_PASSAGE,1));
    CHECK(hd_route_checked(10,"east",5,20,hd_mount_route_state,&owner) == HD_ROUTE_EXIT_CLOSED && reads == n);
    CHECK(hd_bank_update('X',"10-east",HD_EXIT_NO_PASSAGE,0));
    pending = 0; no_breath = 1; CHECK(hd_mount_route_state(&owner) == -1);
    no_breath = 0; bad_breath = 1; CHECK(hd_mount_route_state(&owner) == -1);
    bad_breath = 0; bad_snapshot = 1; CHECK(hd_mount_route_state(&owner) == -1);
    bad_snapshot = 0; bad_read = 1; CHECK(hd_mount_route_state(&owner) == -1);
    bad_read = 0; short_record = 1; CHECK(hd_mount_route_state(&owner) == -1);
    short_record = 0; saved.type = 2; CHECK(hd_mount_route_state(&owner) == -1);
    saved = owner; strcpy(saved.name, "Wrong"); CHECK(hd_mount_route_state(&owner) == -1);
    saved = owner; has_mounts = 0; pending = 1; CHECK(hd_mount_route_state(&owner) == -1);
    pending = 0; CHECK(hd_mount_route_state(&owner) == 0);
    CHECK(!memcmp(&saved, &owner, sizeof owner));
    CHECK(!rmdir(PLAYERPATH)); /* Probe never writes a character file. */
    printf("PASS: %u synthetic mount-route and authoritative-reader checks\n", checks);
    return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="gcc")
    args = parser.parse_args()
    patch_tests()
    code = PREAMBLE + (HERE / "mount-route-state.inc").read_text() + TESTS
    with tempfile.TemporaryDirectory(prefix="hollowdeep-mount-route-") as tmp:
        binary = Path(tmp) / "test"
        subprocess.run([args.cc, "-std=gnu99", "-Wall", "-Wextra", "-Werror",
                        "-I", str(ROOT / "engine/extensions"), "-x", "c", "-", "-o", str(binary)],
                       input=code, text=True, check=True, timeout=30)
        subprocess.run([str(binary)], cwd=tmp, check=True, timeout=10)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Exercise remort release boundaries without a live world or activation."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tested_remort_release", ROOT / "deploy/stage-remort-progression.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

GLOBAL = (b'#include "hollowdeep_social.h"\n'
          b'#ifdef HD74_PRIVATE_NATIVE\nextern int hd74_progress();\n#endif\n'
          b'{ "train", 46, train },\n#ifdef HD74_PRIVATE_NATIVE\n'
          b'\t{ "hprogress", 201, hd74_progress },\n#endif\n'
          b'{ "hclass", 85, hclass },\n{ "report", 242, hd_report },\n')
IO = (b'#include "mextern.h"\nvoid keep_io(void) {}\n'
      b'void disconnect(int fd) {\n\tif (Ply[fd].ply) {\n'
      b'\t\tif (Ply[fd].ply->fd > -1) {\n'
      b'\t\t\tuninit_ply(Ply[fd].ply);\n'
      b'\t\t\tsave_ply(Ply[fd].ply->name, Ply[fd].ply);\n'
      b'\t\t}\n\t\tfree_crt(Ply[fd].ply);\n\t\tPly[fd].ply = 0;\n\t}\n'
      b'\tif(Numwaiting && Numplayers < MAXPLAYERS) {\n\t\tinit_connect(fd);\n\t}\n}\n')
PLAYER = (b'#include "mextern.h"\nvoid keep_player(void) {}\n'
          b'void uninit_ply(creature *ply_ptr) {\n'
          b'#ifdef HD_NECROMANCER_PLAYTEST\n\thd_necro_skeleton_logout(ply_ptr);\n#endif\n'
          b'\tcleanup_world_links(ply_ptr);\n}\n'
          b'void update_ply(creature *ply_ptr) {\n\tlong t;\n\tint item;\n'
          b'\tchar \till, prot = 1; \t/*character is prot in a pharm room */\n\n'
          b'\tt = time(0);\n\thd79_breath_player_pulse(ply_ptr);\n}\n')
COMMAND = (b'#include "mextern.h"\nvoid keep_parser(void) {}\n'
           b'void command_loop(int fd) {\n'
           b'#ifdef HD_PET_RUNTIME_PLAYTEST\n        hd_necro_skeleton_checkpoint_all();\n#endif\n'
           b'\tif(n == DISCONNECT) disconnect(fd);\n}\n'
           b'int process_cmd(int fd, cmd *cmnd) {\n'
           b'#ifdef HD79_REST_PLAYTEST\n'
           b'\thd79_rest_before_command(Ply[fd].ply,cmdlist[cmdno].cmdstr);\n#endif\n'
           b'\treturn cmdlist[cmdno].cmdfn(Ply[fd].ply, cmnd);\n}\n')
SNAPSHOT = (b'#include "atomic_player_snapshot.h"\n'
            b'int hd_atomic_player_snapshot(const char *player_dir, const char *name, const void *compressed, size_t size) {\n'
            b'    if (!player_dir || !hd_player_name(name) || !compressed ||\n'
            b'        size == 0 || size > HD_PLAYER_COMPRESSED_LIMIT) return HD_SNAPSHOT_ERROR;\n'
            b'    dirfd = open(player_dir, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);\n'
            b'    return existing_atomic_durability_path();\n}\n')
SKELETON = (b'#include "mextern.h"\nvoid hd_necro_skeleton_logout(creature *owner) {\n'
            b'    army_session *session = find_session(owner);\n'
            b'    count = session->saved.count;\n    if (count) {\n'
            b'        expired = session->saved;\n        expired.count = 0;\n'
            b'        checkpoint(session, &expired);\n    }\n    session->owner = NULL;\n'
            b'    for (i = 0; i < count; ++i) { detach(session->pets[i]); free_crt(session->pets[i]); }\n'
            b'    memset(session, 0, sizeof *session);\n}\n')
CONJURE = (b'#include "mextern.h"\nvoid hd_cj_logout(creature *owner) {\n'
           b'    cj_session *s=by_owner(owner);\n    if(!s) return;\n'
           b'    sync_vitals(s);\n    destroy(s);\n    memset(s,0,sizeof *s);\n}\n')
GUIDANCE_BEFORE = b"static const short TRAINER_ROOMS[] = {\n    128, 1938, 2265\n};\nint keep_guidance = 7;\n"
GUIDANCE_AFTER = b"static const short TRAINER_ROOMS[] = {\n    128, 1938, 2048, 2265\n};\nint keep_guidance = 7;\n"
HELP_BEFORE = (b'print(player->fd, "HOLLOWDEEP HELP\\nStart here: welcome | help topics | hcommands mobile\\n'
               b'help <command> | help commands [page] | help search <text> [page]\\n'
               b'help hollowdeep | help social [page] | help spells [page]\\n'
               b'Skills: skills | Staff/building: dmcommands | Rules: help policy\\n'
               b'This index lists registered commands and aliases; each command enforces its requirements.\\n");\n'
               b'#ifdef HD_NECROMANCER_PLAYTEST\n'
               b'print(player->fd, "Class guide: help necromancer | help raise corpse | help conjure\\n");\n'
               b'#endif\nint live_only_help = 1;\n')
HELP_AFTER = HELP_BEFORE.replace(
    b'This index lists registered commands and aliases;',
    b'Progression: hclass progress | hclass trainer | hprogress | remort status\\n'
    b'This index lists registered commands and aliases;')
GUIDANCE_PATCH = (b"--- a/engine/extensions/hollowdeep.c\n+++ b/engine/extensions/hollowdeep.c\n"
                  b"@@ -1,3 +1,3 @@\n static const short TRAINER_ROOMS[] = {\n"
                  b"-    128, 1938, 2265\n+    128, 1938, 2048, 2265\n };\n")


def elf32(payload=b"fixture"):
    header = bytearray(20)
    header[:7] = b"\x7fELF\x01\x01\x01"
    header[18:20] = b"\x03\x00"
    return bytes(header) + payload


class RemortReleaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="remort-release-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.world = self.root / "world"
        self.source = self.world / "src_3.00"
        self.output = self.root / "candidate"
        self.source.mkdir(parents=True)
        self.originals = {
            "global.c": GLOBAL, "io.c": IO, "player.c": PLAYER, "command1.c": COMMAND,
            "atomic_player_snapshot.c": SNAPSHOT,
            "hd_necro_skeleton.c": SKELETON, "hd_conjure_runtime.c": CONJURE,
            "Makefile": b"OBJECTS = main.o\n\nfrp.new: $(OBJECTS)\n\t$(CC) -o $@ $(OBJECTS)\n",
            "hd_player_store.c": b"/* checked native store */\nint keep_store(void) { return 7; }\n",
            "hollowdeep.c": GUIDANCE_BEFORE,
            "hollowdeep_help.c": HELP_BEFORE,
            "hd_player_store.h": b"/* existing native store API */\n",
            "live_only.inc": b"/* existing mounts, identities and private features */\n",
            "frp.new": elf32(b"baseline"),
        }
        for name, data in self.originals.items():
            (self.source / name).write_bytes(data)
        (self.world / "help").mkdir()
        for name in set(release.HELP_NAMES) - set(release.NEW_HELP_NAMES):
            (self.world / "help" / name).write_bytes(b"Existing help\n")
        (self.world / "rooms").mkdir()
        for name in release.ROUTE_PATHS:
            (self.world / name).write_bytes(("native public room " + name).encode())
        self.room_baseline = release.digest((self.world / release.ROOM_PATH).read_bytes())
        self.route_baseline = {name: release.digest((self.world / name).read_bytes()) for name in release.ROUTE_PATHS}
        self.baseline = release.digest(self.originals["frp.new"])
        self.source_pins = {name: release.digest(self.originals[name]) for name in release.PATCHED_MODULES}
        self.reviewed = {name: ("reviewed " + name + "\n").encode()
                         for name in (*release.NEW_MODULES, *release.HELP_NAMES)}
        self.reviewed["reviewed_hollowdeep.c"] = GUIDANCE_AFTER
        self.reviewed["bard_trainer.py"] = (ROOT / release.BUILDER_PATH).read_bytes()
        self.build_calls = []
        self.real_run = subprocess.run

        def plan(world, *, expected_sha256):
            data = (world / release.ROOM_PATH).read_bytes()
            if release.digest(data) != expected_sha256:
                raise RuntimeError("reviewed synthetic room drift")
            return ({release.ROOM_PATH: data + b" reviewed Bard change"},
                    {name: release.digest((world / name).read_bytes()) for name in release.ROUTE_PATHS})

        self.bard = SimpleNamespace(ROOM_PATH=release.ROOM_PATH, ROUTE_IDS=(2034, 2047, 2048),
                                    plan_world_update=plan)

    @contextlib.contextmanager
    def configured(self):
        with patch.object(release, "LIVE_SOURCE_SHA256", self.source_pins), \
                patch.object(release, "ROOM_BASELINE_SHA256", self.room_baseline), \
                patch.object(release, "ROUTE_BASELINE_SHA256", self.route_baseline), \
                patch.object(release, "BASELINE_BINARY", self.baseline):
            yield

    @contextlib.contextmanager
    def staged_environment(self, build_effect=None, guidance=GUIDANCE_PATCH):
        def run(arguments, **kwargs):
            if arguments[0] == "make":
                self.build_calls.append(arguments)
                (self.output / release.BINARY).write_bytes(elf32(b"candidate"))
                if build_effect:
                    build_effect()
                return subprocess.CompletedProcess(arguments, 0)
            return self.real_run(arguments, **kwargs)

        def symbols(path):
            existing = {"main", "hd74_progress", "existing_mount_handler"}
            return existing | release.ADDED_SYMBOLS if Path(path) == self.output / release.BINARY else existing

        def undefined(path):
            return {"hollowdeep_remort.o": {"hd_store_remort", "hd_store_remort_read"},
                    "hd_player_store.o": {"hd_remort_build_reset", "hd_atomic_player_snapshot"},
                    "atomic_player_snapshot.o": {"hd_remort_blocks_save"},
                    "io.o": {"hd_remort_pending_reload", "hd_remort_forget"},
                    "player.o": {"hd_remort_pending_reload"},
                    "hd_necro_skeleton.o": {"hd_remort_pending_reload"},
                    "hd_conjure_runtime.o": {"hd_remort_pending_reload"},
                    "command1.o": {"hd_remort_pending_reload"}}[Path(path).name]

        with self.configured(), \
                patch.object(release, "reviewed_inputs", return_value=("b" * 40, guidance, self.reviewed)), \
                patch.object(release, "trainer_adapter", return_value=self.bard), \
                patch.object(release.subprocess, "run", side_effect=run), \
                patch.object(release.party, "symbols", side_effect=symbols), \
                patch.object(release.previous, "undefined_symbols", side_effect=undefined), \
                contextlib.redirect_stdout(io.StringIO()):
            yield

    def stage(self):
        return release.stage(self.world, self.output, release.PARENT)

    def checksum(self):
        return release.digest((self.output / "manifest.json").read_bytes())

    def test_pending_review_stops_before_reading_git_or_creating_output(self):
        with self.configured(), patch.dict(release.LIVE_SOURCE_SHA256, {"Makefile": None}), \
                patch.object(release, "reviewed_inputs") as reviewed, self.assertRaises(RuntimeError):
            self.stage()
        reviewed.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_whole_source_pins_reject_unreviewed_surrounding_edits(self):
        operations = {"global.c": release.patch_commands, "Makefile": release.patch_makefile,
                      "hd_player_store.c": release.patch_store,
                      "atomic_player_snapshot.c": release.patch_atomic_snapshot,
                      "hollowdeep_help.c": release.patch_help,
                      **{name: lambda data, name=name: release.patch_runtime(name, data)
                         for name in release.CORE_REPLACEMENTS}}
        with self.configured():
            for name, operation in operations.items():
                with self.subTest(name=name), self.assertRaises(RuntimeError):
                    operation(self.originals[name] + b"/* unreviewed change */\n")

    def test_native_help_preserves_expanded_banner_and_private_handlers_exactly(self):
        with self.configured():
            result = release.patch_help(HELP_BEFORE)
        self.assertEqual(result, HELP_AFTER)
        self.assertEqual(result.replace(release.HELP_PROGRESSION_LINE, b""), HELP_BEFORE)
        self.assertEqual(result.count(release.HELP_PROGRESSION_LINE), 1)
        self.assertIn(b"help topics | hcommands mobile", result)
        self.assertIn(b"help spells [page]", result)
        self.assertIn(b"help necromancer | help raise corpse | help conjure", result)
        self.assertEqual(release.PUBLIC_DIFF_MODULES, ("hollowdeep.c",))
        for data in (HELP_BEFORE.replace(release.NATIVE_HELP_BANNER_PREFIX, b"changed"),
                     HELP_BEFORE + release.NATIVE_HELP_BANNER_PREFIX + release.HELP_BANNER_END, HELP_AFTER):
            with self.subTest(data=data), self.configured(), \
                    patch.dict(release.LIVE_SOURCE_SHA256, {"hollowdeep_help.c": release.digest(data)}), \
                    self.assertRaises(RuntimeError):
                release.patch_help(data)

    def test_public_help_change_is_limited_to_the_single_reviewed_progression_line(self):
        before = b'print(player->fd, "HOLLOWDEEP HELP\\n' + release.HELP_BANNER_END + b'");\n'
        after = before.replace(release.HELP_BANNER_END, release.HELP_PROGRESSION_LINE + release.HELP_BANNER_END)
        release.validate_reviewed_help(before, after)
        for original, changed in ((before, before), (before, after + b"unreviewed command\n"),
                                  (before, after.replace(b"HOLLOWDEEP HELP", b"other help")),
                                  (before * 2, after * 2), (after, after)):
            with self.subTest(original=original, changed=changed), self.assertRaises(RuntimeError):
                release.validate_reviewed_help(original, changed)

    def test_build_cannot_replace_native_help_with_the_short_portable_helper(self):
        with self.staged_environment(build_effect=lambda: (self.output / "src_3.00/hollowdeep_help.c").write_bytes(
                b"short portable helper without native topics\n")), self.assertRaises(RuntimeError):
            self.stage()
        self.assertFalse((self.output / "manifest.json").exists())
        self.assertEqual((self.source / "hollowdeep_help.c").read_bytes(), HELP_BEFORE)

    def test_command_registration_preserves_existing_handlers_and_protects_help_number(self):
        with self.configured():
            result = release.patch_commands(GLOBAL)
            for line in (b'{ "train", 46, train },', b'{ "hclass", 85, hclass },',
                         b'{ "report", 242, hd_report },'):
                self.assertIn(line, result)
            self.assertEqual(result.count(b'{ "remort", 243, hd_remort }'), 1)
            self.assertEqual(result.count(b'{ "rebirth", 243, hd_remort }'), 1)
            self.assertEqual(result.count(b'{ "hprogress", 201, hd_remort_progress }'), 1)
            self.assertNotIn(b"extern int hd74_progress", result)
            for extra in (b'{ "occupied", 243, occupied },\n', b'{ "rebirth", 400, other },\n'):
                data = GLOBAL + extra
                with patch.dict(release.LIVE_SOURCE_SHA256, {"global.c": release.digest(data)}), \
                        self.assertRaises(RuntimeError):
                    release.patch_commands(data)

    def test_runtime_guards_preserve_cleanup_and_do_not_change_ordinary_saves(self):
        with self.configured():
            output = {name: release.patch_runtime(name, self.originals[name])
                      for name in release.CORE_REPLACEMENTS}
        io_source = output["io.c"]
        self.assertIn(b"uninit_ply(Ply[fd].ply);", io_source)
        self.assertIn(b"if (!hd_remort_pending_reload(Ply[fd].ply))", io_source)
        self.assertEqual(io_source.count(b"save_ply(Ply[fd].ply->name, Ply[fd].ply);"), 1)
        self.assertLess(io_source.index(b"free_crt(Ply[fd].ply);"), io_source.index(b"hd_remort_forget(fd);"))
        self.assertLess(io_source.index(b"hd_remort_forget(fd);"), io_source.index(b"if(Numwaiting"))
        self.assertIn(b"cleanup_world_links(ply_ptr);", output["player.c"])
        self.assertLess(output["player.c"].index(b"if (hd_remort_pending_reload(ply_ptr)) return;"),
                        output["player.c"].index(b"hd79_breath_player_pulse(ply_ptr);"))
        self.assertIn(b"if (!hd_remort_pending_reload(ply_ptr))", output["player.c"])
        parser = output["command1.c"]
        self.assertIn(b"if (!Ply[fd].ply || !hd_remort_pending_reload(Ply[fd].ply))", parser)
        self.assertIn(b"if(n == DISCONNECT) disconnect(fd);", parser)
        for command in (b"remort", b"rebirth", b"hprogress"):
            self.assertIn(b'strcmp(cmdlist[cmdno].cmdstr, "' + command + b'")', parser)
        for name, cleanup in (("hd_necro_skeleton.c", b"session->owner = NULL;"),
                              ("hd_conjure_runtime.c", b"destroy(s);")):
            self.assertIn(b"if (!hd_remort_pending_reload(owner))", output[name])
            self.assertIn(cleanup, output[name])
            self.assertIn(b"memset(", output[name])
        self.assertIn(b"detach(session->pets[i]); free_crt(session->pets[i]);", output["hd_necro_skeleton.c"])

    def test_missing_or_duplicated_runtime_anchor_is_rejected(self):
        with self.configured():
            for name, replacements in release.CORE_REPLACEMENTS.items():
                before = replacements[0][0]
                for data in (self.originals[name].replace(before, b"changed"), self.originals[name] + before):
                    with self.subTest(name=name), \
                            patch.dict(release.LIVE_SOURCE_SHA256, {name: release.digest(data)}), \
                            self.assertRaises(RuntimeError):
                        release.patch_runtime(name, data)

    def test_compiled_cleanup_guards_skip_only_pending_writes_and_keep_cache_destruction(self):
        compiler = shutil.which("cc")
        if compiler is None:
            self.skipTest("A C compiler is required for the cleanup guard contract")
        (self.root / "mextern.h").write_text("/* synthetic declarations are in the test preamble */\n")
        (self.root / "hollowdeep_remort.h").write_text("int hd_remort_pending_reload(const creature *);\n")
        preamble = r'''
#include <string.h>
typedef struct creature { int unused; } creature;
typedef struct roster { int count; } roster;
typedef struct army_session { creature *owner; roster saved; creature *pets[1]; } army_session;
typedef struct cj_session { creature *owner; int cached; } cj_session;
army_session army;
cj_session conjure;
roster expired;
int count, i, pending, writes, detached, freed, destroyed;
int hd_remort_pending_reload(const creature *owner) { (void)owner; return pending; }
army_session *find_session(creature *owner) { (void)owner; return &army; }
cj_session *by_owner(creature *owner) { (void)owner; return &conjure; }
void checkpoint(army_session *s, roster *r) { (void)s; (void)r; ++writes; }
void detach(creature *pet) { (void)pet; ++detached; }
void free_crt(creature *pet) { (void)pet; ++freed; }
void sync_vitals(cj_session *s) { (void)s; ++writes; }
void destroy(cj_session *s) { (void)s; ++destroyed; }
'''
        main = r'''
int main(void) {
    creature owner, pet;
    for (pending = 0; pending <= 1; ++pending) {
        int expected = 1;
#ifdef HD74_PRIVATE_NATIVE
        if (pending) expected = 0;
#endif
        memset(&army, 0, sizeof army);
        memset(&conjure, 0, sizeof conjure);
        army.owner = conjure.owner = &owner;
        army.saved.count = 1;
        army.pets[0] = &pet;
        conjure.cached = 7;
        writes = detached = freed = destroyed = 0;
        hd_necro_skeleton_logout(&owner);
        if (writes != expected || detached != 1 || freed != 1 ||
            army.owner || army.saved.count || army.pets[0]) return 1;
        writes = 0;
        hd_cj_logout(&owner);
        if (writes != expected || destroyed != 1 || conjure.owner || conjure.cached) return 2;
    }
    return 0;
}
'''
        with self.configured():
            patched = b"\n".join(release.patch_runtime(name, self.originals[name])
                                  for name in ("hd_necro_skeleton.c", "hd_conjure_runtime.c"))
        source = self.root / "cleanup-contract.c"
        source.write_text(preamble + patched.decode() + main)
        for native in (False, True):
            executable = self.root / ("cleanup-native" if native else "cleanup-portable")
            flags = ["-DHD74_PRIVATE_NATIVE"] if native else []
            subprocess.run([compiler, "-std=gnu89", "-Wall", "-Wextra", "-Werror", *flags,
                            str(source), "-o", str(executable)], check=True, capture_output=True, timeout=15)
            subprocess.run([str(executable)], check=True, capture_output=True, timeout=5)

    def test_store_include_is_trailing_and_build_adds_only_one_object(self):
        with self.configured():
            original = self.originals["hd_player_store.c"]
            self.assertEqual(release.patch_store(original), original +
                             b'\n#ifdef HD74_PRIVATE_NATIVE\n#include "hd_remort_store.inc"\n#endif\n')
            updated = release.patch_makefile(self.originals["Makefile"])
            self.assertEqual(updated.count(b"hollowdeep_remort.o"), 1)
            self.assertIn(b"OBJECTS = main.o", updated)

    def test_atomic_cleanup_fence_precedes_file_io_and_preserves_durability(self):
        with self.configured():
            result = release.patch_atomic_snapshot(SNAPSHOT)
            self.assertLess(result.index(b"hd_remort_blocks_save(name)"), result.index(b"open(player_dir"))
            self.assertIn(b"return existing_atomic_durability_path();", result)
            self.assertEqual(result.count(b"if (hd_remort_blocks_save(name))"), 1)
            for data in (SNAPSHOT + b"extern int hd_remort_blocks_save(const char *);\n",
                         SNAPSHOT.replace(b"#include", b"#wrong", 1),
                         SNAPSHOT.replace(b"size == 0", b"size < 1", 1)):
                with patch.dict(release.LIVE_SOURCE_SHA256, {"atomic_player_snapshot.c": release.digest(data)}), \
                        self.assertRaises(RuntimeError):
                    release.patch_atomic_snapshot(data)

    def test_stage_preserves_live_files_and_unrelated_native_source(self):
        before = {str(p.relative_to(self.world)): p.read_bytes() for p in self.world.rglob("*") if p.is_file()}
        with self.staged_environment():
            manifest = self.stage()
            self.assertEqual(release.tested_manifest(self.output, self.checksum()), manifest)
        after = {str(p.relative_to(self.world)): p.read_bytes() for p in self.world.rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.assertEqual((self.output / "src_3.00/live_only.inc").read_bytes(), self.originals["live_only.inc"])
        self.assertEqual((self.output / "src_3.00/hollowdeep_help.c").read_bytes(), HELP_AFTER)
        self.assertEqual(set(manifest["candidate"]), release.TARGETS)
        self.assertEqual(set(manifest["world_inputs"]), release.ROUTE_PATHS)
        self.assertEqual((self.output / "rooms/r02048").read_bytes(), before["rooms/r02048"] + b" reviewed Bard change")
        self.assertFalse((self.output / "rooms/r02034").exists())
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)
        self.assertEqual(len(self.build_calls), 1)
        for flag in release.party.FLAGS:
            self.assertIn(flag + "=1", self.build_calls[0])

    def test_unknown_binary_existing_new_file_or_missing_header_stops_before_output(self):
        for path, value in ((self.source / "frp.new", elf32(b"wrong release")),
                            (self.source / "hollowdeep_remort.h", b"already exists"),
                            (self.source / "hd_player_store.h", None)):
            original = path.read_bytes() if path.exists() else None
            if value is None:
                path.unlink()
            else:
                path.write_bytes(value)
            with self.subTest(path=path.name), self.staged_environment(), self.assertRaises(RuntimeError):
                self.stage()
            self.assertFalse(self.output.exists())
            if original is None:
                path.unlink()
            else:
                path.write_bytes(original)
        self.assertFalse(self.build_calls)

    def test_candidate_location_cannot_overlap_world_or_follow_symlink(self):
        existing = self.root / "existing"
        existing.mkdir()
        alias = self.root / "alias"
        alias.symlink_to(self.world / "new-candidate")
        for destination in (existing, self.world, self.world / "nested", alias):
            with self.configured(), patch.object(release, "reviewed_inputs") as reviewed, self.assertRaises(RuntimeError):
                release.stage(self.world, destination, release.PARENT)
            reviewed.assert_not_called()

    def test_builder_assignment_on_any_public_route_room_blocks_staging(self):
        registry = self.world / "hollowdeep-data/builders.db"
        registry.parent.mkdir()
        for number in self.bard.ROUTE_IDS:
            registry.write_text(f"HOLLOWDEEP_BUILDERS 1\n1\nReplaybuilder {number} {number}\n")
            with self.subTest(number=number), self.staged_environment(), self.assertRaises(RuntimeError):
                self.stage()
            self.assertFalse(self.output.exists())
        self.assertFalse(self.build_calls)

    def test_zero_fuzz_patch_failure_preserves_live_and_never_builds(self):
        with self.staged_environment(guidance=GUIDANCE_PATCH.replace(b"128, 1938, 2265", b"128, 9999, 2265")), \
                self.assertRaises(subprocess.CalledProcessError):
            self.stage()
        self.assertEqual((self.source / "hollowdeep.c").read_bytes(), GUIDANCE_BEFORE)
        self.assertFalse((self.output / "manifest.json").exists())
        self.assertFalse(self.build_calls)

    def test_unrelated_source_or_route_drift_prevents_manifest(self):
        for name in ("src_3.00/live_only.inc", "rooms/r02034"):
            with self.subTest(name=name):
                destination = self.root / ("candidate-" + Path(name).name)
                original = (self.world / name).read_bytes()
                self.output = destination
                with self.staged_environment(build_effect=lambda: (self.world / name).write_bytes(b"concurrent change")), \
                        self.assertRaises(RuntimeError):
                    self.stage()
                self.assertFalse((destination / "manifest.json").exists())
                (self.world / name).write_bytes(original)

    def test_binary_architecture_fixture_markers_and_exact_symbols_are_required(self):
        candidate = self.root / "binary"
        baseline = self.source / "frp.new"
        for data in (b"\x7fELF\x02" + b"x" * 30, elf32().replace(b"\x03\x00", b"\x3e\x00", 1),
                     *(elf32(marker) for marker in release.FORBIDDEN_MARKERS)):
            candidate.write_bytes(data)
            with self.assertRaises(RuntimeError):
                release.validate_binary(candidate, baseline)
        candidate.write_bytes(elf32())
        for added in (set(), release.ADDED_SYMBOLS - {"hd_store_remort"}, release.ADDED_SYMBOLS | {"fixture"}):
            with patch.object(release.party, "symbols", side_effect=lambda p: {"main"} | added
                              if Path(p) == candidate else {"main"}), self.assertRaises(RuntimeError):
                release.validate_binary(candidate, baseline)

    def test_linkage_rejects_legacy_save_and_each_missing_runtime_guard(self):
        expected = {"hollowdeep_remort.o": {"hd_store_remort", "hd_store_remort_read"},
                    "hd_player_store.o": {"hd_remort_build_reset", "hd_atomic_player_snapshot"},
                    "atomic_player_snapshot.o": {"hd_remort_blocks_save"},
                    "io.o": {"hd_remort_pending_reload", "hd_remort_forget"},
                    "player.o": {"hd_remort_pending_reload"}, "command1.o": {"hd_remort_pending_reload"},
                    "hd_necro_skeleton.o": {"hd_remort_pending_reload"},
                    "hd_conjure_runtime.o": {"hd_remort_pending_reload"}}
        with patch.object(release.previous, "undefined_symbols", side_effect=lambda p: expected[Path(p).name]):
            release.validate_native_linkage(self.source)
        bad = [(name, set()) for name in expected]
        bad += [("hollowdeep_remort.o", {"hd_store_remort", "hd_store_remort_read", "save_ply"}),
                ("hd_player_store.o", {"hd_remort_build_reset"}),
                ("io.o", {"hd_remort_pending_reload"})]
        for name, symbols in bad:
            mapping = dict(expected)
            mapping[name] = symbols
            with self.subTest(name=name, symbols=symbols), \
                    patch.object(release.previous, "undefined_symbols", side_effect=lambda p: mapping[Path(p).name]), \
                    self.assertRaises(RuntimeError):
                release.validate_native_linkage(self.source)

    def test_candidate_and_manifest_tampering_never_delegates_activation(self):
        with self.staged_environment():
            original = self.stage()
            checksum = self.checksum()
            with patch.object(release.party, "activate") as activate:
                with self.assertRaises(RuntimeError):
                    release.activate(self.output, "0" * 64, self.root / "helpers")
                target = self.output / "src_3.00/hollowdeep_remort.c"
                target.write_bytes(target.read_bytes() + b"changed")
                with self.assertRaises(RuntimeError):
                    release.activate(self.output, checksum, self.root / "helpers")
                target.write_bytes(self.reviewed["hollowdeep_remort.c"])
                for key, value in (("parent_commit", "a" * 40), ("format", "wrong"),
                                   ("world_inputs", {}), ("source_inputs", {"../outside.c": "a" * 64})):
                    changed = dict(original)
                    changed[key] = value
                    (self.output / "manifest.json").write_text(json.dumps(changed))
                    with self.subTest(key=key), self.assertRaises(RuntimeError):
                        release.activate(self.output, self.checksum(), self.root / "helpers")
                activate.assert_not_called()

    def test_previous_journal_requires_exact_complete_class_release(self):
        journal = self.root / "class-progression.json"
        with patch.object(release, "PREVIOUS_JOURNAL", journal), \
                patch.object(release.party.support, "protected_dir"):
            for record in ({"status": "running", "payload_sha256": release.PREVIOUS_PAYLOAD_SHA256},
                           {"status": "rolled-back", "payload_sha256": release.PREVIOUS_PAYLOAD_SHA256},
                           {"status": "complete", "payload_sha256": "0" * 64}):
                journal.write_text(json.dumps(record))
                with self.subTest(record=record), self.assertRaises(RuntimeError):
                    release.check_previous_release()
            journal.write_text(json.dumps({"status": "complete", "payload_sha256": release.PREVIOUS_PAYLOAD_SHA256}))
            release.check_previous_release()

    def test_activation_keeps_existing_guards_and_checks_previous_journal_inside_callback(self):
        with self.staged_environment():
            self.stage()
            helpers = self.root / "helpers"
            with patch.object(release.party, "activate") as activate, \
                    patch.object(release, "check_previous_release") as prior:
                release.activate(self.output, self.checksum(), helpers)
                prior.assert_not_called()
                self.assertEqual(activate.call_args.args, (self.output, self.checksum(), helpers))
                arguments = activate.call_args.kwargs
                self.assertEqual(arguments["journal"], "remort-progression")
                self.assertEqual(arguments["baseline_binary"], self.baseline)
                self.assertEqual(arguments["targets"], release.TARGETS)
                self.assertIs(arguments["allow_existing_clans"], True)
                arguments["verify_world"](self.world)
                prior.assert_called_once()
                (self.world / "rooms/r02047").write_bytes(b"changed public route")
                with self.assertRaises(RuntimeError):
                    arguments["verify_world"](self.world)

    def test_wrong_parent_is_rejected_before_git(self):
        for parent in (None, "main", release.PARENT[:8], "a" * 40):
            with patch.object(release, "git") as git, self.assertRaises(RuntimeError):
                release.reviewed_inputs(parent)
            git.assert_not_called()

    def test_dirty_checkout_and_unreviewed_extension_paths_are_rejected(self):
        def git(*arguments):
            if arguments[:2] == ("rev-parse", "--verify"):
                return release.PARENT.encode()
            if arguments[0] == "status":
                return b" M engine/extensions/hollowdeep_remort.c\n"
            raise AssertionError(arguments)

        with patch.object(release, "git", side_effect=git), self.assertRaises(RuntimeError):
            release.reviewed_inputs(release.PARENT)

        def changed(*arguments):
            if arguments[:2] == ("rev-parse", "--verify"):
                return release.PARENT.encode()
            if arguments[0] == "status":
                return b""
            if arguments == ("rev-parse", "HEAD"):
                return b"b" * 40
            if "--name-only" in arguments:
                return b"engine/extensions/unknown_world_changer.c\n"
            raise AssertionError(arguments)

        with patch.object(release, "git", side_effect=changed), \
                patch.object(release.subprocess, "run"), self.assertRaises(RuntimeError):
            release.reviewed_inputs(release.PARENT)


if __name__ == "__main__":
    unittest.main()

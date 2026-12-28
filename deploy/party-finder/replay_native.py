#!/usr/bin/env python3
"""Fresh archive-only ELF32 Party Finder replay; never accept a live world."""
import argparse
import importlib.util
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time

from stage_native import stage

ROOT = Path(__file__).resolve().parents[2]

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def run(args):
    manage = module("finder_manage", ROOT / "engine/manage.py")
    runtime = module("finder_runtime", ROOT / "engine/tests/test_runtime.py")
    with tempfile.TemporaryDirectory(prefix="hollowdeep-finder-replay-") as tmp:
        base = Path(tmp)
        world = manage.prepare_archive(args.archive.resolve(), base / "world", "Realmkeeper")
        # The original archive does not contain the o09 object shard. The
        # native template creator properly refuses missing records rather
        # than guessing they are empty. Provision an explicit all-zero
        # ELF32 fixture shard in this fresh temporary world only. Refuse
        # any existing shard rather than replacing original data.
        with (world / "objmon" / "o09").open("xb") as fixture:
            fixture.write(bytes(352 * 100))
        source = base / "finder-source"
        stage(world / manage.SOURCE_DIR, source)
        # Source-only transform output is independent of the prepared world.
        env = os.environ.copy()
        env["CC"] = args.cc
        subprocess.run(["sh", str(Path(__file__).with_name("test_native.sh")), str(source)],
                       env=env, check=True, timeout=45)
        build = subprocess.run(["make", "-C", str(source), "-j2", f"CC={args.cc}"],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=240)
        if build.returncode:
            raise RuntimeError("Staged build failed:\n" + build.stdout[-10000:])
        executable = source / "frp.new"
        if executable.read_bytes()[:5] != b"\x7fELF\x01":
            raise RuntimeError("Expected staged ELF32 engine")
        print("PASS: native Finder staged and linked as ELF32", flush=True)
        # No build replacement in the source world, and no externally supplied
        # bind, host, port, character data, credentials, or world directory.
        port = runtime.available_port(None)
        passwords = [secrets.token_hex(6) for _ in range(4)]
        env["HOLLOWDEEP_BIND"] = "127.0.0.1"
        clients = []
        process = None
        with (base / "engine.log").open("ab") as log:
            try:
                process = subprocess.Popen([str(executable), str(port), "-r"], cwd=world,
                    env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
                def create(name, password, prompt=runtime.PROMPT):
                    c = runtime.connect(port, process, passwords, prompt_pattern=prompt)
                    clients.append(c)
                    c.create(name, password)
                    return c
                hero = create("Finderhero", passwords[0])
                peer = create("Finderpeer", passwords[1])
                scout = create("Finderscout", passwords[2])
                owner = create("Realmkeeper", passwords[3], runtime.PLAIN_PROMPT)
                hero.command("firststeps", ("YOUR FIRST STEPS | Level 1", "No wielded item", "hclass progress", "Guidance only"))
                peer.command("firststeps combat", ("YOUR FIRST STEPS", "help flee", "loot corpses"))
                hero.command("firststeps magic", ("spells lists", "always name an enemy"))
                hero.command("firststeps party", re.compile(r"hparty finder[\s\S]*RSVP does not join\s+a party\."))
                hero.command("firststeps Finderpeer", "Use firststeps")
                hero.command("help firststeps", "personal beginner guidance")
                print("PASS: personal first steps, topic navigation, target rejection and help", flush=True)
                guide = hero.command("huntguide", ("OCEANCREST HUNTING GUIDE", "Your level 1", "Hunting Trail | recommended L1-10", "Dunes | recommended L1-5", "Grain sparrow"))
                if "Piers | recommended" in guide or "Ruins | recommended" in guide:
                    raise RuntimeError("Guide recommended areas outside the player's level")
                hero.command("huntguide piers", ("north, northeast x2", "Above your current level", "Netmakers Landing"))
                hero.command("huntguide all", ("Marsh | recommended L5-9", "Ruins | recommended L10-15"))
                here = hero.command("huntguide here", "OCEANCREST HUNTING GUIDE")
                # Stock world has no added hunting entrances: never claim one
                # exists in this replay simply because the catalog says so.
                if "Documented entrance visible here" in here:
                    raise RuntimeError("Guide claimed a stock-world hunting entrance")
                hero.command("help huntguide", "huntguide [all|here|streets", paginate=True)
                print("PASS: live guide level filtering, route directions, current-room guard and help", flush=True)
                initial = hero.command("cooldowns", ("YOUR NATIVE COOLDOWNS", "search:", "Timer clear does not mean usable"))
                if "haste:" in initial or "meditate:" in initial or "peek:" in initial:
                    raise RuntimeError("Cooldowns exposed another class's skill timers")
                hero.command("search", ())
                waiting = hero.command("skills cooldowns", "YOUR NATIVE COOLDOWNS")
                match = re.search(r"search: ([1-7]) seconds remaining", waiting)
                if not match:
                    raise RuntimeError(f"Search did not expose its actual live cooldown: {waiting!r}")
                peer.command("cooldowns", "search: timer clear")
                hero.command("cooldowns Finderpeer", "Usage: cooldowns")
                hero.command("help cooldowns", "view your native timer gates", paginate=True)
                print("PASS: own native search countdown, class filtering, alias, privacy, and help", flush=True)
                hero.command("proficiencies", ("YOUR COMBAT PROFICIENCIES", "Weapon skills", "Magic realms", "accuracy bonus", "Earth", "Water"))
                peer.command("prof", ("YOUR COMBAT PROFICIENCIES", "Blunt", "points"))
                hero.command("prof Finderpeer", "Usage: proficiencies")
                hero.command("help proficiencies", "your own weapon and magic points")
                print("PASS: own native proficiency points, percentages, alias, target rejection and help", flush=True)
                hero.command("skillmaster", ("SKILLMASTER - PREVIEW ONLY", "Darkvision: level 5, 3 points, 30000 gold.", "Points balance unavailable"))
                hero.command("skills trainer darkvision", ("SKILLMASTER - PREVIEW ONLY", "proposed minimum"))
                hero.command("skills learn darkvision", "purchasing is not enabled")
                hero.command("skillmaster Finderpeer", "Use skillmaster")
                hero.command("help skillmaster", re.compile(r"preview\s+proposed\s+permanent\s+lessons"), paginate=True)
                print("PASS: native Skillmaster preview, detail, denied purchase and help", flush=True)
                hero.command("daily", re.compile(
                    r"YOUR NATIVE DAILY USES[\s\S]*broadcast: 5/5 remaining[\s\S]*magic track:"
                    r"[\s\S]*not\s+your\s+casting\s+class"))
                hero.command("skills daily", "broadcast: 5/5 remaining")
                hero.command("daily Finderpeer", "Usage: daily")
                hero.command("help daily", "view your native daily quotas", paginate=True)
                peer.command("daily", "broadcast: 5/5 remaining")
                hero.command("broadcast", "Send what?")
                hero.command("daily", "broadcast: 5/5 remaining")
                print("PASS: native daily aliases, own class and quota view, malformed broadcast rejection", flush=True)
                hero.command("hparty", "Party: Solo")
                hero.command("hparty finder", "Your listing lasts 15 minutes")
                peer.command("hparty find", "No active listings match.")
                hero.command("hparty offer hunt oceancrest", "Your listing is active for 15 minutes.")
                peer.command("hparty find hunt", ("Finderhero", "oceancrest", "1 matching"))
                scout.command("hparty find quest", "No active listings match.")
                hero.command("hparty offer quest kista", "Wait 30 seconds")
                peer.command("hparty find hunt", ("Finderhero", "oceancrest"))
                # Online-only scheduled events. RSVP does not group or reveal
                # guest names to anyone other than the organizer.
                hero.command("hparty schedule hunt oceancrest 15", ("Your event is scheduled", "1/8 reserved"))
                peer.command("hparty events", ("Finderhero", "hunt at oceancrest", "1/8 reserved"))
                scout.command("hparty events", ("Finderhero | hunt at oceancrest", "1/8 reserved"))
                peer.command("hparty rsvp Finderhero", ("RSVP reserved", "2/8 reserved"))
                peer.command("hparty", "Party: Solo")
                hero.command("hparty eventstatus", ("2/8 reserved", "Finderpeer"))
                board = scout.command("hparty events", ("Finderhero | hunt at oceancrest", "2/8 reserved"))
                if "  Finderpeer\n" in board or "RSVPs (visible to the host only)" in board:
                    raise RuntimeError("Event Board disclosed guest roster to an unrelated player")
                scout.command("hparty eventstatus", "no active event or RSVP")
                peer.command("hparty eventcancel", "Only the host may cancel")
                peer.command("hparty unrsvp", "reservation was removed")
                hero.command("hparty eventstatus", ("1/8 reserved", "No reservations yet"))
                hero.command("hparty eventcancel", "Your event was cancelled")
                peer.command("hparty rsvp Finderhero", "No open event by that host")
                hero.command("hparty schedule bounty kista 10", "Wait 60 seconds")
                scout.command("hparty schedule training any 5", "Your event is scheduled")
                peer.command("hparty rsvp Finderscout", "RSVP reserved")
                owner.command("hmoderate mute Finderscout 1", "muted for 1")
                peer.command("hparty eventstatus", "no active event or RSVP")
                peer.command("hparty events", "No events on this page")
                owner.command("hmoderate unmute Finderscout", "may chat again")
                peer.command("hparty events", "No events on this page")
                print("PASS: event scheduling, RSVP, no automatic grouping, cancellation, roster privacy and moderation withdrawal", flush=True)
                peer.command("follow Finderhero", "You start following Finderhero.")
                hero.command("group", ("Party: Leader", "Finderpeer"))
                peer.command("party", ("Party: Member", "Finderhero"))
                hero.command("hparty", ("PARTY LEADER: Finderhero", "Finderpeer"))
                hero.command("hparty huntplan", ("PARTY HUNT PLAN", "2 members | Levels 1-1", "Hunting Trail (L1-10)", "Dunes (L1-5)", "Wharf rat"))
                peer.command("hparty huntplan", ("PARTY HUNT PLAN", "2 members | Levels 1-1"))
                isolated_plan = scout.command("hparty huntplan", "Gather 2-8 eligible party members")
                if "PARTY HUNT PLAN" in isolated_plan or "Levels 1-1" in isolated_plan:
                    raise RuntimeError("Hunt plan reached an unrelated player")
                hero.command("hparty huntplan Finderpeer", "your current party only")
                hero.command("help hparty", "hparty huntplan", paginate=True)
                print("PASS: native party hunt plan, follower access, outsider isolation and help", flush=True)
                peer.command("hparty readycheck", "Only the party leader")
                # Drain public room traffic (e.g. character login messages) before
                # checking the outsider for ready-check-specific output.
                scout.command("hparty readystatus", "No active ready check")
                hero.command("hparty readycheck", ("1/2 ready", "Finderpeer: Pending"))
                peer.read_until("Your party leader started a ready check")
                isolated = scout.command("hparty readystatus", "No active ready check")
                # A same-room bystander may legitimately see normal player names.
                # Require that no ready-check-specific notice, roster row, or
                # status reaches them, including buffered asynchronous output.
                if any(token in isolated for token in (
                        "Ready check:", "Finderhero: Ready", "Finderpeer: Pending",
                        "Finderpeer: Ready", "Finderpeer: Not ready",
                        "started a ready check", "Everyone is ready")):
                    raise RuntimeError(f"Ready check leaked to an unrelated player: {isolated!r}")
                peer.command("hparty ready", ("2/2 ready", "Everyone is ready"))
                hero.command("hparty readystatus", ("2/2 ready", "Finderpeer: Ready"))
                peer.command("hparty notready", "Finderpeer: Not ready")
                hero.command("hparty readystatus", ("1/2 ready", "Finderpeer: Not ready"))
                # Create a known test object in the disposable world using the
                # normal native DM template and inventory commands; no player
                # save or private world is supplied to this runner.
                owner.command("*ocreate 910 armor bronze-mail apply", "Template 910 created and saved")
                owner.command("*create 910", "added to your inventory")
                owner.command("give bronze Finderhero", "You give")
                hero.command("id bronze", ("You identify", "bronze mail"))
                hero.command("compare bronze", ("EQUIPMENT COMPARISON", "Candidate: bronze mail", "Slot body: empty"))
                hero.command("wear bronze", "You wear")
                owner.command("*ocreate 911 armor silver-mail apply", "Template 911 created and saved")
                owner.command("*oset 911 armor 4 apply", "Template stat saved.")
                owner.command("*create 911", "added to your inventory")
                owner.command("give silver Finderhero", "You give")
                hero.command("compare silver", ("Candidate: silver mail", "Slot body: bronze mail", "Change: protection +3"))
                hero.command("compare bronze", "already equipped")
                peer.command("compare silver", "visible item")
                hero.command("help compare", "compare <item keyword> [number]", paginate=True)
                hero.command("id silver", ("You identify", "silver mail"))
                hero.command("remove bronze", "You remove")
                print("PASS: compare actual equipped armor, raw delta, isolation, no automatic swap, help", flush=True)
                hero.command("showid say bronze", ('You say, "[ID] bronze mail', "AC", "gold"))
                peer.read_until('says, "[ID] bronze mail')
                scout.read_until('says, "[ID] bronze mail')
                hero.command("showid gtalk bronze", 'group mentioned, "[ID] bronze mail')
                peer.read_until('group mentioned, "[ID] bronze mail')
                outsider = scout.command("inventory", "You have:")
                if 'group mentioned, "[ID]' in outsider:
                    raise RuntimeError("ShowID group channel leaked outside the party")
                # Honor actual native security approval. Retry only after a
                # specific pending-security response; a successful send occurs once.
                deadline = time.monotonic() + 45
                while True:
                    sent = hero.command("showid broadcast bronze", re.compile(r"Message broadcast\.|You may not do that yet\."))
                    if "Message broadcast." in sent:
                        break
                    if time.monotonic() >= deadline:
                        raise RuntimeError("Native broadcast security approval remained pending")
                    time.sleep(1)
                hero.command("daily", "broadcast: 4/5 remaining")
                hero.command("skills daily", "broadcast: 4/5 remaining")
                peer.read_until('broadcasted, "[ID] bronze mail')
                peer.command("daily", "broadcast: 5/5 remaining")
                scout.read_until('broadcasted, "[ID] bronze mail')
                hero.command("showid say nonesuch", "visible item")
                hero.command("showid tell bronze", "Use showid")
                print("PASS: real ShowID identification, SAY, party chat, broadcast and invalid arguments", flush=True)
                peer.command("follow Finderpeer", "You stop following Finderhero.")
                hero.command("hparty readystatus", "No active ready check")
                peer.command("hparty ready", "No active ready check")
                print("PASS: authenticated party ready check, explicit answers, outsider isolation and departure invalidation", flush=True)
                hero.command("hparty off", "listing was removed")
                peer.command("hparty find", "No active listings match.")
                print("PASS: three authenticated players, filters, cooldown, listing withdrawal, existing party behavior", flush=True)
                hero.command("hparty offer bounty kista", "Your listing is active")
                owner.command("hparty finder", "eligible online adventurers only")
                owner.command("hmoderate mute Finderhero 1", "muted for 1")
                peer.command("hparty find", "No active listings match.")
                hero.command("hparty offer bounty any", "eligible online adventurers only")
                hero.command("showid say bronze", "You are muted")
                hero.command("showid broadcast bronze", "You are muted")
                hero.command("showid gtalk bronze", "You are muted")
                hero.command("daily", "broadcast: 4/5 remaining")
                owner.command("hmoderate unmute Finderhero", "may chat again")
                peer.command("hparty find", "No active listings match.")
                hero.command("hparty offer explore any", "Your listing is active")
                owner.command("hstaff grant Finderhero mod", "now has the mod role")
                peer.command("hparty find", "No active listings match.")
                owner.command("hstaff revoke Finderhero", "now has the player role")
                peer.command("hparty find", "No active listings match.")
                print("PASS: staff visibility, mute/unmute and role changes withdraw listings without resurrection", flush=True)
                # Staff-only observation uses resolved gameplay commands, not raw
                # input or a socket mirror. Other clients remain unaffected.
                hero.command("spy Finderpeer", "Admin or owner permission required")
                owner.command("*spy Finderhero", "Spy active on Finderhero")
                hero.read_until("Staff gameplay observation started", prompt=True)
                hero.command("inventory", "You have:")
                owner.read_until(("[Spy Finderhero command] inventory", "[Spy Finderhero view] You have:"), prompt=True)
                hero.send("tell Finderpeer privategamecanary")
                hero.read_until(re.compile(r"(?:Message sent to Finderpeer|You sent:)"), prompt=True)
                peer.read_until("privategamecanary", prompt=True)
                view = owner.read_until("[Spy Finderhero command] tell", prompt=True)
                view += owner.command("spy status", "Spy active on Finderhero")
                if "privategamecanary" in view:
                    raise RuntimeError("Spy exposed private tell content")
                owner.command("spy off", "Spy observation ended")
                hero.read_until("Staff observation ended", prompt=True)
                owner.command("spy Finderhero", "Spy active on Finderhero")
                hero.read_until("Staff gameplay observation started", prompt=True)
                print("PASS: staff spy authorization, notification, command and rendered view, private tell redaction, manual stop", flush=True)
                hero.command("hparty offer training any", "Your listing is active")
                hero.command("save", "Player saved.")
                hero.quit()
                runtime.wait_for_completed_quit(port, process, passwords)
                peer.command("hparty find", "No active listings match.")
                renewed = runtime.connect(port, process, passwords)
                clients.append(renewed)
                renewed.login("Finderhero", passwords[0])
                renewed.command("daily", "broadcast: 4/5 remaining")
                print("PASS: real broadcast quota consumption, unrelated quota, rejected muted send and saved reconnect", flush=True)
                owner.command("spy status", "No active observation")
                renewed.command("hparty find", "No active listings match.")
                renewed.command("hparty offer training any", "Your listing is active")
                scout.command("hparty find training", ("Finderhero", "training", "1 matching"))
                owner.command("spy Finderhero", "Spy active on Finderhero")
                renewed.read_until("Staff gameplay observation started", prompt=True)
                renewed.send("passwd")
                renewed.read_until("Current password: ")
                owner.read_until("Spy observation ended", prompt=True, timeout=10)
                renewed.send("wrongcanary")
                view = owner.command("spy status", "No active observation")
                if "wrongcanary" in view or "Current password:" in view:
                    raise RuntimeError("Spy exposed secret prompt/input")
                audit = (world / "hollowdeep-data" / "staff.db").read_text()
                if "spystart" not in audit or "spystop" not in audit or "privategamecanary" in audit or "wrongcanary" in audit:
                    raise RuntimeError("Spy audit did not contain metadata only")
                print("PASS: spy disconnect/reconnect cleanup, private prompt termination and metadata-only audit", flush=True)
                if any("finder" in p.name.lower() or "eventboard" in p.name.lower() for p in (world / "hollowdeep-data").iterdir()):
                    raise RuntimeError("Finder created a persistent gameplay file")
                print("PASS: saved logout, fresh login generation, no persisted Finder data", flush=True)
            finally:
                for c in clients:
                    c.close()
                runtime.stop(process)
    print("Party Finder native multiplayer replay passed; disposable world removed.", flush=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", required=True, type=Path)
    p.add_argument("--cc", default=os.environ.get("CC", "cc"))
    a = p.parse_args()
    try:
        run(a)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
        p.exit(1, f"Finder replay failed: {e}\n")

if __name__ == "__main__":
    main()

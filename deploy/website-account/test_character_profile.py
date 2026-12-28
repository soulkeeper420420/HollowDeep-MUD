import copy
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from map_snapshot import SnapshotError, RetiredLink, open_map_dir
from profile_snapshot import decode_profile, profile_snapshot, validate_profile, MAX_PROFILE
from map_broker import serve_connection
from map_wire import read_frame, send_frame, MAX_REQUEST, MAX_REPLY
from test_linked_map import A, B, private
import test_linked_map as fixture

PROFILE = {
    "recorded": 1798488000,
    "stats": dict(level=12, health=23, health_max=42, mana=9, mana_max=15,
                  strength=16, dexterity=13, constitution=11, intelligence=14,
                  piety=9, experience=123456, gold=200),
    "weapons": [123, 234, 0, 0, 0], "realms": [0, 345, 0, 0, 7],
    "equipment": [{"slot": 20, "name": "a <script> test blade"}],
}
RAW = (b"HDPROFILE1 1798488000\nS 12 23 42 9 15 16 13 11 14 9 123456 200\n"
       b"W 123 234 0 0 0\nM 0 345 0 0\nV 7\nE 20 " +
       b"a <script> test blade".hex().encode("ascii") + b"\n")


class SnapshotProfile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.directory = Path(self.tmp.name)
        private(self.directory / "id-explorer", f"HDID1 {A}\n\n".encode())
        self.path = self.directory / (A + ".profile")
        private(self.path, RAW)
        self.fd = open_map_dir(self.directory, os.geteuid())

    def tearDown(self):
        os.close(self.fd)
        self.tmp.cleanup()

    def test_roundtrip_schema(self):
        self.assertEqual(decode_profile(RAW), PROFILE)
        self.assertEqual(profile_snapshot(self.fd, "Explorer", A, os.geteuid()), PROFILE)
        raw = RAW.replace(b"V 7\n", b"")
        self.assertEqual(decode_profile(raw)["realms"], PROFILE["realms"][:4])
        for bad in (RAW[:-1], RAW+b"\n", RAW.replace(b"12 23", b"0 23"),
                    RAW.replace(b"123456", b"2147483648"), RAW.replace(b"E 20", b"E 21"),
                    RAW + b"E 20 61\n", RAW + b"password secret\n", RAW.replace(b"E 20 ", b"E 20 00"),
                    b"x"*MAX_PROFILE, RAW.replace(b"V 7", b"V -1")):
            with self.subTest(bad=bad[:40]), self.assertRaises(SnapshotError):
                decode_profile(bad)
        for field in ("password", "generation", "inventory", "flags"):
            altered = copy.deepcopy(PROFILE)
            altered[field] = "should never be accepted"
            with self.assertRaises(SnapshotError):
                validate_profile(altered)

    def test_lifecycle_permissions_and_links(self):
        self.path.chmod(0o644)
        with self.assertRaises(SnapshotError):
            profile_snapshot(self.fd, "Explorer", A, os.geteuid())
        self.path.chmod(0o600)
        self.path.unlink()
        self.assertIsNone(profile_snapshot(self.fd, "Explorer", A, os.geteuid()))
        other = self.directory / "other"
        private(other, RAW)
        self.path.symlink_to(other)
        with self.assertRaises(OSError):
            profile_snapshot(self.fd, "Explorer", A, os.geteuid())
        self.path.unlink()
        os.link(other, self.path)
        with self.assertRaises(SnapshotError):
            profile_snapshot(self.fd, "Explorer", A, os.geteuid())
        self.path.unlink()
        private(self.path, RAW)
        private(self.directory / "id-explorer", f"HDID1 {B}\n\n".encode())
        with self.assertRaises(RetiredLink):
            profile_snapshot(self.fd, "Explorer", A, os.geteuid())
        self.assertIsNone(profile_snapshot(self.fd, "Explorer", B, os.geteuid()))
        (self.directory / "id-explorer").unlink()
        with self.assertRaises(RetiredLink):
            profile_snapshot(self.fd, "Explorer", B, os.geteuid())

    def test_retirement_during_export(self):
        import profile_snapshot as module
        read = module.read_file
        def changed(dirfd, filename, uid, limit):
            result = read(dirfd, filename, uid, limit)
            private(self.directory / "id-explorer", f"HDID1 {B}\n\n".encode())
            return result
        with patch.object(module, "read_file", changed):
            with self.assertRaises(RetiredLink):
                profile_snapshot(self.fd, "Explorer", A, os.geteuid())

    def test_broker_version_and_peer_boundary(self):
        # A real socket peer is authenticated by the kernel; inject only
        # the disk reader, separately tested with native-owned files.
        uid = os.geteuid()
        if uid <= 0:
            self.skipTest("Requires a non-root test runner")
        def exchange(version, website_uid, key=A):
            listener, client = socket.socketpair()
            try:
                client.settimeout(2)
                send_frame(client, {"v": version, "character": "Explorer", "generation": key}, MAX_REQUEST)
                serve_connection(listener, self.fd, uid + 1, website_uid)
                listener.close()
                try:
                    return read_frame(client, MAX_REPLY)
                except (OSError, ValueError):
                    return None
            finally:
                listener.close()
                client.close()
        with patch("map_broker.profile_snapshot", return_value=PROFILE) as profile, \
             patch("map_broker.snapshot", return_value=fixture.GRAPH) as graph:
            self.assertEqual(exchange(2, uid), {"status": "ok", "profile": PROFILE})
            profile.assert_called_once_with(self.fd, "Explorer", A, uid + 1)
            self.assertEqual(exchange(1, uid), {"status": "ok", "graph": fixture.GRAPH})
            graph.assert_called_once()
            profile.reset_mock()
            self.assertIsNone(exchange(2, uid+2))
            self.assertIsNone(exchange(3, uid))
            self.assertIsNone(exchange(2, uid, "../bad"))
            profile.assert_not_called()
            profile.return_value = None
            self.assertEqual(exchange(2, uid), {"status": "not-recorded"})

    def test_native_c_to_decoder(self):
        source = Path(__file__).resolve().parent.parent / "account-map"
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            binary = directory / "writer"
            maps = directory / "maps"
            maps.mkdir(mode=0o700)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                            str(source / "test_account_profile.c"), str(source / "account_identity.c"),
                            str(source / "account_map.c"), "-o", str(binary)], check=True)
            key = subprocess.check_output([str(binary), str(maps)], text=True).strip()
            fd = open_map_dir(maps, os.geteuid())
            try:
                self.assertEqual(profile_snapshot(fd, "Explorer", key, os.geteuid()), PROFILE)
            finally:
                os.close(fd)


class ProfileHTTP(unittest.TestCase):
    tearDown = fixture.HttpMap.tearDown
    call = fixture.HttpMap.call

    def setUp(self):
        fixture.HttpMap.setUp(self)
        self.profile_calls = []
        def fetch(character, generation):
            self.profile_calls.append((character, generation))
            if generation != self.current:
                return {"status": "not-current"}
            if generation == B:
                return {"status": "not-recorded"}
            return {"status": "ok", "profile": PROFILE}
        self.state["server"].profile_fetcher = fetch

    def test_profile_access(self):
        self.assertEqual(self.call("profile", None)[0], 403)
        self.assertEqual(self.call("profile", 2)[0], 403)
        self.assertEqual(self.profile_calls, [])
        status, body, headers = self.call("profile")
        self.assertEqual(status, 200)
        self.assertIn("Last recorded", body)
        self.assertIn("123,456", body)
        self.assertIn("a &lt;script&gt; test blade", body)
        self.assertNotIn("<script>", body)
        self.assertNotIn(A, body)
        self.assertEqual(self.profile_calls, [("Explorer", A)])
        self.assertEqual(self.call("profile?character=Other")[0], 404)
        self.assertEqual(self.call("profile", 1)[0], 409)
        self.current = B
        self.assertEqual(self.call("profile", 0)[0], 409)
        s, b, _ = self.call("profile", 1)
        self.assertEqual(s, 200)
        self.assertIn("No profile has been recorded yet", b)
        self.assertNotIn("123,456", b)

    def test_profile_feature_flag(self):
        self.assertIn("Open your character dashboard", self.call("")[1])
        self.state["server"].profile_fetcher = None
        self.assertEqual(self.call("profile")[0], 404)
        self.assertNotIn("Open your character dashboard", self.call("")[1])
        self.assertEqual(self.call("map-data")[0], 200)

    def test_profile_bad_broker_payload(self):
        self.state["server"].profile_fetcher = lambda *_: {"status": "ok", "profile": {"password": "not rendered"}}
        s, b, _ = self.call("profile")
        self.assertEqual(s, 503)
        self.assertNotIn("not rendered", b)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Test the PHP boundary with a disposable authentication fixture only."""
import http.client
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent


class StaffToolsBoundary(unittest.TestCase):
    def test_controller(self):
        with tempfile.TemporaryDirectory(prefix="staff-tools-test-") as tmp:
            root = Path(tmp)
            fixture = root / "bootstrap.php"
            fixture.write_text("""<?php
function require_admin() {
    if (($_SERVER['HTTP_X_TEST_ROLE'] ?? '') !== 'admin') {
        header('Location: /admin/login.php', true, 303); exit;
    }
    return ['role' => 'admin'];
}
session_start();
""")
            source = (HERE / "staff-tools.php").read_text()
            self.assertEqual(source.count("'/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php'"), 1)
            self.assertEqual(source.count("'/var/www/hollowdeep/app/hollowdeep-admin-staff/'"), 1)
            self.assertIn("require_admin();", source)
            # Adapt only the disposable copy to the synthetic auth service and assets.
            source = source.replace("'/var/www/hollowdeep/app/hollowdeep_v2/bootstrap.php'", repr(str(fixture)))
            source = source.replace("'/var/www/hollowdeep/app/hollowdeep-admin-staff/'", repr(str(root) + "/"))
            (root / "staff-tools.php").write_text(source)
            for name in ("staff-tools.mjs", "staff-tools.css"):
                (root / name).write_bytes((HERE / name).read_bytes())
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            process = subprocess.Popen(["php", "-S", f"127.0.0.1:{port}", "-t", str(root)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                def request(path="", method="GET", role=None):
                    c = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
                    try:
                        c.request(method, "/staff-tools.php" + path,
                                  headers={"X-Test-Role": role} if role else {})
                        response = c.getresponse()
                        return response.status, dict(response.getheaders()), response.read()
                    finally:
                        c.close()
                for _ in range(60):
                    try:
                        request()
                        break
                    except OSError:
                        time.sleep(.05)
                else:
                    self.fail("PHP fixture server did not start")
                for role in (None, "player", "mod", "implementor"):
                    for query in ("", "?asset=js", "?asset=css"):
                        status, headers, data = request(query, role=role)
                        self.assertEqual(status, 303)
                        self.assertEqual(headers["Location"], "/admin/login.php")
                        self.assertNotIn(b"Staff Operations", data)
                for method in ("POST", "PUT", "DELETE", "PATCH"):
                    self.assertEqual(request(method=method, role="admin")[0], 405)
                for query in ("?asset=../../bootstrap.php", "?asset[]=js", "?asset=js&extra=1",
                              "?command=hstaff", "?asset=unknown"):
                    self.assertEqual(request(query, role="admin")[0], 404)
                status, headers, body = request(role="admin")
                self.assertEqual(status, 200)
                self.assertIn(b"Staff Operations", body)
                self.assertIn(b"Development-candidate toolbox", body)
                self.assertIn("no-store", headers["Cache-Control"])
                self.assertIn("connect-src 'none'", headers["Content-Security-Policy"])
                self.assertIn("form-action 'none'", headers["Content-Security-Policy"])
                self.assertEqual(request(method="HEAD", role="admin")[2], b"")
                for kind, name in (("js", "staff-tools.mjs"), ("css", "staff-tools.css")):
                    status, headers, data = request("?asset=" + kind, role="admin")
                    self.assertEqual(status, 200)
                    self.assertEqual(data, (HERE / name).read_bytes())
                    self.assertEqual(request("?asset=" + kind, method="HEAD", role="admin")[2], b"")
                (root / "staff-tools.mjs").unlink()
                (root / "staff-tools.mjs").symlink_to(fixture)
                self.assertEqual(request("?asset=js", role="admin")[0], 503)
            finally:
                process.terminate()
                process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()

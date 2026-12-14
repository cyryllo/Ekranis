# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import http.server
import importlib.util
import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "install" / "apt-repo.py"


def load_script():
    spec = importlib.util.spec_from_file_location("apt_repo_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Handler(http.server.BaseHTTPRequestHandler):
    keyring = b"KLUCZ"

    def do_GET(self):  # noqa: N802
        if self.path == "/apt/ekranis-archive-keyring.gpg" and self.keyring:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(self.keyring)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


class AptRepoScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ekranis-apt-agent-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.mod = load_script()
        for name in ("SOURCES", "KEYRING", "CA_FILE", "APT_CONF", "IDENTITY", "IDENTITY_CA"):
            setattr(self.mod, name, self.tmp / name.lower())
        self.mod.ENROLL_FILES = [self.tmp / "enroll.json"]
        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.shutdown)
        self.server = f"http://127.0.0.1:{self.httpd.server_port}"

    def test_source_from_enroll_file(self):
        (self.tmp / "enroll.json").write_text(json.dumps({"server": self.server + "/"}), encoding="utf-8")
        self.assertEqual(self.mod.main([]), 0)
        self.assertEqual(self.mod.KEYRING.read_bytes(), b"KLUCZ")
        sources = self.mod.SOURCES.read_text(encoding="utf-8")
        self.assertIn(f"URIs: {self.server}/apt/", sources)
        self.assertIn("Suites: ./", sources)
        self.assertIn(f"Signed-By: {self.mod.KEYRING}", sources)
        self.assertFalse(self.mod.APT_CONF.exists())  # bez CA w pliku: zwykłe zaufane certyfikaty

    def test_identity_wins_and_remove_cleans_up(self):
        (self.tmp / "enroll.json").write_text(json.dumps({"server": "http://127.0.0.1:9"}), encoding="utf-8")
        self.mod.IDENTITY.write_text(json.dumps({"server": self.server}), encoding="utf-8")
        self.mod.main([])
        self.assertIn(self.server, self.mod.SOURCES.read_text(encoding="utf-8"))
        self.mod.main(["--remove"])
        self.assertFalse(any(p.exists() for p in (self.mod.SOURCES, self.mod.KEYRING)))

    def test_server_without_repository_changes_nothing(self):
        _Handler.keyring = b""
        self.addCleanup(setattr, _Handler, "keyring", b"KLUCZ")
        self.mod.IDENTITY.write_text(json.dumps({"server": self.server}), encoding="utf-8")
        self.assertEqual(self.mod.main([]), 0)
        self.assertFalse(self.mod.SOURCES.exists())
        # Nieosiągalny serwer: też bez błędu (instalacja agenta ma przejść).
        self.mod.IDENTITY.write_text(json.dumps({"server": "http://127.0.0.1:9"}), encoding="utf-8")
        self.assertEqual(self.mod.main([]), 0)

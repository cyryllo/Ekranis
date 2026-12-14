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


def system_ca_pem():
    """Prawdziwy certyfikat CA z systemowego magazynu (do testów zaufania), albo None."""
    import ssl

    ders = ssl.create_default_context().get_ca_certs(binary_form=True)
    return ssl.DER_cert_to_PEM_cert(ders[0]) if ders else None


class ServerCaTests(unittest.TestCase):
    """Wewnętrzne CA z pliku rejestracyjnego dochodzi do systemowych urzędów, a ich nie zastępuje
    (serwer za reverse proxy z certyfikatem publicznym albo firmowym nie odcina ekranów)."""

    def setUp(self):
        self.pem = system_ca_pem()
        if not self.pem:
            self.skipTest("brak certyfikatów w systemowym magazynie")
        self.tmp = Path(tempfile.mkdtemp(prefix="ekranis-ca-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_apt_bundle_keeps_system_authorities(self):
        mod = load_script()
        for name in ("SOURCES", "KEYRING", "CA_FILE", "APT_CONF", "IDENTITY", "IDENTITY_CA"):
            setattr(mod, name, self.tmp / name.lower())
        mod.SYSTEM_BUNDLE = self.tmp / "system.crt"
        mod.SYSTEM_BUNDLE.write_text("# systemowe urzędy\n", encoding="utf-8")
        httpd = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        mod.IDENTITY.write_text(json.dumps({"server": f"http://127.0.0.1:{httpd.server_port}"}), encoding="utf-8")
        mod.IDENTITY_CA.write_text(self.pem, encoding="utf-8")
        self.assertEqual(mod.main([]), 0)
        bundle = mod.CA_FILE.read_text(encoding="utf-8")
        self.assertTrue(bundle.startswith("# systemowe urzędy\n"))
        self.assertIn(self.pem.strip(), bundle)
        self.assertIn(f'CAInfo "{mod.CA_FILE}"', mod.APT_CONF.read_text(encoding="utf-8"))

    def test_agent_client_trusts_system_and_server_ca(self):
        from unittest import mock

        from ekranis_agent import client as client_mod

        ca = self.tmp / "ca.pem"
        ca.write_text(self.pem, encoding="utf-8")
        with mock.patch.object(client_mod.ssl, "create_default_context") as factory:
            client_mod.ApiClient("https://serwer", ca_file=str(ca))
        factory.assert_called_once_with()
        factory.return_value.load_verify_locations.assert_called_once_with(cafile=str(ca))
        with mock.patch.object(client_mod.ssl, "create_default_context") as factory:
            client_mod.ApiClient("https://serwer", ca_file=str(self.tmp / "brak.pem"))
        factory.return_value.load_verify_locations.assert_not_called()

# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Skrypt instalacyjny pobierany z panelu: język komunikatów domyślnie z serwera."""

import os
import shutil
import subprocess
from unittest import skipUnless

from django.test import SimpleTestCase, override_settings

from devices.install_script import build_install_script

PAYLOAD = {"server": "https://ekranis.test", "enroll_token": "t", "suggested_name": "Hol C",
           "expires": "2026-12-31T10:00:00+01:00"}


class InstallScriptLanguageTests(SimpleTestCase):
    def test_default_language_from_server(self):
        for language, header in (("en", "# Installation of screen \"Hol C\""), ("pl", "# Instalacja ekranu „Hol C”")):
            with self.subTest(language=language), override_settings(LANGUAGE_CODE=language):
                body = build_install_script(PAYLOAD)
                self.assertIn(f'export EKRANIS_LANG="${{EKRANIS_LANG:-{language}}}"', body)
                self.assertIn(header, body.split("\nset -euo pipefail\n", 1)[0])
                self.assertIn('msg "Uruchom jako root: sudo bash $0" "Run as root: sudo bash $0"', body)

    @skipUnless(os.name == "posix" and shutil.which("bash"), "potrzebny bash (Linux)")
    def test_script_syntax(self):
        with override_settings(LANGUAGE_CODE="en"):
            body = build_install_script(PAYLOAD, "10.0.0.10:/srv/ekranis/media")
        result = subprocess.run(["bash", "-n"], input=body, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)


class NfsSourceTests(SimpleTestCase):
    """Źródło NFS w skrypcie instalacyjnym: host z adresu panelu albo EKRANIS_NFS_HOST (panel za proxy)."""

    @override_settings(EKRANIS_PUBLIC_URL="https://ekranis.firma.local:8443", EKRANIS_NFS_HOST="",
                       EKRANIS_NFS_EXPORT_PATH="/srv/ekranis/media")
    def test_host_from_public_url(self):
        from panel.views.enroll import _nfs_source

        self.assertEqual(_nfs_source(), "ekranis.firma.local:/srv/ekranis/media")

    @override_settings(EKRANIS_PUBLIC_URL="https://ekranis.firma.pl", EKRANIS_NFS_HOST="10.0.0.10",
                       EKRANIS_NFS_EXPORT_PATH="/srv/ekranis/media")
    def test_host_behind_proxy(self):
        from panel.views.enroll import _nfs_source

        self.assertEqual(_nfs_source(), "10.0.0.10:/srv/ekranis/media")

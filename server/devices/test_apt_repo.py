# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import gzip
import os
import hashlib
import shutil
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.test import SimpleTestCase

from devices.apt_repo import KEEP_VERSIONS, KEYRING_NAME, build_test_deb, deb_control, parse_control, publish


class AptRepoTests(SimpleTestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ekranis-apt-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.source, self.repo, self.keys = self.tmp / "dist", self.tmp / "apt", self.tmp / "key"
        self.source.mkdir()

    def test_control_parsing(self):
        deb = build_test_deb(self.source, version="0.9.1")
        control = deb_control(deb)
        self.assertEqual((control["Package"], control["Version"], control["Architecture"]),
                         ("ekranis-agent", "0.9.1", "all"))
        self.assertEqual(parse_control("A: 1\nDescription: x\n druga linia\n")["Description"], "x\n druga linia")

    def test_publish_index_and_release_hashes(self):
        deb = build_test_deb(self.source, version="0.9.1")
        names = publish(self.repo, self.source, self.keys, sign=False)
        self.assertEqual(names, ["ekranis-agent_0.9.1_all.deb"])
        packages = (self.repo / "Packages").read_bytes()
        self.assertIn(b"Filename: ./ekranis-agent_0.9.1_all.deb", packages)
        self.assertIn(f"SHA256: {hashlib.sha256(deb.read_bytes()).hexdigest()}".encode(), packages)
        self.assertEqual(gzip.decompress((self.repo / "Packages.gz").read_bytes()), packages)
        release = (self.repo / "Release").read_text()
        self.assertIn(f" {hashlib.sha256(packages).hexdigest()} {len(packages):>8} Packages", release)
        self.assertIn("Architectures: all", release)

    def test_old_versions_are_pruned_and_republish_is_stable(self):
        for minor in range(KEEP_VERSIONS + 2):
            build_test_deb(self.source, version=f"0.{minor + 8}.0")
        build_test_deb(self.source, version="0.10.0")  # 0.10 > 0.9 (porównanie liczbowe, nie tekstowe)
        names = publish(self.repo, self.source, self.keys, sign=False)
        self.assertEqual(len(names), KEEP_VERSIONS)
        self.assertIn("ekranis-agent_0.12.0_all.deb", names)
        self.assertNotIn("ekranis-agent_0.8.0_all.deb", names)
        before = (self.repo / "Packages").read_bytes()
        publish(self.repo, self.source, self.keys, sign=False)
        self.assertEqual((self.repo / "Packages").read_bytes(), before)

    @skipUnless(shutil.which("gpg") and os.name != "nt", "gpg sprawdzamy w obrazie serwera (Linux)")
    def test_signed_repository(self):
        build_test_deb(self.source, version="0.9.1")
        publish(self.repo, self.source, self.keys)
        self.assertTrue((self.repo / KEYRING_NAME).stat().st_size > 0)
        self.assertIn(b"BEGIN PGP SIGNED MESSAGE", (self.repo / "InRelease").read_bytes())
        self.assertTrue((self.repo / "Release.gpg").exists())
        key = (self.repo / KEYRING_NAME).read_bytes()
        publish(self.repo, self.source, self.keys)  # klucz tworzony tylko raz
        self.assertEqual((self.repo / KEYRING_NAME).read_bytes(), key)

    def test_available_version_and_comparison(self):
        from devices.apt_repo import available_version, is_older

        self.assertIsNone(available_version(repo=self.repo))
        build_test_deb(self.source, version="0.9.2")
        build_test_deb(self.source, version="0.10.0")
        publish(self.repo, self.source, self.keys, sign=False)
        self.assertEqual(available_version(repo=self.repo), "0.10.0")
        self.assertTrue(is_older("0.9.2", "0.10.0"))
        self.assertFalse(is_older("0.10.0", "0.10.0"))
        self.assertFalse(is_older("", "0.10.0"))  # ekran jeszcze nie zgłosił wersji
        self.assertFalse(is_older("0.9.2", None))  # serwer bez repozytorium

    def test_published_version_is_not_replaced(self):
        deb = build_test_deb(self.source, version="0.9.3")
        publish(self.repo, self.source, self.keys, sign=False)
        published = (self.repo / deb.name).read_bytes()
        deb.write_bytes(deb.read_bytes() + b"\n")  # przebudowa obrazu bez podbicia wersji: inna suma kontrolna
        with self.assertLogs("devices.apt_repo", level="WARNING") as logs:
            publish(self.repo, self.source, self.keys, sign=False)
        self.assertEqual((self.repo / deb.name).read_bytes(), published)
        self.assertIn("już opublikowana", logs.output[0])

# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from devices.models import Group
from library.importer import natural_key
from library.models import Media
from playlists.models import Playlist, Schedule

TMP = Path(tempfile.mkdtemp(prefix="ekranis-import-test-"))


@override_settings(EKRANIS_MEDIA_STORE=TMP / "media", EKRANIS_INCOMING_DIR=TMP / "incoming")
class ImportTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        self.src = Path(tempfile.mkdtemp(dir=TMP))
        for name, data in (("10-koniec.png", b"png-10"), ("2-srodek.mp4", b"mp4-2"), ("1-start.jpg", b"jpg-1"),
                           ("notatki.txt", b"tekst"), (".ukryty.png", b"hidden")):
            (self.src / name).write_bytes(data)
        (self.src / ".incoming").mkdir()
        building = Group.objects.create(name="Budynek A")
        Group.objects.create(name="Recepcja", parent=building)

    def run_cmd(self, *args):
        out = StringIO()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("import_media", str(self.src), *args, stdout=out)
        return out.getvalue()

    def test_natural_order(self):
        names = ["10-a.png", "2-b.png", "1-c.png"]
        self.assertEqual(sorted(names, key=natural_key), ["1-c.png", "2-b.png", "10-a.png"])

    def test_import_creates_playlist_in_legacy_order_and_schedule(self):
        out = self.run_cmd("--folder", "Recepcja-TV1", "--playlista", "Recepcja (stare)",
                           "--grupa", "Budynek A / Recepcja", "--priorytet", "5")
        self.assertIn("Nowe: 3", out)
        self.assertIn("pominięto notatki.txt", out)
        self.assertEqual(Media.objects.count(), 3)
        self.assertTrue(all(m.status == "ready" and m.folder == "Recepcja-TV1" for m in Media.objects.all()))
        playlist = Playlist.objects.get(name="Recepcja (stare)")
        self.assertEqual([i.media.name for i in playlist.items.order_by("position")],
                         ["1-start", "2-srodek", "10-koniec"])
        schedule = Schedule.objects.get(playlist=playlist)
        self.assertEqual((schedule.group.name, schedule.priority, schedule.days), ("Recepcja", 5, "0123456"))

    def test_second_import_reuses_media(self):
        self.run_cmd("--playlista", "Ekran 1")
        out = self.run_cmd("--playlista", "Ekran 1")
        self.assertIn("Nowe: 0, już w bibliotece: 3", out)
        self.assertEqual(Media.objects.count(), 3)
        self.assertTrue(Playlist.objects.filter(name="Ekran 1 (2)").exists())

    def test_bad_group(self):
        with self.assertRaises(CommandError):
            self.run_cmd("--playlista", "X", "--grupa", "Nie ma")


@override_settings(EKRANIS_MEDIA_STORE=TMP / "store-xdev", EKRANIS_INCOMING_DIR=TMP / "incoming-xdev")
class CrossDeviceStoreTests(TestCase):
    """incoming i magazyn na różnych systemach plików (osobne wolumeny Dockera): os.replace daje EXDEV."""

    def test_ingest_across_filesystems(self):
        import errno
        import os
        from unittest import mock

        from django.core.files.uploadedfile import SimpleUploadedFile

        from library import storage

        real_replace = os.replace

        def replace(src, dst):
            if "incoming-xdev" in str(src):
                raise OSError(errno.EXDEV, "Invalid cross-device link")
            return real_replace(src, dst)

        with mock.patch("library.storage.os.replace", side_effect=replace):
            sha, rel, size = storage.ingest_upload(SimpleUploadedFile("a.png", b"dane-obrazu"), ".png")
        target = storage.abs_path(rel)
        self.assertEqual(target.read_bytes(), b"dane-obrazu")
        self.assertEqual(size, len(b"dane-obrazu"))
        self.assertEqual(list((TMP / "incoming-xdev").iterdir()), [])
        self.assertEqual([p.name for p in target.parent.iterdir()], [target.name])

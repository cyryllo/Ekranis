# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import os
import shutil
import tempfile
import time
from datetime import timedelta
from io import StringIO
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from .cleanup import cleanup_storage
from .models import Media, OrphanFile
from .storage import abs_path, ingest_upload


class CleanupTests(TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ekranis-cleanup-"))
        override = override_settings(EKRANIS_MEDIA_STORE=self.tmp / "media", EKRANIS_THUMB_DIR=self.tmp / "thumbs",
                                     EKRANIS_INCOMING_DIR=self.tmp / "incoming", EKRANIS_ORPHAN_GRACE_HOURS=48)
        override.enable()
        self.addCleanup(override.disable)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def add(self, content, name):
        sha, rel, size = ingest_upload(SimpleUploadedFile(name, content), Path(name).suffix)
        return Media.objects.create(name=name, kind=Media.Kind.IMAGE, status=Media.Status.READY, sha256=sha,
                                    rel_path=rel, size=size)

    def thumb(self, sha):
        path = self.tmp / "thumbs" / sha[:2] / f"{sha}.jpg"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"jpg")
        return path

    @staticmethod
    def age(path, hours):
        old = time.time() - hours * 3600
        os.utime(path, (old, old))

    def test_orphans_removed_only_after_grace(self):
        kept = self.add(b"kept", "a.png")
        gone = self.add(b"gone", "b.png")
        kept_thumb, gone_thumb = self.thumb(kept.sha256), self.thumb(gone.sha256)
        gone_path = abs_path(gone.rel_path)
        other = self.tmp / "media" / "README.txt"  # nieznana nazwa: nie ruszamy
        other.write_text("x")
        gone.delete()
        for path in (abs_path(kept.rel_path), gone_path, kept_thumb, gone_thumb, other):
            self.age(path, 100)

        first = cleanup_storage()  # pierwsze wykrycie: zapisane, nic nie znika
        self.assertEqual({c.path for c, _ in first.orphans}, {gone_path, gone_thumb})
        self.assertEqual(first.deleted, [])
        self.assertTrue(gone_path.exists())
        self.assertEqual(OrphanFile.objects.count(), 2)

        OrphanFile.objects.update(first_seen=timezone.now() - timedelta(hours=49))
        dry = cleanup_storage(dry_run=True)
        self.assertEqual(len(dry.deleted), 2)
        self.assertTrue(gone_path.exists())

        second = cleanup_storage()
        self.assertEqual(len(second.deleted), 2)
        self.assertFalse(gone_path.exists())
        self.assertFalse(gone_path.parent.exists())  # pusty katalog ab/cd też znika
        self.assertFalse(gone_thumb.exists())
        self.assertTrue(abs_path(kept.rel_path).exists())
        self.assertTrue(kept_thumb.exists())
        self.assertTrue(other.exists())
        self.assertEqual(OrphanFile.objects.count(), 0)

    def test_reused_file_is_forgotten(self):
        self.add(b"other", "o.png")
        media = self.add(b"same", "a.png")
        path, sha, rel = abs_path(media.rel_path), media.sha256, media.rel_path
        media.delete()
        self.age(path, 100)
        cleanup_storage()
        self.assertEqual(OrphanFile.objects.count(), 1)
        Media.objects.create(name="znowu", kind=Media.Kind.IMAGE, status=Media.Status.READY, sha256=sha, rel_path=rel)
        OrphanFile.objects.update(first_seen=timezone.now() - timedelta(hours=100))
        result = cleanup_storage()
        self.assertEqual(result.deleted, [])
        self.assertTrue(path.exists())
        self.assertEqual(OrphanFile.objects.count(), 0)

    def test_fresh_file_waits(self):
        """Plik świeżo wgrany (wpis w bazie jeszcze niezapisany) nie znika nawet przy starym wykryciu."""
        sha, rel, _ = ingest_upload(SimpleUploadedFile("n.png", b"new"), ".png")
        self.add(b"other", "o.png")
        OrphanFile.objects.create(path=str(abs_path(rel)), first_seen=timezone.now() - timedelta(hours=100))
        self.assertEqual(cleanup_storage().deleted, [])
        self.assertTrue(abs_path(rel).exists())

    def test_empty_library_with_full_store_is_skipped(self):
        media = self.add(b"x", "a.png")
        path = abs_path(media.rel_path)
        Media.objects.all().delete()
        self.age(path, 100)
        result = cleanup_storage(grace_hours=0)
        self.assertTrue(result.skipped)
        self.assertEqual(result.deleted, [])
        self.assertTrue(path.exists())

    def test_incoming_leftovers_and_command(self):
        self.add(b"x", "a.png")
        incoming = self.tmp / "incoming"
        stale = incoming / "upload-abc"
        stale.write_bytes(b"part")
        work = incoming / "transcode-1-1-xyz"
        work.mkdir()
        (work / "out.mp4").write_bytes(b"v")
        source = incoming / "documents" / "deadbeef.pptx"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(b"pptx")
        for path in (stale, work, work / "out.mp4", source):
            self.age(path, 100)
        out = StringIO()
        call_command("cleanup_storage", "--dry-run", "--grace-hours", "0", stdout=out)
        self.assertIn("Nieużywane pliki: 3", out.getvalue())
        self.assertTrue(stale.exists())
        call_command("cleanup_storage", "--grace-hours", "0", stdout=StringIO())
        self.assertFalse(stale.exists())
        self.assertFalse(work.exists())
        self.assertFalse(source.exists())

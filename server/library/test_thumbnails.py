# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import io
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from library.models import Media
from library.storage import ingest_upload
from library.tasks import process_media
from library.thumbnails import THUMB_SIZE, has_thumb, thumb_path

TMP = Path(tempfile.mkdtemp(prefix="ekranis-thumb-test-"))


def png(size=(1920, 1080), color=(30, 60, 120)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


@override_settings(EKRANIS_MEDIA_STORE=TMP / "media", EKRANIS_INCOMING_DIR=TMP / "incoming",
                   EKRANIS_THUMB_DIR=TMP / "thumbs")
class ThumbnailTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def add(self, name, data, ext, kind):
        sha, rel, size = ingest_upload(SimpleUploadedFile("f" + ext, data), ext)
        media = Media.objects.create(name=name, kind=kind, sha256=sha, rel_path=rel, size=size)
        process_media(media.pk)
        media.refresh_from_db()
        return media

    def test_image_thumbnail_on_processing(self):
        media = self.add("Plakat", png((1080, 1920)), ".png", "image")
        self.assertTrue(has_thumb(media))
        with Image.open(thumb_path(media)) as img:
            self.assertEqual(img.format, "JPEG")
            self.assertEqual(max(img.size), THUMB_SIZE)
            self.assertEqual(img.size, (270, 480))  # pion zachowany

    def test_broken_file_does_not_block_media(self):
        media = self.add("Zepsuty", b"to nie jest obraz", ".png", "image")
        self.assertEqual(media.status, Media.Status.READY)
        self.assertFalse(has_thumb(media))

    def test_backfill_command(self):
        media = self.add("Obraz", png(), ".png", "image")
        thumb_path(media).unlink()
        out = io.StringIO()
        call_command("make_thumbnails", stdout=out)
        self.assertIn("utworzone 1", out.getvalue())
        self.assertTrue(has_thumb(media))

    @skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "brak ffmpeg (test dla kontenera serwera)")
    def test_video_thumbnail_from_frame(self):
        src = TMP / "test.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi",
                        "-i", "testsrc2=size=1280x720:rate=25", "-t", "4", "-pix_fmt", "yuv420p", str(src)], check=True)
        media = self.add("Film", src.read_bytes(), ".mp4", "video")
        self.assertAlmostEqual(media.duration, 4, delta=0.2)
        self.assertTrue(has_thumb(media))
        with Image.open(thumb_path(media)) as img:
            self.assertEqual(img.size, (480, 270))

    def test_panel_shows_thumbnail_and_preview(self):
        admin = get_user_model().objects.create_superuser("admin", "a@example.com", "x")
        self.client.force_login(admin)
        media = self.add("Plakat", png(), ".png", "image")
        page = self.client.get(reverse("panel:media"))
        self.assertContains(page, reverse("panel:media-thumb", args=[media.pk]))
        self.assertContains(page, "data-preview-dialog")
        # Regresja: okno nie może dzielić klasy z elementami mającymi display:flex (było widoczne zamknięte).
        self.assertContains(page, '<dialog class="mdialog" data-preview-dialog')
        css = (Path(__file__).resolve().parent.parent / "panel" / "static" / "panel" / "panel.css").read_text(encoding="utf-8")
        self.assertIn("dialog:not([open]){display:none}", css)
        self.assertContains(page, f'data-preview-src="{reverse("panel:media-file", args=[media.pk])}"')
        thumb = self.client.get(reverse("panel:media-thumb", args=[media.pk]))
        self.assertEqual((thumb.status_code, thumb["Content-Type"]), (200, "image/jpeg"))
        edit = self.client.get(reverse("panel:media-edit", args=[media.pk]))
        self.assertContains(edit, 'class="preview-media"')

        video = Media.objects.create(name="Film", kind="video", sha256="f" * 64, rel_path=f"ff/ff/{'f' * 64}.mp4",
                                     size=10, status=Media.Status.READY)
        edit = self.client.get(reverse("panel:media-edit", args=[video.pk]))
        self.assertContains(edit, "<video")
        self.assertEqual(self.client.get(reverse("panel:media-thumb", args=[video.pk])).status_code, 404)

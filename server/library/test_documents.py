# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Konwersja prezentacji: orkiestracja z podmienionymi programami zewnętrznymi (LibreOffice, pdftoppm,
ffmpeg). Prawdziwe programy sprawdza test w kontenerze: manage.py test library.test_documents (RealToolsTests)."""

import shutil
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from devices.models import Group
from library import documents
from library.models import Document, Media
from panel.access import OPERATOR_GROUP
from panel.models import AuditLog
from panel.scope import set_scope
from playlists.models import Playlist, PlaylistItem, Schedule

TMP = Path(tempfile.mkdtemp(prefix="ekranis-doc-test-"))


def fake_pages(count, size=(1920, 1080)):
    def render(pdf, workdir):
        out = []
        for n in range(1, count + 1):
            path = Path(workdir) / f"p-{n:02d}.png"
            Image.new("RGB", size, (40 * n % 255, 80, 120)).save(path)
            out.append(path)
        return out
    return render


def fake_video(pages, seconds, workdir):
    out = Path(workdir) / "prezentacja.mp4"
    out.write_bytes(f"film {len(pages)} x {seconds}s".encode())
    return out


@override_settings(EKRANIS_MEDIA_STORE=TMP / "media", EKRANIS_INCOMING_DIR=TMP / "incoming")
class ConversionTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def make_doc(self, **kw):
        path, size = documents.store_source(SimpleUploadedFile("Plan.pptx", b"pptx-bytes"), ".pptx")
        defaults = dict(name="Plan roku", original_name="Plan.pptx", source_path=str(path), size=size)
        return Document.objects.create(**{**defaults, **kw})

    def run_convert(self, doc, pages=3, size=(1920, 1080)):
        with mock.patch.object(documents, "to_pdf", side_effect=lambda src, wd: src), \
                mock.patch.object(documents, "render_pages", side_effect=fake_pages(pages, size)), \
                mock.patch.object(documents, "build_video", side_effect=fake_video):
            return documents.convert(doc)

    def test_slides_mode_creates_images_and_playlist_with_slide_time(self):
        doc = self.run_convert(self.make_doc(mode=Document.Mode.SLIDES, slide_seconds=7))
        self.assertEqual(doc.status, Document.Status.READY)
        self.assertEqual(doc.pages, 3)
        media = list(doc.result_media.order_by("name"))
        self.assertEqual([m.name for m in media], [f"Plan roku – slajd {n:02d}" for n in (1, 2, 3)])
        self.assertTrue(all(m.kind == Media.Kind.IMAGE for m in media))
        playlist = Playlist.objects.get(name="Plan roku")
        self.assertEqual([(i.media.name, i.duration) for i in playlist.items.order_by("position")],
                         [(m.name, 7) for m in media])

    def test_video_mode_single_media_without_playlist(self):
        doc = self.run_convert(self.make_doc())
        self.assertEqual(doc.status, Document.Status.READY)
        (video,) = doc.result_media.all()
        self.assertEqual((video.name, video.kind, video.original_name), ("Plan roku", "video", "Plan.pptx"))
        self.assertIsNone(doc.playlist)

    def test_video_mode_appends_to_existing_playlist(self):
        existing = Playlist.objects.create(name="Recepcja")
        doc = self.run_convert(self.make_doc(playlist_name="Recepcja"))
        self.assertEqual(doc.playlist, existing)
        self.assertEqual(existing.items.count(), 1)
        self.assertIsNone(existing.items.get().duration)  # film ma własny czas

    def test_failure_is_recorded(self):
        doc = self.make_doc()
        with mock.patch.object(documents, "to_pdf", side_effect=documents.ConversionError("office: kod 1. zły plik")):
            documents.convert(doc)
        doc.refresh_from_db()
        self.assertEqual(doc.status, Document.Status.FAILED)
        self.assertIn("zły plik", doc.error)
        self.assertFalse(Media.objects.exists())

    def test_portrait_document_gives_portrait_video(self):
        work = Path(tempfile.mkdtemp(dir=TMP))
        page = work / "p-1.png"
        Image.new("RGB", (1358, 1920)).save(page)
        self.assertEqual(documents.frame_size(page), (1080, 1920))
        Image.new("RGB", (1920, 1080)).save(page)
        self.assertEqual(documents.frame_size(page), (1920, 1080))


@override_settings(EKRANIS_MEDIA_STORE=TMP / "media-panel", EKRANIS_INCOMING_DIR=TMP / "incoming-panel")
class PanelUploadTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("admin", "a@example.com", "x")
        self.client.force_login(self.admin)

    def test_upload_presentation_converts_to_slides(self):
        upload = SimpleUploadedFile("Wyniki Q3.pptx", b"pptx", content_type="application/octet-stream")
        with mock.patch.object(documents, "to_pdf", side_effect=lambda src, wd: src), \
                mock.patch.object(documents, "render_pages", side_effect=fake_pages(2)), \
                self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("panel:media-upload"),
                                        {"files": upload, "doc_mode": "slides", "slide_seconds": "15"})
        self.assertRedirects(response, reverse("panel:media"))
        doc = Document.objects.get()
        self.assertEqual((doc.mode, doc.slide_seconds, doc.folder, doc.status), ("slides", 15, "Prezentacje", "ready"))
        self.assertEqual(Media.objects.filter(kind="image").count(), 2)

    def test_failed_document_shown_with_retry_and_delete(self):
        path, size = documents.store_source(SimpleUploadedFile("Zły.pdf", b"x"), ".pdf")
        doc = Document.objects.create(name="Zły", original_name="Zły.pdf", source_path=str(path), size=size,
                                      status=Document.Status.FAILED, error="pdftoppm: kod 1. Syntax Error")
        page = self.client.get(reverse("panel:media"))
        self.assertContains(page, "Błąd konwersji")
        self.assertContains(page, "Syntax Error")
        self.assertNotContains(page, 'hx-trigger="every 3s"')

        with mock.patch("panel.views.media.convert_document.delay") as delay, \
                self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("panel:document-retry", args=[doc.pk]))
        delay.assert_called_once_with(doc.pk)
        doc.refresh_from_db()
        self.assertEqual(doc.status, Document.Status.PENDING)
        self.assertContains(self.client.get(reverse("panel:media")), 'hx-trigger="every 3s"')

        Document.objects.filter(pk=doc.pk).update(status=Document.Status.FAILED)
        self.client.post(reverse("panel:document-delete", args=[doc.pk]))
        self.assertFalse(Document.objects.exists())
        self.assertFalse(path.exists())


@override_settings(EKRANIS_MEDIA_STORE=TMP / "media-re", EKRANIS_INCOMING_DIR=TMP / "incoming-re")
class ReconversionTests(TestCase):
    """Ponowna konwersja: nowy wynik zastępuje stary w playlistach w tym samym miejscu."""

    make_doc = ConversionTests.make_doc
    run_convert = ConversionTests.run_convert

    def setUp(self):
        self.other = Media.objects.create(name="Menu", kind="image", sha256="e" * 64, rel_path="ee/menu.png", size=1)
        self.other2 = Media.objects.create(name="Film", kind="video", sha256="f" * 64, rel_path="ff/film.mp4", size=1)

    def again(self, doc, mode, seconds, pages=3):
        doc.mode, doc.slide_seconds = mode, seconds
        doc.save()
        return self.run_convert(doc, pages=pages)

    def names(self, playlist):
        return [(i.media.name, i.duration) for i in playlist.items.order_by("position")]

    def test_slides_to_video_keeps_place_and_removes_old_slides(self):
        doc = self.run_convert(self.make_doc(mode=Document.Mode.SLIDES, slide_seconds=7))
        playlist = doc.playlist
        PlaylistItem.objects.create(playlist=playlist, media=self.other, position=0)        # przed slajdami
        PlaylistItem.objects.create(playlist=playlist, media=self.other2, position=99)      # po slajdach
        old_ids = list(doc.result_media.values_list("pk", flat=True))
        self.again(doc, Document.Mode.VIDEO, 5)
        self.assertEqual(self.names(playlist), [("Menu", None), ("Plan roku", None), ("Film", None)])
        self.assertFalse(Media.objects.filter(pk__in=old_ids).exists())
        self.assertEqual(list(doc.result_media.values_list("kind", flat=True)), ["video"])

    def test_video_to_slides_in_every_playlist_with_dates(self):
        doc = self.run_convert(self.make_doc())
        (video,) = doc.result_media.all()
        daily = Playlist.objects.create(name="Dzienna")
        PlaylistItem.objects.create(playlist=daily, media=self.other, position=1)
        PlaylistItem.objects.create(playlist=daily, media=video, position=2, valid_to=date(2026, 12, 31))
        hall = Playlist.objects.create(name="Hol")
        PlaylistItem.objects.create(playlist=hall, media=video, position=1)
        self.again(doc, Document.Mode.SLIDES, 9, pages=2)
        slides = [("Plan roku – slajd 01", 9), ("Plan roku – slajd 02", 9)]
        self.assertEqual(self.names(daily), [("Menu", None)] + slides)
        self.assertEqual(self.names(hall), slides)
        self.assertEqual({i.valid_to for i in daily.items.exclude(media=self.other)}, {date(2026, 12, 31)})
        self.assertFalse(Media.objects.filter(pk=video.pk).exists())
        self.assertFalse(Playlist.objects.filter(name="Plan roku").exists())  # są playlisty: bez nowej

    def test_only_slide_time_changes_keeps_media_and_single_slides(self):
        doc = self.run_convert(self.make_doc(mode=Document.Mode.SLIDES, slide_seconds=7))
        second = doc.result_media.get(name="Plan roku – slajd 02")
        single = Playlist.objects.create(name="Tylko slajd 2")
        PlaylistItem.objects.create(playlist=single, media=second, position=1)
        before = set(Media.objects.values_list("pk", flat=True))
        self.again(doc, Document.Mode.SLIDES, 12)
        self.assertEqual(set(Media.objects.values_list("pk", flat=True)), before)   # te same obrazy (sha256)
        self.assertEqual([d for _, d in self.names(doc.playlist)], [12, 12, 12])
        self.assertEqual(self.names(single), [("Plan roku – slajd 02", 12)])

    def test_unused_slides_get_new_playlist(self):
        doc = self.run_convert(self.make_doc())
        self.again(doc, Document.Mode.SLIDES, 6, pages=2)
        self.assertEqual(self.names(doc.playlist), [("Plan roku – slajd 01", 6), ("Plan roku – slajd 02", 6)])

    def test_failed_reconversion_leaves_everything(self):
        doc = self.run_convert(self.make_doc(mode=Document.Mode.SLIDES, slide_seconds=7))
        doc.mode = Document.Mode.VIDEO
        doc.save()
        with mock.patch.object(documents, "to_pdf", side_effect=documents.ConversionError("office: kod 1")):
            documents.convert(doc)
        self.assertEqual(doc.status, Document.Status.FAILED)
        self.assertEqual(doc.result_media.count(), 3)
        self.assertEqual([d for _, d in self.names(doc.playlist)], [7, 7, 7])


@override_settings(EKRANIS_MEDIA_STORE=TMP / "media-rp", EKRANIS_INCOMING_DIR=TMP / "incoming-rp")
class PanelReconvertTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("admin", "a@example.com", "x")
        self.client.force_login(self.admin)
        self.doc = ConversionTests.run_convert(self, ConversionTests.make_doc(self, mode=Document.Mode.SLIDES,
                                                                              slide_seconds=7))
        self.slide = self.doc.result_media.first()
        self.url = reverse("panel:document-reconvert", args=[self.doc.pk])

    def test_media_page_offers_reconversion_and_starts_it(self):
        page = self.client.get(reverse("panel:media-edit", args=[self.slide.pk]))
        self.assertContains(page, "Prezentacja źródłowa")
        self.assertContains(page, "Konwertuj ponownie")
        with mock.patch("panel.views.media.convert_document.delay") as delay, \
                self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {"doc_mode": "video", "slide_seconds": "1000"})
        self.assertRedirects(response, reverse("panel:media"))
        delay.assert_called_once_with(self.doc.pk)
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.mode, self.doc.slide_seconds, self.doc.status), ("video", 600, "pending"))
        self.assertIn("osobne slajdy, slajd 7 s → film mp4, slajd 600 s",
                      AuditLog.objects.get(action="ponowna konwersja").details)
        self.assertContains(self.client.get(reverse("panel:media-edit", args=[self.slide.pk])), "Trwa konwersja")

    def test_missing_source_and_unsafe_next(self):
        documents.delete_source(self.doc)
        page = self.client.get(reverse("panel:media-edit", args=[self.slide.pk]))
        self.assertContains(page, "Pliku źródłowego już nie ma")
        with mock.patch("panel.views.media.convert_document.delay") as delay:
            response = self.client.post(self.url, {"doc_mode": "video", "next": "https://zly.example/"})
        self.assertRedirects(response, reverse("panel:media"))
        delay.assert_not_called()

    def test_limited_operator_cannot_reconvert_shared_presentation(self):
        group = Group.objects.create(name="Magazyn")
        Schedule.objects.create(playlist=self.doc.playlist, group=group, days="0123456")
        operator = get_user_model().objects.create_user("op", password="x")
        operator.groups.add(AuthGroup.objects.get(name=OPERATOR_GROUP))
        set_scope(operator, [Group.objects.create(name="Budynek A")])
        self.client.force_login(operator)
        self.assertContains(self.client.get(reverse("panel:media-edit", args=[self.slide.pk])),
                            "ustawienia zmienia administrator")
        self.assertEqual(self.client.post(self.url, {"doc_mode": "video"}).status_code, 403)


@skipUnless(shutil.which("soffice") and shutil.which("pdftoppm") and shutil.which("ffmpeg"),
            "brak LibreOffice/poppler/ffmpeg (test dla kontenera serwera)")
@override_settings(EKRANIS_MEDIA_STORE=TMP / "media-real", EKRANIS_INCOMING_DIR=TMP / "incoming-real")
class RealToolsTests(TestCase):
    """Prawdziwa konwersja: ODP (płaski XML) → PDF → strony → MP4 i slajdy."""

    FODP = """<?xml version="1.0" encoding="UTF-8"?>
<office:document xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
 xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0"
 xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"
 office:version="1.3" office:mimetype="application/vnd.oasis.opendocument.presentation">
 <office:body><office:presentation>
  <draw:page draw:name="s1"><draw:frame svg:x="2cm" svg:y="2cm" svg:width="20cm" svg:height="3cm">
   <draw:text-box><text:p>Slajd pierwszy – zażółć gęślą jaźń</text:p></draw:text-box></draw:frame></draw:page>
  <draw:page draw:name="s2"><draw:frame svg:x="2cm" svg:y="2cm" svg:width="20cm" svg:height="3cm">
   <draw:text-box><text:p>Slajd drugi</text:p></draw:text-box></draw:frame></draw:page>
 </office:presentation></office:body></office:document>"""

    def test_real_conversion(self):
        for mode in (Document.Mode.VIDEO, Document.Mode.SLIDES):
            with self.subTest(mode=mode):
                path, size = documents.store_source(SimpleUploadedFile("t.fodp", self.FODP.encode()), ".fodp")
                doc = Document.objects.create(name=f"Test {mode}", original_name="t.fodp", source_path=str(path),
                                              size=size, mode=mode, slide_seconds=3)
                with self.captureOnCommitCallbacks(execute=True):  # process_media (ffprobe) po zapisie
                    documents.convert(doc)
                doc.refresh_from_db()
                self.assertEqual(doc.status, Document.Status.READY, doc.error)
                self.assertEqual(doc.pages, 2)
                if mode == Document.Mode.VIDEO:
                    video = doc.result_media.get()
                    video.refresh_from_db()
                    self.assertAlmostEqual(video.duration, 6, delta=0.1)
                    self.assertEqual((video.width, video.height), (1920, 1080))
                else:
                    self.assertEqual(doc.result_media.count(), 2)

    def test_real_reconversion_video_to_longer_video(self):
        path, size = documents.store_source(SimpleUploadedFile("t.fodp", self.FODP.encode()), ".fodp")
        doc = Document.objects.create(name="Test", original_name="t.fodp", source_path=str(path), size=size,
                                      mode=Document.Mode.VIDEO, slide_seconds=3)
        with self.captureOnCommitCallbacks(execute=True):
            documents.convert(doc)
        old = doc.result_media.get()
        playlist = Playlist.objects.create(name="Hol")
        PlaylistItem.objects.create(playlist=playlist, media=old, position=1)
        doc.slide_seconds = 5
        doc.save()
        with self.captureOnCommitCallbacks(execute=True):
            documents.convert(doc)
        self.assertEqual(doc.status, Document.Status.READY, doc.error)
        new = playlist.items.get().media
        new.refresh_from_db()
        self.assertNotEqual(new.pk, old.pk)
        self.assertAlmostEqual(new.duration, 10, delta=0.1)
        self.assertFalse(Media.objects.filter(pk=old.pk).exists())

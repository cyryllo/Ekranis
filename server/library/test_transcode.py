# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import io
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from devices.models import Device
from library import transcode
from library.models import DisplayProfile, Media, Rendition
from library.storage import abs_path, ingest_upload
from library.tasks import process_media
from playlists.manifest import build_manifest
from playlists.models import Playlist, PlaylistItem, Schedule

TMP = Path(tempfile.mkdtemp(prefix="ekranis-transcode-test-"))
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def fake_encode(media, profile, workdir):
    """Zamiast ffmpeg: plik zależny od filmu i profilu (inna suma sha256 niż oryginał)."""
    out = workdir / "wersja.mp4"
    out.write_bytes(f"wersja {media.sha256} {profile.width}x{profile.height}".encode())
    return out


def fake_probe(sizes):
    """probe() zwracający rozmiar zależnie od pliku: oryginały z `sizes`, wersje wg nazwy (wersja.mp4)."""
    def probe(path):
        path = Path(path)
        if path.name == "wersja.mp4":
            return {"width": 1920, "height": 1080, "duration": 10.0}
        return sizes.get(path.name, {})
    return probe


class SizeTests(TestCase):
    def setUp(self):
        self.p1080 = DisplayProfile(name="t", width=1920, height=1080)

    def video(self, w, h):
        return Media(kind=Media.Kind.VIDEO, width=w, height=h)

    def test_needs_rendition_only_when_bigger_in_either_orientation(self):
        self.assertTrue(transcode.needs_rendition(self.video(3840, 2160), self.p1080))
        self.assertTrue(transcode.needs_rendition(self.video(2160, 3840), self.p1080))  # 4K w pionie
        self.assertTrue(transcode.needs_rendition(self.video(2560, 1080), self.p1080))  # dłuższy bok
        self.assertFalse(transcode.needs_rendition(self.video(1920, 1080), self.p1080))
        self.assertFalse(transcode.needs_rendition(self.video(1080, 1920), self.p1080))  # pion mieści się
        self.assertFalse(transcode.needs_rendition(self.video(1280, 720), self.p1080))
        self.assertFalse(transcode.needs_rendition(self.video(None, None), self.p1080))
        self.assertFalse(transcode.needs_rendition(Media(kind=Media.Kind.IMAGE, width=8000, height=6000), self.p1080))

    def test_target_size_keeps_orientation_aspect_and_even(self):
        self.assertEqual(transcode.target_size(3840, 2160, self.p1080), (1920, 1080))
        self.assertEqual(transcode.target_size(2160, 3840, self.p1080), (1080, 1920))
        self.assertEqual(transcode.target_size(4096, 2160, self.p1080), (1920, 1012))  # kino 1.9:1
        self.assertEqual(transcode.target_size(2560, 1080, self.p1080), (1920, 810))
        portrait_profile = DisplayProfile(name="p", width=1080, height=1920)  # opis profilu w pionie: to samo
        self.assertEqual(transcode.target_size(3840, 2160, portrait_profile), (1920, 1080))

    def test_rotation_from_phone_video(self):
        self.assertEqual(transcode._rotation({"side_data_list": [{"rotation": -90}]}), -90)
        self.assertEqual(transcode._rotation({"tags": {"rotate": "90"}}), 90)
        self.assertEqual(transcode._rotation({}), 0)

    def test_ffmpeg_command(self):
        cmd = transcode.ffmpeg_command("in.mov", "out.mp4", (1920, 1080), self.p1080)
        self.assertEqual(cmd[:2], ["ffmpeg", "-nostdin"])
        self.assertIn("scale=1920:1080:flags=lanczos,format=yuv420p", cmd)
        self.assertIn("libx264", cmd)
        self.assertIn("0:a:0?", cmd)  # film bez dźwięku też przechodzi
        hevc = DisplayProfile(name="h", width=1920, height=1080, video_codec=DisplayProfile.Codec.HEVC)
        self.assertIn("libx265", transcode.ffmpeg_command("in.mov", "out.mp4", (1920, 1080), hevc))


@override_settings(EKRANIS_MEDIA_STORE=TMP / "media", EKRANIS_INCOMING_DIR=TMP / "incoming",
                   EKRANIS_THUMB_DIR=TMP / "thumbs")
class TranscodeFlowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        self.default = DisplayProfile.default()
        self.sizes = {}
        patches = [mock.patch("library.tasks.probe", side_effect=fake_probe(self.sizes)),
                   mock.patch("library.transcode.probe", side_effect=fake_probe(self.sizes)),
                   mock.patch("library.transcode.encode", side_effect=fake_encode),
                   mock.patch("library.tasks.make_thumbnail")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.device = Device.objects.create(name="TV1", serial="s1", status=Device.Status.ACTIVE)
        self.playlist = Playlist.objects.create(name="Filmy")
        Schedule.objects.create(playlist=self.playlist, device=self.device, days="0123456")

    def add_video(self, name, width, height, data=None):
        sha, rel, size = ingest_upload(SimpleUploadedFile("f.mp4", data or name.encode()), ".mp4")
        self.sizes[Path(rel).name] = {"width": width, "height": height, "duration": 10.0}
        media = Media.objects.create(name=name, kind=Media.Kind.VIDEO, sha256=sha, rel_path=rel, size=size)
        process_media(media.pk)
        media.refresh_from_db()
        PlaylistItem.objects.create(playlist=self.playlist, media=media, position=media.pk)
        return media

    def manifest_files(self, device=None):
        manifest = build_manifest(device or self.device)
        return [item["sha256"] for entry in manifest["schedule"] for item in entry["items"]]

    def test_default_profile_created_by_migration(self):
        self.assertEqual((self.default.name, self.default.width, self.default.height, self.default.video_codec),
                         ("1080p", 1920, 1080, "h264"))

    def test_4k_video_gets_1080p_version_on_screens_without_profile(self):
        media = self.add_video("Film 4K", 3840, 2160)
        self.assertEqual(media.status, Media.Status.READY)
        rendition = Rendition.objects.get(media=media, profile=self.default)
        self.assertEqual((rendition.status, rendition.width, rendition.height), ("ready", 1920, 1080))
        self.assertNotEqual(rendition.sha256, media.sha256)
        self.assertTrue(abs_path(rendition.rel_path).exists())
        self.assertEqual(self.manifest_files(), [rendition.sha256])

        # Ekran z własnym profilem 4K dostaje oryginał (film mieści się w profilu, bez kopii).
        uhd = DisplayProfile.objects.create(name="4K", width=3840, height=2160)
        self.device.profile = uhd
        self.device.save()
        process_media(media.pk)
        self.assertFalse(Rendition.objects.filter(media=media, profile=uhd).exists())
        self.assertEqual(self.manifest_files(), [media.sha256])

    def test_small_video_has_no_copy(self):
        media = self.add_video("Film HD", 1920, 1080)
        self.assertEqual(list(media.renditions.values_list("profile", flat=True)), [None])
        self.assertEqual(self.manifest_files(), [media.sha256])

    def test_failed_transcode_falls_back_to_original(self):
        with mock.patch("library.transcode.encode", side_effect=transcode.TranscodeError("ffmpeg: kod 1. zły plik")):
            media = self.add_video("Zepsuty 4K", 3840, 2160)
        self.assertEqual(media.status, Media.Status.READY)
        rendition = Rendition.objects.get(media=media, profile=self.default)
        self.assertEqual(rendition.status, Media.Status.FAILED)
        self.assertIn("zły plik", rendition.error)
        self.assertEqual(self.manifest_files(), [media.sha256])

    def test_new_profile_prepares_existing_videos_and_panel_manages_profiles(self):
        media = self.add_video("Film 4K", 3840, 2160)
        admin = get_user_model().objects.create_superuser("admin", "a@example.com", "x")
        self.client.force_login(admin)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("panel:settings-profile-create"),
                                        {"name": "720p", "width": 1280, "height": 720, "video_codec": "h264"})
        self.assertEqual(response.status_code, 302)
        p720 = DisplayProfile.objects.get(name="720p")
        self.assertFalse(p720.is_default)
        self.assertEqual(Rendition.objects.get(media=media, profile=p720).status, Media.Status.READY)

        page = self.client.get(reverse("panel:settings") + "?sekcja=profile")
        self.assertContains(page, "domyślny")
        self.assertContains(page, reverse("panel:settings-profile-default", args=[p720.pk]))
        self.assertContains(self.client.get(reverse("panel:media-edit", args=[media.pk])), "Dla profilu 720p")

        # Domyślnego nie można usunąć; po zmianie domyślnego ekrany bez profilu dostają 720p.
        self.client.post(reverse("panel:settings-profile-delete", args=[self.default.pk]))
        self.assertTrue(DisplayProfile.objects.filter(pk=self.default.pk).exists())
        self.client.post(reverse("panel:settings-profile-default", args=[p720.pk]))
        self.assertEqual(DisplayProfile.default(), p720)
        self.assertEqual(self.manifest_files(), [Rendition.objects.get(media=media, profile=p720).sha256])
        self.client.post(reverse("panel:settings-profile-delete", args=[self.default.pk]))
        self.assertFalse(DisplayProfile.objects.filter(pk=self.default.pk).exists())

        bad = self.client.post(reverse("panel:settings-profile-create"),
                               {"name": "zły", "width": 10, "height": 720, "video_codec": "h264"}, follow=True)
        self.assertContains(bad, "od 240 do 7680")

    def test_prepare_command_and_retry(self):
        with mock.patch("library.transcode.encode", side_effect=transcode.TranscodeError("brak miejsca")):
            media = self.add_video("Film 4K", 3840, 2160)
        out = io.StringIO()
        call_command("prepare_renditions", stdout=out)  # błędnych nie ponawia sam
        self.assertIn("filmów do zmniejszenia 0", out.getvalue())
        call_command("prepare_renditions", "--ponow", stdout=out)
        self.assertEqual(Rendition.objects.get(media=media, profile=self.default).status, Media.Status.READY)


@skipUnless(HAS_FFMPEG, "brak ffmpeg (test dla kontenera serwera)")
@override_settings(EKRANIS_MEDIA_STORE=TMP / "media-real", EKRANIS_INCOMING_DIR=TMP / "incoming-real",
                   EKRANIS_THUMB_DIR=TMP / "thumbs-real")
class RealTranscodeTests(TestCase):
    def test_real_ffmpeg_downscale_with_audio_and_portrait(self):
        DisplayProfile.objects.update(width=320, height=240)  # mały profil: szybki test
        src = TMP / "zrodlo.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=25",
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                        "-t", "2", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(src)], check=True)
        sha, rel, size = ingest_upload(SimpleUploadedFile("z.mp4", src.read_bytes()), ".mp4")
        media = Media.objects.create(name="Pion", kind=Media.Kind.VIDEO, sha256=sha, rel_path=rel, size=size)
        process_media(media.pk)
        media.refresh_from_db()
        self.assertEqual((media.width, media.height), (360, 640))
        rendition = Rendition.objects.get(media=media, profile=DisplayProfile.default())
        self.assertEqual(rendition.status, Media.Status.READY, rendition.error)
        self.assertEqual((rendition.width, rendition.height), (180, 320))  # 360×640 w pudełku 240×320 (pion)
        self.assertAlmostEqual(rendition.duration, 2, delta=0.3)
        streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0",
                                  str(abs_path(rendition.rel_path))], capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(streams), ["aac", "h264"])

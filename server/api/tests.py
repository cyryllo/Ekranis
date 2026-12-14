# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import shutil
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from devices.models import Command, Device, EnrollmentToken, Event, Group
from devices.nfs import render_exports
from devices.services import approve_devices, block_devices, queue_command
from library.models import Media
from library.storage import ingest_upload
from library.tasks import process_media
from playlists.models import Playlist, PlaylistItem, Schedule

TMP = Path(tempfile.mkdtemp(prefix="ekranis-test-"))


@override_settings(
    EKRANIS_MEDIA_STORE=TMP / "media",
    EKRANIS_INCOMING_DIR=TMP / "incoming",
    EKRANIS_NFS_EXPORTS_FILE=TMP / "exports" / "ekranis.exports",
    EKRANIS_SCREENSHOT_DIR=TMP / "screenshots",
    EKRANIS_SCREENSHOT_MAX_BYTES=200_000,
    EKRANIS_NFS_ENABLED=True,
    EKRANIS_PUBLIC_URL="https://ekranis.test",
)
class DeviceFlowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        self.client = APIClient()
        self.building = Group.objects.create(name="Budynek A")
        self.reception = Group.objects.create(name="Recepcja", parent=self.building)

    # --- pomocnicze ---------------------------------------------------------

    def enroll(self, serial="1000000012345678", group=None):
        _, plain = EnrollmentToken.create(name="Recepcja-TV1", group=group or self.reception)
        resp = self.client.post("/api/v1/enroll", {"token": plain, "serial": serial, "hostname": "pi-1"}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()

    def as_device(self, secret):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {secret}")
        return client

    def add_media(self, name, content: bytes, ext=".png"):
        sha, rel, size = ingest_upload(SimpleUploadedFile("x" + ext, content), ext)
        kind = "image" if ext == ".png" else "video"
        media = Media.objects.create(name=name, kind=kind, sha256=sha, rel_path=rel, size=size)
        process_media(media.pk)
        media.refresh_from_db()
        return media

    # --- testy --------------------------------------------------------------

    def test_enroll_creates_pending_device_in_group(self):
        data = self.enroll()
        device = Device.objects.get(pk=data["device_id"])
        self.assertEqual(device.status, Device.Status.PENDING)
        self.assertEqual(device.name, "Recepcja-TV1")
        self.assertEqual({g.pk for g in device.groups.all()}, {self.reception.pk})
        self.assertEqual(device.group_ids(), {self.reception.pk, self.building.pk})
        self.assertTrue(Event.objects.filter(device=device, kind="enrolled").exists())

    def test_token_is_single_use(self):
        _, plain = EnrollmentToken.create(name="A")
        payload = {"token": plain, "serial": "s1"}
        self.assertEqual(self.client.post("/api/v1/enroll", payload, format="json").status_code, 201)
        payload["serial"] = "s2"
        self.assertEqual(self.client.post("/api/v1/enroll", payload, format="json").status_code, 403)

    def test_reenroll_same_serial_rotates_secret(self):
        first = self.enroll(serial="abc")
        second = self.enroll(serial="abc")
        self.assertEqual(first["device_id"], second["device_id"])
        self.assertEqual(self.as_device(first["device_secret"]).post("/api/v1/devices/me/heartbeat", {}, format="json").status_code, 401)
        self.assertEqual(self.as_device(second["device_secret"]).post("/api/v1/devices/me/heartbeat", {}, format="json").status_code, 200)

    def test_pending_device_gets_no_manifest(self):
        data = self.enroll()
        client = self.as_device(data["device_secret"])
        hb = client.post("/api/v1/devices/me/heartbeat", {"agent_version": "0.1.0"}, format="json")
        self.assertEqual(hb.status_code, 200)
        self.assertEqual(hb.json()["status"], "pending")
        self.assertIsNone(hb.json()["manifest_version"])
        self.assertEqual(client.get("/api/v1/devices/me/manifest").status_code, 403)

    def test_enroll_and_heartbeat_report_server_language(self):
        # Agent mówi językiem serwera (agent/ekranis_agent/i18n.py), niezależnie od nagłówków żądania.
        for language in ("en", "pl"):
            with self.subTest(language=language), override_settings(LANGUAGE_CODE=language):
                data = self.enroll(serial=f"lang-{language}")
                self.assertEqual(data["language"], language)
                hb = self.as_device(data["device_secret"]).post(
                    "/api/v1/devices/me/heartbeat", {}, format="json", HTTP_ACCEPT_LANGUAGE="de")
                self.assertEqual(hb.json()["language"], language)

    def test_full_flow_manifest_and_download(self):
        data = self.enroll()
        device = Device.objects.get(pk=data["device_id"])
        approve_devices([device])
        client = self.as_device(data["device_secret"])

        image = self.add_media("Plakat", b"\x89PNG fake image")
        playlist = Playlist.objects.create(name="Dzienna")
        PlaylistItem.objects.create(playlist=playlist, media=image, position=1)
        # Harmonogram na grupie nadrzędnej: urządzenie dziedziczy go przez Recepcję.
        Schedule.objects.create(playlist=playlist, group=self.building, priority=5)

        hb = client.post("/api/v1/devices/me/heartbeat", {"manifest_version": ""}, format="json").json()
        self.assertEqual(hb["status"], "active")
        version = hb["manifest_version"]
        self.assertTrue(version)

        resp = client.get("/api/v1/devices/me/manifest")
        self.assertEqual(resp.status_code, 200)
        manifest = resp.json()
        self.assertEqual(manifest["version"], version)
        self.assertEqual([s["type"] for s in manifest["sources"]], ["nfs", "https"])
        item = manifest["schedule"][0]["items"][0]
        self.assertEqual(item["sha256"], image.sha256)
        self.assertEqual(item["duration"], 10)

        # ETag: bez zmian -> 304
        self.assertEqual(client.get("/api/v1/devices/me/manifest", HTTP_IF_NONE_MATCH=f'"{version}"').status_code, 304)

        # Pobranie pliku z manifestu działa, obcego pliku nie.
        dl = client.get(f"/media/{image.sha256}")
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(b"".join(dl.streaming_content), b"\x89PNG fake image")
        other = self.add_media("Obcy", b"other bytes")
        self.assertEqual(client.get(f"/media/{other.sha256}").status_code, 404)

        # Zmiana playlisty zmienia wersję manifestu.
        PlaylistItem.objects.create(playlist=playlist, media=other, position=2, duration=5)
        hb2 = client.post("/api/v1/devices/me/heartbeat", {}, format="json").json()
        self.assertNotEqual(hb2["manifest_version"], version)

    def test_higher_priority_device_schedule_listed_first(self):
        data = self.enroll()
        device = Device.objects.get(pk=data["device_id"])
        approve_devices([device])
        media = self.add_media("A", b"aaa")
        daily, special = Playlist.objects.create(name="Dzienna"), Playlist.objects.create(name="Komunikat")
        PlaylistItem.objects.create(playlist=daily, media=media)
        PlaylistItem.objects.create(playlist=special, media=media)
        Schedule.objects.create(playlist=daily, group=self.reception, priority=10)
        Schedule.objects.create(playlist=special, device=device, priority=50, days="4",
                                start_time="12:00", end_time="14:00")
        manifest = self.as_device(data["device_secret"]).get("/api/v1/devices/me/manifest").json()
        self.assertEqual([e["playlist"] for e in manifest["schedule"]], ["Komunikat", "Dzienna"])
        self.assertEqual(manifest["schedule"][0]["from"], "12:00")

    def test_commands_delivered_once_and_result_recorded(self):
        data = self.enroll()
        device = Device.objects.get(pk=data["device_id"])
        approve_devices([device])
        queue_command([device], Command.Kind.RELOAD)
        client = self.as_device(data["device_secret"])
        commands = client.post("/api/v1/devices/me/heartbeat", {}, format="json").json()["commands"]
        self.assertEqual([c["kind"] for c in commands], ["reload"])
        self.assertEqual(client.post("/api/v1/devices/me/heartbeat", {}, format="json").json()["commands"], [])
        resp = client.post(f"/api/v1/devices/me/commands/{commands[0]['id']}/result", {"ok": True}, format="json")
        self.assertEqual(resp.json()["state"], "done")

    def test_nfs_exports_follow_active_devices(self):
        data = self.enroll()
        device = Device.objects.get(pk=data["device_id"])
        with self.captureOnCommitCallbacks(execute=True):
            approve_devices([device])
        exports = (TMP / "exports" / "ekranis.exports").read_text()
        self.assertIn("127.0.0.1(ro,root_squash,no_subtree_check)", exports)
        with self.captureOnCommitCallbacks(execute=True):
            block_devices([device])
        self.assertNotIn("127.0.0.1", (TMP / "exports" / "ekranis.exports").read_text())

    def test_unregister_removes_device_and_nfs_export(self):
        data = self.enroll()
        device = Device.objects.get(pk=data["device_id"])
        with self.captureOnCommitCallbacks(execute=True):
            approve_devices([device])
        shot = TMP / "screenshots" / f"{device.pk}.jpg"
        shot.parent.mkdir(parents=True, exist_ok=True)
        shot.write_bytes(b"jpg")
        client = self.as_device(data["device_secret"])
        with self.captureOnCommitCallbacks(execute=True):
            resp = client.post("/api/v1/devices/me/unregister", {}, format="json")
        self.assertEqual(resp.json(), {"removed": True})
        self.assertFalse(Device.objects.exists())
        self.assertFalse(shot.exists())
        self.assertNotIn("127.0.0.1", (TMP / "exports" / "ekranis.exports").read_text())
        self.assertEqual(client.post("/api/v1/devices/me/heartbeat", {}, format="json").status_code, 401)

    def test_blocked_device_rejected(self):
        data = self.enroll()
        block_devices([Device.objects.get(pk=data["device_id"])])
        resp = self.as_device(data["device_secret"]).post("/api/v1/devices/me/heartbeat", {}, format="json")
        self.assertEqual(resp.status_code, 401)

    def test_screenshot_upload_validation(self):
        import io

        from PIL import Image

        data = self.enroll()
        client = self.as_device(data["device_secret"])
        url = "/api/v1/devices/me/screenshot"
        self.assertEqual(client.post(url, b"<html>nie obraz</html>", content_type="image/jpeg").status_code, 400)
        self.assertEqual(client.post(url, b"\xff\xd8\xff" + b"0" * 300_000, content_type="image/jpeg").status_code, 400)
        self.assertEqual(client.post(url, b"\xff\xd8\xff uszkodzony", content_type="image/jpeg").status_code, 400)
        buf = io.BytesIO()
        Image.new("RGB", (3840, 2160), (250, 250, 250)).save(buf, "PNG")
        response = client.post(url, buf.getvalue(), content_type="image/png")
        self.assertEqual(response.status_code, 200)
        self.assertGreater(response.json()["brightness"], 240)
        device = Device.objects.get(pk=data["device_id"])
        with Image.open(TMP / "screenshots" / f"{device.pk}.jpg") as stored:
            self.assertEqual(stored.format, "JPEG")
            self.assertLessEqual(max(stored.size), 960)
        self.assertEqual(APIClient().post(url, buf.getvalue(), content_type="image/png").status_code, 401)

    def test_render_exports_rejects_garbage(self):
        with self.assertRaises(ValueError):
            render_exports(["10.0.0.1 *(rw)"])

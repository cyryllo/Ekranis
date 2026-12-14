# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Test integracyjny: prawdziwy agent (agent/ekranis_agent) ↔ prawdziwy serwer w wątku testowym.

Zastępowany jest tylko mpv (atrapa zapisująca, co miałoby grać). Sprawdza cały cykl:
rejestracja, akceptacja, manifest, pobranie plików, odtwarzanie, polecenia, zmiana
playlisty, brak serwera, start bez sieci i blokada urządzenia.
"""

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import LiveServerTestCase, override_settings

from devices.health import device_health
from devices.models import Command, Device, EnrollmentToken
from devices.screenshots import path_for as screenshot_path
from devices.services import approve_devices, block_devices, queue_command
from library.models import Media
from library.storage import ingest_upload
from library.tasks import process_media
from playlists.models import Playlist, PlaylistItem, Schedule

AGENT_DIR = Path(settings.BASE_DIR).parent / "agent"
TMP = Path(tempfile.mkdtemp(prefix="ekranis-integration-"))


class FakePlayer:
    """Atrapa odtwarzacza: zapamiętuje ostatnią playlistę zamiast sterować mpv."""

    enabled = True

    def __init__(self):
        self.entries, self.rotation, self.applied = None, None, 0

    def apply(self, entries, rotation=0, force=False):
        if (entries, rotation) == (self.entries, self.rotation) and not force:
            return False
        self.entries, self.rotation = list(entries), rotation
        self.applied += 1
        return True

    frame_color = (40, 120, 200)

    def screenshot(self, path):
        from PIL import Image

        Image.new("RGB", (1920, 1080), self.frame_color).save(path, "JPEG")

    def needs_reapply(self):
        return False

    def reset(self):
        self.entries = None

    def status(self):
        if not self.entries:
            return {"state": "idle"}
        return {"state": "playing", "file": os.path.basename(self.entries[0][0]), "position_advancing": True}


@skipUnless((AGENT_DIR / "ekranis_agent").is_dir(), "brak katalogu agenta obok serwera")
@override_settings(EKRANIS_MEDIA_STORE=TMP / "media", EKRANIS_INCOMING_DIR=TMP / "incoming",
                   EKRANIS_SCREENSHOT_DIR=TMP / "screenshots", EKRANIS_NFS_ENABLED=False)
class AgentIntegrationTests(LiveServerTestCase):
    host = "127.0.0.1"  # „localhost” na Windows najpierw próbuje IPv6 i każde zapytanie czeka ~2 s

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if str(AGENT_DIR) not in sys.path:
            sys.path.insert(0, str(AGENT_DIR))

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        from ekranis_agent.config import DEFAULTS

        override = override_settings(EKRANIS_PUBLIC_URL=self.live_server_url)
        override.enable()
        self.addCleanup(override.disable)

        self.dir = Path(tempfile.mkdtemp(dir=TMP))
        token, plain = EnrollmentToken.create(name="Integracja-TV", rotation=90)
        self.enroll_file = self.dir / "ekranis-enroll.json"
        self.enroll_file.write_text(json.dumps({"server": self.live_server_url, "enroll_token": plain}), "utf-8")
        self.cfg = dict(DEFAULTS)
        self.cfg.update({
            "enroll_files": [str(self.enroll_file)],
            "identity_file": str(self.dir / "device.json"),
            "ca_file": str(self.dir / "ca.pem"),
            "data_dir": str(self.dir / "data"),
            "cache_dir": str(self.dir / "cache"),
            "http_timeout": 5,
            "download_jitter_seconds": 0,
        })

    # --- pomocnicze ------------------------------------------------------------

    def new_agent(self):
        from ekranis_agent.identity import ensure_identity
        from ekranis_agent.main import Agent

        agent = Agent(self.cfg, ensure_identity(self.cfg))
        agent.player = FakePlayer()
        return agent

    def sync(self, agent):
        if agent.sync_due is not None:
            agent.sync_due = time.monotonic()
        agent.maybe_start_sync()
        if agent.sync_thread:
            agent.sync_thread.join(timeout=30)

    def add_media(self, name, data, ext):
        sha, rel, size = ingest_upload(SimpleUploadedFile("f" + ext, data), ext)
        media = Media.objects.create(name=name, kind="image" if ext == ".png" else "video", sha256=sha,
                                     rel_path=rel, size=size)
        process_media(media.pk)
        return media

    # --- scenariusz --------------------------------------------------------------

    def test_full_lifecycle(self):
        # Rejestracja z pliku: urządzenie czeka na akceptację, plik z tokenem znika.
        agent = self.new_agent()
        device = Device.objects.get(name="Integracja-TV")
        self.assertEqual((device.status, device.rotation), ("pending", 90))
        self.assertFalse(self.enroll_file.exists())
        agent.heartbeat()
        self.assertEqual(agent.status, "pending")
        self.assertIsNone(agent.pending)

        # Akceptacja + treść: agent pobiera manifest i pliki, odtwarzacz dostaje playlistę.
        approve_devices([device])
        image = self.add_media("Plakat", b"\x89PNG integration", ".png")
        video = self.add_media("Film", b"fake mp4 bytes " * 1000, ".mp4")
        playlist = Playlist.objects.create(name="Dzienna")
        PlaylistItem.objects.create(playlist=playlist, media=image, position=1, duration=15)
        PlaylistItem.objects.create(playlist=playlist, media=video, position=2)
        Schedule.objects.create(playlist=playlist, device=device, priority=10)

        agent.heartbeat()
        self.assertEqual(agent.status, "active")
        self.sync(agent)
        self.assertTrue(agent.last_sync["complete"], agent.last_sync)
        self.assertEqual(agent.last_sync["sources"], {"https": 2})
        agent.update_player()
        paths = [p for p, _ in agent.player.entries]
        self.assertEqual([Path(p).read_bytes() for p in paths], [b"\x89PNG integration", b"fake mp4 bytes " * 1000])
        self.assertEqual([o for _, o in agent.player.entries], ["image-display-duration=15", ""])
        self.assertEqual(agent.player.rotation, 90)

        # Raport trafia do panelu: co gra i która wersja manifestu.
        agent.heartbeat()
        device.refresh_from_db()
        self.assertEqual(device.last_status["playing"]["playlist"], "Dzienna")
        self.assertEqual(device.manifest_version_reported, agent.active["version"])

        # Polecenie z panelu wykonuje się przy następnym raporcie.
        queue_command([device], Command.Kind.RELOAD)
        agent.heartbeat()
        self.assertEqual(device.commands.get().state, Command.State.DONE)

        # Zrzut ekranu na polecenie: trafia na serwer, zmniejszony, z policzoną jasnością.
        queue_command([device], Command.Kind.SCREENSHOT)
        agent.heartbeat()
        device.refresh_from_db()
        self.assertIsNotNone(device.screenshot_at)
        self.assertGreater(device.screenshot_brightness, 50)
        self.assertTrue(screenshot_path(device).exists())
        self.assertEqual(device.commands.filter(kind="screenshot").get().state, Command.State.DONE)

        # Czarna klatka przy grającym odtwarzaczu = ostrzeżenie „Czarny obraz”.
        agent.player.frame_color = (0, 0, 0)
        agent.take_screenshot()
        agent.heartbeat()
        device.refresh_from_db()
        self.assertEqual(device_health(device).kind, "black")
        agent.player.frame_color = (40, 120, 200)
        agent.take_screenshot()

        # Zmiana playlisty: nowa wersja manifestu i nowa lista na ekranie.
        PlaylistItem.objects.filter(media=video).delete()
        agent.heartbeat()
        self.sync(agent)
        agent.update_player()
        self.assertEqual(len(agent.player.entries), 1)

        # Serwer niedostępny: agent nie wywraca się i gra dalej to samo.
        live_server = agent.client.server
        agent.client.server = "http://127.0.0.1:9"
        agent.heartbeat()
        agent.update_player()
        self.assertEqual(len(agent.player.entries), 1)

        # Restart agenta bez sieci: gra od razu z manifestu i plików na dysku.
        restarted = self.new_agent()
        restarted.client.server = "http://127.0.0.1:9"
        restarted.update_player()
        self.assertEqual([Path(p).read_bytes() for p, _ in restarted.player.entries], [b"\x89PNG integration"])

        # Blokada: serwer odrzuca agenta, a ten nie próbuje rejestracji bez nowego pliku.
        agent.client.server = live_server
        block_devices([device])
        agent.heartbeat()
        self.assertFalse(agent.needs_reenroll)
        self.assertEqual(len(agent.player.entries), 1)

    def test_retire_from_panel_and_unregister(self):
        from unittest import mock

        from ekranis_agent.main import RETIRE_COMMAND, UPDATE_COMMAND, unregister

        from panel.models import AuditLog

        agent = self.new_agent()
        device = Device.objects.get(name="Integracja-TV")
        approve_devices([device])
        agent.heartbeat()

        # Mock subprocess.run działa na cały moduł subprocess, więc odczyty stanu systemu w raporcie
        # (np. systemctl is-active tam, gdzie systemctl jest) dostałyby MagicMock zamiast tekstu.
        def no_system_probes():
            return mock.patch("ekranis_agent.sysinfo._run", return_value=None)

        # „Wycofaj ekran”: agent zleca odinstalowanie osobnej jednostce systemd i melduje wykonanie.
        queue_command([device], Command.Kind.RETIRE)
        command = device.commands.get(kind="retire")
        with mock.patch("ekranis_agent.main.subprocess.run") as run, no_system_probes():
            agent.heartbeat()
        run.assert_called_once_with(["sudo", "-n", *RETIRE_COMMAND], check=True, timeout=60)
        command.refresh_from_db()
        self.assertEqual(command.state, Command.State.DONE)

        # „Aktualizuj agenta”: też osobna jednostka systemd (aktualizacja paczki restartuje agenta).
        queue_command([device], Command.Kind.UPDATE_AGENT)
        with mock.patch("ekranis_agent.main.subprocess.run") as run, no_system_probes():
            agent.heartbeat()
        run.assert_called_once_with(["sudo", "-n", *UPDATE_COMMAND], check=True, timeout=60)
        self.assertEqual(device.commands.get(kind="update_agent").state, Command.State.DONE)

        # Skrypt odinstalowania wyrejestrowuje urządzenie: znika z bazy razem z wpisami tylko dla niego.
        playlist = Playlist.objects.create(name="Tylko ten ekran")
        Schedule.objects.create(playlist=playlist, device=device)
        self.assertEqual(unregister(self.cfg), 0)
        self.assertFalse(Device.objects.filter(pk=device.pk).exists())
        self.assertFalse(Schedule.objects.filter(playlist=playlist).exists())
        self.assertTrue(AuditLog.objects.filter(action="wyrejestrowanie", object_repr="Integracja-TV").exists())
        # Drugi raz: serwer już go nie zna, to nie jest błąd.
        self.assertEqual(unregister(self.cfg), 0)

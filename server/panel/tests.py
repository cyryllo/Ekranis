# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import io
import json
import shutil
import tempfile
import zipfile
from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from devices.models import Device, Group
from library.models import Media
from library.storage import ingest_upload
from library.tasks import process_media
from playlists.models import Playlist, PlaylistItem, Schedule

from .access import ADMIN_GROUP, OPERATOR_GROUP
from .health import device_health
from .models import AuditLog

TMP = Path(tempfile.mkdtemp(prefix="ekranis-panel-test-"))


@override_settings(EKRANIS_MEDIA_STORE=TMP / "media", EKRANIS_INCOMING_DIR=TMP / "incoming",
                   EKRANIS_NFS_ENABLED=False, EKRANIS_PUBLIC_URL="https://ekranis.test")
class PanelTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user("admin", password="x-very-long-password")
        self.admin.groups.add(AuthGroup.objects.get(name=ADMIN_GROUP))
        self.operator = User.objects.create_user("marketing", password="x-very-long-password")
        self.operator.groups.add(AuthGroup.objects.get(name=OPERATOR_GROUP))
        self.client.force_login(self.admin)

        self.building = Group.objects.create(name="Budynek A")
        self.reception = Group.objects.create(name="Recepcja", parent=self.building)
        self.device = Device.objects.create(name="Recepcja-TV1", serial="s-1", status=Device.Status.ACTIVE,
                                            last_seen=timezone.now(), last_ip="10.0.0.5", rotation=90)
        self.device.groups.add(self.reception)
        self.image = self.add_media("Plakat", b"\x89PNG fake", ".png")
        self.video = self.add_media("Wideo", b"video bytes", ".mp4")
        self.playlist = Playlist.objects.create(name="Dzienna")
        PlaylistItem.objects.create(playlist=self.playlist, media=self.image, position=1)
        self.schedule = Schedule.objects.create(playlist=self.playlist, group=self.building, priority=10,
                                                start_time="07:00", end_time="18:00", days="01234")

    def add_media(self, name, content, ext):
        sha, rel, size = ingest_upload(SimpleUploadedFile("f" + ext, content), ext)
        media = Media.objects.create(name=name, kind="image" if ext == ".png" else "video", sha256=sha,
                                     rel_path=rel, size=size)
        process_media(media.pk)
        media.refresh_from_db()
        return media

    def url(self, name, *args):
        return reverse(f"panel:{name}", args=args)

    # --- dostęp ----------------------------------------------------------------

    def test_anonymous_redirected_to_login(self):
        self.client.logout()
        response = self.client.get(self.url("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(self.url("login"), response["Location"])
        self.assertEqual(self.client.get(self.url("login")).status_code, 200)

    def test_root_redirects_to_panel(self):
        self.assertRedirects(self.client.get("/"), self.url("dashboard"))

    def test_operator_sees_content_but_not_devices(self):
        self.client.force_login(self.operator)
        for name in ("dashboard", "media", "schedule"):
            self.assertEqual(self.client.get(self.url(name)).status_code, 200, name)
        self.assertEqual(self.client.get(self.url("playlist-detail", self.playlist.pk)).status_code, 200)
        for name in ("devices", "groups", "enroll", "alerts", "settings", "audit"):
            self.assertEqual(self.client.get(self.url(name)).status_code, 403, name)
        html = self.client.get(self.url("dashboard")).content.decode()
        self.assertNotIn(self.url("devices"), html)

    def test_user_without_role_forbidden(self):
        nobody = get_user_model().objects.create_user("nobody", password="x-very-long-password")
        self.client.force_login(nobody)
        self.assertEqual(self.client.get(self.url("dashboard")).status_code, 403)

    # --- wszystkie strony ------------------------------------------------------

    def test_all_admin_pages_render(self):
        pages = [
            self.url("dashboard"), self.url("devices"), self.url("devices") + "?stan=offline",
            self.url("device-detail", self.device.pk),
            *(self.url("device-detail", self.device.pk) + f"?tab={t}" for t in ("harmonogram", "zdarzenia", "ustawienia")),
            self.url("enroll"), self.url("enroll") + "?tryb=csv", self.url("group-detail", self.building.pk),
            self.url("media"), self.url("media") + "?rodzaj=video", self.url("media-edit", self.image.pk),
            self.url("playlist-detail", self.playlist.pk), self.url("schedule"),
            self.url("schedule") + f"?cel=d{self.device.pk}", self.url("schedule-new"),
            self.url("schedule-edit", self.schedule.pk),
            *(self.url("alerts") + f"?tab={t}" for t in ("aktywne", "historia", "zdarzenia", "reguly")),
            *(self.url("settings") + f"?sekcja={s}" for s in ("poczta", "bezpieczenstwo", "pliki", "uzytkownicy", "profile")),
            self.url("audit"),
        ]
        for page in pages:
            response = self.client.get(page)
            self.assertEqual(response.status_code, 200, page)

    def test_autorefresh_only_on_status_pages(self):
        """Co minutę odświeżają się strony ze stanem ekranów; formularze nie (skasowałoby to wpisywane dane)."""
        refreshing = [self.url("dashboard"), self.url("devices"), self.url("device-detail", self.device.pk),
                      self.url("alerts"), self.url("schedule")]
        static = [self.url("schedule-new"), self.url("schedule-edit", self.schedule.pk),
                  self.url("playlist-detail", self.playlist.pk), self.url("settings"), self.url("media")]
        for page in refreshing:
            self.assertContains(self.client.get(page), '<main class="main" id="main" data-autorefresh="60">',
                                msg_prefix=page)
        for page in static:
            self.assertNotContains(self.client.get(page), "data-autorefresh", msg_prefix=page)
        self.assertRedirects(self.client.get(self.url("groups")), self.url("group-detail", self.building.pk))
        self.assertRedirects(self.client.get(self.url("playlists")), self.url("playlist-detail", self.playlist.pk))

    def test_empty_database_pages_render(self):
        Schedule.objects.all().delete()
        Playlist.objects.all().delete()
        Device.objects.all().delete()
        Group.objects.exclude(parent=None).delete()
        Group.objects.all().delete()
        for name in ("dashboard", "devices", "groups", "playlists", "schedule", "alerts"):
            self.assertEqual(self.client.get(self.url(name)).status_code, 200, name)

    # --- urządzenia ------------------------------------------------------------

    def test_device_command_and_settings(self):
        self.client.post(self.url("device-command", self.device.pk), {"kind": "reload"})
        self.assertEqual(self.device.commands.get().kind, "reload")
        response = self.client.post(self.url("device-detail", self.device.pk) + "?tab=ustawienia",
                                    {"name": "Recepcja-TV9", "groups": [self.building.pk], "rotation": 180, "profile": ""})
        self.assertEqual(response.status_code, 302)
        self.device.refresh_from_db()
        self.assertEqual((self.device.name, self.device.rotation), ("Recepcja-TV9", 180))
        self.assertEqual(list(self.device.groups.all()), [self.building])

    def test_bulk_actions_and_external_next_ignored(self):
        response = self.client.post(self.url("devices-bulk"), {"ids": [self.device.pk], "action": "sync",
                                                               "next": "https://evil.example/"})
        self.assertRedirects(response, self.url("devices"), fetch_redirect_response=False)
        self.assertEqual(self.device.commands.get().kind, "sync")

    def test_health_levels(self):
        self.assertEqual(device_health(self.device).level, "ok")
        self.device.last_status = {"system": {"throttled": {"undervoltage_now": True}}}
        self.assertEqual(device_health(self.device).label, "Niedobór napięcia")
        self.device.last_status = {"playback": {"state": "unavailable"}}
        self.assertEqual(device_health(self.device).level, "bad")
        self.device.last_seen = timezone.now() - timedelta(hours=2)
        self.assertEqual(device_health(self.device).label, "Offline")

    # --- kreator ---------------------------------------------------------------

    def test_enroll_wizard_end_to_end(self):
        response = self.client.post(self.url("enroll"), {"name": "Hol C", "group": self.building.pk,
                                                         "ttl_days": 7, "rotation": 90})
        self.assertRedirects(response, self.url("enroll") + "?krok=2")
        self.assertContains(self.client.get(self.url("enroll") + "?krok=2"), "ekranis-enroll-Hol-C.json")
        self.assertContains(self.client.get(self.url("enroll") + "?krok=3"), "sudo bash ekranis-install-Hol-C.sh")
        payload = json.loads(self.client.get(self.url("enroll-download")).content)
        self.assertEqual(payload["server"], "https://ekranis.test")
        # Skrypt instalacyjny: ten sam token w środku, oba skrypty agenta wbudowane, wywołanie z repozytorium.
        script = self.client.get(self.url("enroll-download-script"))
        self.assertIn('filename="ekranis-install-Hol-C.sh"', script["Content-Disposition"])
        body = script.content.decode()
        self.assertTrue(body.startswith("#!/usr/bin/env bash"))
        embedded = body.split("base64 -d > \"$WORK/ekranis-enroll.json\" <<'EKRANIS_PLIK_KONIEC'\n")[1]
        embedded = embedded.split("EKRANIS_PLIK_KONIEC")[0]
        self.assertEqual(json.loads(base64.b64decode(embedded))["enroll_token"], payload["enroll_token"])
        self.assertIn('APT_REPO="$(dirname', body)        # install-screen.sh
        self.assertIn("def server_and_ca():", body)       # apt-repo.py
        self.assertIn('--apt-repo "$WORK/apt-repo.py" --enroll-file "$WORK/ekranis-enroll.json"', body)
        self.assertEqual(body.count("\nEKRANIS_PLIK_KONIEC\n"), 3)

        self.assertContains(self.client.get(self.url("enroll-status")), "jeszcze się nie zgłosiło")
        api = APIClient()
        resp = api.post("/api/v1/enroll", {"token": payload["enroll_token"], "serial": "new-serial"}, format="json")
        self.assertEqual(resp.status_code, 201)
        device = Device.objects.get(serial="new-serial")
        self.assertEqual((device.name, device.rotation, device.status), ("Hol C", 90, "pending"))
        self.assertContains(self.client.get(self.url("enroll-status")), "Zaakceptuj urządzenie")
        self.client.post(self.url("device-approve", device.pk))
        device.refresh_from_db()
        self.assertEqual(device.status, "active")

    def test_bulk_csv(self):
        csv_bytes = "nazwa;grupa;obrot\nTV-A;Budynek A / Recepcja;90\nTV-B;Nie ma;0\nTV-C;Budynek A;270\n".encode()
        self.client.post(self.url("enroll") + "?tryb=csv", {"csv_file": SimpleUploadedFile("a.csv", csv_bytes)})
        page = self.client.get(self.url("enroll") + "?tryb=csv")
        self.assertContains(page, "Nie ma takiej grupy")
        self.assertContains(page, "2 z 3 wierszy")
        response = self.client.post(self.url("enroll") + "?tryb=csv", {"generate": "1"})
        self.assertEqual(response["Content-Type"], "application/zip")
        names = zipfile.ZipFile(io.BytesIO(response.content)).namelist()
        self.assertEqual(sorted(names), ["ekranis-enroll-TV-A.json", "ekranis-enroll-TV-C.json",
                                         "ekranis-install-TV-A.sh", "ekranis-install-TV-C.sh"])

    # --- playlisty (HTMX) ------------------------------------------------------

    def test_playlist_editor_htmx(self):
        hx = {"HTTP_HX_REQUEST": "true"}
        response = self.client.post(self.url("playlist-add", self.playlist.pk, self.video.pk), **hx)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="editor"')
        items = list(self.playlist.items.order_by("position"))
        self.assertEqual([i.media for i in items], [self.image, self.video])

        self.client.post(self.url("playlist-move", self.playlist.pk, items[1].pk, "gora"), **hx)
        self.assertEqual([i.media for i in self.playlist.items.order_by("position")], [self.video, self.image])

        self.client.post(self.url("playlist-duration", self.playlist.pk, items[0].pk), {"duration": "25"}, **hx)
        items[0].refresh_from_db()
        self.assertEqual(items[0].duration, 25)

        self.client.post(self.url("playlist-remove", self.playlist.pk, items[1].pk), **hx)
        self.assertEqual(self.playlist.items.count(), 1)

        library = self.client.get(self.url("playlist-library", self.playlist.pk) + "?q=Wid")
        self.assertContains(library, "Wideo")
        self.assertNotContains(library, "Plakat")

    def test_playlist_without_htmx_redirects(self):
        response = self.client.post(self.url("playlist-add", self.playlist.pk, self.video.pk))
        self.assertRedirects(response, self.url("playlist-detail", self.playlist.pk))

    # --- harmonogram -----------------------------------------------------------

    def test_schedule_create_and_calendar(self):
        response = self.client.post(self.url("schedule-new"), {
            "playlist": self.playlist.pk, "target_type": "device", "device": self.device.pk,
            "days_list": ["4"], "start_time": "22:00", "end_time": "06:00", "priority": 50, "enabled": "on",
        })
        self.assertEqual(response.status_code, 302)
        created = Schedule.objects.get(device=self.device)
        self.assertEqual((created.days, created.priority), ("4", 50))
        calendar = self.client.get(self.url("schedule") + f"?cel=d{self.device.pk}&tydzien=2026-11-16")
        self.assertContains(calendar, "prio 50")
        self.assertContains(calendar, "prio 10")

    def test_schedule_form_requires_target(self):
        response = self.client.post(self.url("schedule-new"), {
            "playlist": self.playlist.pk, "target_type": "group", "days_list": ["0"], "priority": 10,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Wybierz grupę")

    # --- biblioteka ------------------------------------------------------------

    def test_media_upload_and_duplicates(self):
        files = [SimpleUploadedFile("nowy.png", b"\x89PNG new image"), SimpleUploadedFile("plik.exe", b"MZ"),
                 SimpleUploadedFile("kopia.png", b"\x89PNG fake")]
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url("media-upload"), {"files": files, "folder": "Promocje"}, follow=True)
        self.assertContains(response, "Wgrano plików: 1")
        self.assertContains(response, "nieobsługiwany typ")
        self.assertContains(response, "już jest")
        media = Media.objects.get(name="nowy")
        self.assertEqual((media.folder, media.status), ("Promocje", "ready"))
        self.assertEqual(self.client.get(self.url("media-file", media.pk)).status_code, 200)

    def test_upload_into_new_playlist(self):
        files = [SimpleUploadedFile("10-b.png", b"\x89PNG ten"), SimpleUploadedFile("2-a.png", b"\x89PNG two"),
                 SimpleUploadedFile("stary.png", b"\x89PNG fake")]   # ostatni to duplikat Plakatu
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url("media-upload"), {"files": files, "playlist": "Migracja"})
        playlist = Playlist.objects.get(name="Migracja")
        self.assertRedirects(response, self.url("playlist-detail", playlist.pk), fetch_redirect_response=False)
        self.assertEqual([i.media.name for i in playlist.items.order_by("position")], ["2-a", "10-b", "Plakat"])

    def test_media_grid_refreshes_only_while_processing(self):
        page = self.client.get(self.url("media"))
        self.assertNotContains(page, 'hx-trigger="every 3s"')
        Media.objects.filter(pk=self.image.pk).update(status=Media.Status.PROCESSING)
        page = self.client.get(self.url("media"))
        self.assertContains(page, 'hx-trigger="every 3s"')

    def test_media_in_playlist_cannot_be_deleted(self):
        response = self.client.post(self.url("media-delete", self.image.pk), follow=True)
        self.assertTrue(Media.objects.filter(pk=self.image.pk).exists())
        self.assertContains(response, "jest w playlistach „Dzienna”")
        # strona materiału: gdzie gra (playlista i jej wpis w harmonogramie) i co zrobić przed usunięciem
        page = self.client.get(self.url("media-edit", self.image.pk))
        self.assertContains(page, "Playlista „Dzienna”")
        self.assertContains(page, self.url("schedule-edit", self.schedule.pk))
        self.assertContains(page, "07:00–18:00")
        self.assertContains(page, "Samo usunięcie wpisu w harmonogramie nie wystarczy")
        unscheduled = Playlist.objects.create(name="Zapas")
        PlaylistItem.objects.create(playlist=unscheduled, media=self.image, position=1)
        self.assertContains(self.client.get(self.url("media-edit", self.image.pk)), "nie ma jej w harmonogramie")

    # --- grupy i ustawienia ----------------------------------------------------

    def test_groups_crud(self):
        self.client.post(self.url("group-create"), {"name": "Stołówka", "parent": self.building.pk})
        canteen = Group.objects.get(name="Stołówka")
        self.client.post(self.url("group-assign", canteen.pk), {"devices": [self.device.pk]})
        self.assertIn(canteen, self.device.groups.all())
        self.client.post(self.url("group-edit", canteen.pk), {"name": "Kantyna", "parent": self.building.pk})
        canteen.refresh_from_db()
        self.assertEqual(canteen.name, "Kantyna")
        self.client.post(self.url("group-delete", self.building.pk))  # ma podgrupy: chronione
        self.assertTrue(Group.objects.filter(pk=self.building.pk).exists())
        self.client.post(self.url("group-delete", canteen.pk))
        self.assertFalse(Group.objects.filter(pk=canteen.pk).exists())

    # --- dziennik zmian i wyciszanie ---------------------------------------------

    def test_audit_log_records_changes(self):
        hx = {"HTTP_HX_REQUEST": "true"}
        self.client.post(self.url("playlist-add", self.playlist.pk, self.video.pk), **hx)
        self.client.post(self.url("device-command", self.device.pk), {"kind": "reload"})
        self.client.post(self.url("schedule-delete", self.schedule.pk))
        self.client.force_login(self.operator)
        self.client.post(self.url("playlist-create"), {"name": "Lunch"})

        log = AuditLog.objects.order_by("id")
        self.assertEqual([(e.username, e.object_type, e.action) for e in log], [
            ("admin", "playlist", "dodanie pozycji"),
            ("admin", "device", "polecenie: Przeładuj playlistę"),
            ("admin", "schedule", "usunięcie wpisu"),
            ("marketing", "playlist", "utworzenie"),
        ])
        self.assertIn("Dzienna → Budynek A", log[2].details)

        self.client.force_login(self.admin)
        page = self.client.get(self.url("audit") + "?kto=marketing")
        self.assertEqual([e.object_repr for e in page.context["page"].object_list], ["Lunch"])
        page = self.client.get(self.url("audit") + "?rodzaj=device")
        self.assertEqual([e.object_repr for e in page.context["page"].object_list], ["Recepcja-TV1"])
        page = self.client.get(self.url("audit") + "?q=Budynek")
        self.assertEqual([e.action for e in page.context["page"].object_list], ["usunięcie wpisu"])

    def test_mute_device(self):
        self.client.post(self.url("device-mute", self.device.pk), {"hours": "8"})
        self.device.refresh_from_db()
        self.assertTrue(self.device.alerts_muted)
        self.assertContains(self.client.get(self.url("device-detail", self.device.pk)), "alerty wyciszone do")
        self.client.post(self.url("device-mute", self.device.pk), {"hours": ""})
        self.device.refresh_from_db()
        self.assertFalse(self.device.alerts_muted)
        self.assertEqual(AuditLog.objects.filter(object_type="device").count(), 2)

    def test_settings_users(self):
        self.client.post(self.url("settings-user-create"), {"username": "hr", "password": "Bardzo-dlugie-haslo-1",
                                                            "role": OPERATOR_GROUP})
        hr = get_user_model().objects.get(username="hr")
        self.assertTrue(hr.groups.filter(name=OPERATOR_GROUP).exists())
        self.client.post(self.url("settings-user-update", hr.pk), {"action": "admin"})
        self.assertTrue(hr.groups.filter(name=ADMIN_GROUP).exists())
        self.assertFalse(hr.groups.filter(name=OPERATOR_GROUP).exists())
        self.client.post(self.url("settings-user-update", self.admin.pk), {"action": "deactivate"})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_account_password_change(self):
        self.client.force_login(self.operator)
        page = self.client.get(self.url("account"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "marketing")
        self.assertContains(self.client.get(self.url("dashboard")), self.url("account"))  # link w ramce użytkownika
        wrong = self.client.post(self.url("account"), {"old_password": "zle-haslo", "new_password1": "Nowe-Haslo-2026!",
                                                       "new_password2": "Nowe-Haslo-2026!"})
        self.assertEqual(wrong.status_code, 200)
        self.operator.refresh_from_db()
        self.assertTrue(self.operator.check_password("x-very-long-password"))
        ok = self.client.post(self.url("account"), {"old_password": "x-very-long-password",
                                                    "new_password1": "Nowe-Haslo-2026!",
                                                    "new_password2": "Nowe-Haslo-2026!"})
        self.assertRedirects(ok, self.url("account"))
        self.operator.refresh_from_db()
        self.assertTrue(self.operator.check_password("Nowe-Haslo-2026!"))
        self.assertEqual(self.client.get(self.url("account")).status_code, 200)  # sesja przetrwała zmianę hasła
        self.assertTrue(AuditLog.objects.filter(action="zmiana własnego hasła", username="marketing").exists())

    def test_admin_sets_user_password(self):
        url = self.url("settings-user-update", self.operator.pk)
        self.client.post(url, {"action": "password", f"p{self.operator.pk}-new_password1": "Inne-Haslo-2026!",
                               f"p{self.operator.pk}-new_password2": "Niezgodne-2026!"})
        self.operator.refresh_from_db()
        self.assertTrue(self.operator.check_password("x-very-long-password"))
        self.client.post(url, {"action": "password", f"p{self.operator.pk}-new_password1": "Inne-Haslo-2026!",
                               f"p{self.operator.pk}-new_password2": "Inne-Haslo-2026!"})
        self.operator.refresh_from_db()
        self.assertTrue(self.operator.check_password("Inne-Haslo-2026!"))
        self.assertTrue(AuditLog.objects.filter(action="zmiana hasła", object_id=str(self.operator.pk)).exists())
        # własne hasło tylko przez „Moje konto” (ze starym hasłem), operator nie ustawia cudzych haseł
        self.client.post(self.url("settings-user-update", self.admin.pk),
                         {"action": "password", f"p{self.admin.pk}-new_password1": "Inne-Haslo-2026!",
                          f"p{self.admin.pk}-new_password2": "Inne-Haslo-2026!"})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password("x-very-long-password"))
        self.client.force_login(self.operator)
        denied = self.client.post(self.url("settings-user-update", self.admin.pk),
                                  {"action": "password", f"p{self.admin.pk}-new_password1": "Inne-Haslo-2026!",
                                   f"p{self.admin.pk}-new_password2": "Inne-Haslo-2026!"})
        self.assertEqual(denied.status_code, 403)

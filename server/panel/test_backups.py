# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from panel import backups
from panel.access import OPERATOR_GROUP

URL = reverse("panel:settings") + "?sekcja=kopie"


class _BackupBase(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("admin", "a@example.com", "x")
        self.client.force_login(self.admin)
        self.dir = backups.control_dir()
        self.dir.mkdir(parents=True, exist_ok=True)
        for name in ("state.json", "status.json", "history.json"):
            (self.dir / name).unlink(missing_ok=True)
        for req in backups.pending_requests():
            req.unlink()

    def write_state(self, created=None, remote=False, files=("ekranis-20261124-121000.dump",)):
        created = created or timezone.now() - timedelta(hours=2)
        state = {"version": 1, "backups": [
            {"file": f, "stamp": f[8:-5], "created": created.isoformat(), "db_bytes": 102400,
             "config_bytes": 8192, "label": "automatyczna", "user": ""} for f in files],
            "last_backup": created.isoformat(), "media": {"files": 4, "bytes": 14_000_000},
            "backup_dir": "/srv/ekranis-backup", "backup_dir_bytes": 15_000_000, "disk_free": 10**11,
            "disk_total": 5 * 10**11, "keep_days": 14, "remote_target": remote, "next_run": "Wed 2026-11-25 02:34:52 CET"}
        if remote:  # udana wysyłka na NAS przed chwilą
            state["remote_last"] = {"time": timezone.now().isoformat(), "ok": True, "message": "wysłano"}
        (self.dir / "state.json").write_text(json.dumps(state), encoding="utf-8")

class BackupPanelTests(_BackupBase):
    def test_not_installed_message(self):
        page = self.client.get(URL)
        self.assertContains(page, "nie jest jeszcze zainstalowana")

    def test_overview_and_warnings(self):
        self.write_state(created=timezone.now() - timedelta(hours=40))
        page = self.client.get(URL)
        self.assertContains(page, "ekranis-20261124-121000.dump")
        self.assertContains(page, "ponad 36 godziny")
        self.assertContains(page, "ustaw kopię poza serwerem (NAS)")
        self.write_state(remote=True)
        page = self.client.get(URL)
        self.assertContains(page, "w porządku")

    def test_remote_status_shown_and_failure_warned(self):
        self.write_state(remote=True)
        state = json.loads((self.dir / "state.json").read_text(encoding="utf-8"))
        state["remote_last"] = {"time": timezone.now().isoformat(), "ok": False,
                                "message": "zasób /mnt/nas nie jest zamontowany (NAS odłączony?)"}
        (self.dir / "state.json").write_text(json.dumps(state), encoding="utf-8")
        page = self.client.get(URL)
        self.assertContains(page, "nie udała się")
        self.assertContains(page, "NAS odłączony")
        state["remote_last"]["ok"] = True
        (self.dir / "state.json").write_text(json.dumps(state), encoding="utf-8")
        page = self.client.get(URL)
        self.assertContains(page, "w porządku")

    def test_backup_request_and_busy_lock(self):
        self.write_state()
        self.client.post(reverse("panel:settings-backup-create"))
        (req,) = backups.pending_requests()
        self.assertEqual(json.loads(req.read_text(encoding="utf-8")),
                         {"action": "backup", "file": "", "user": "admin"})
        page = self.client.get(URL)
        self.assertContains(page, 'hx-trigger="every 3s"')  # odświeżanie, dopóki host nie wykona
        self.client.post(reverse("panel:settings-backup-create"))
        self.assertEqual(len(backups.pending_requests()), 1)  # drugie zlecenie odrzucone

    def test_restore_requires_confirmation_and_known_file(self):
        self.write_state()
        name = "ekranis-20261124-121000.dump"
        self.client.post(reverse("panel:settings-backup-restore"), {"file": name, "confirm": "tak"})
        self.assertEqual(backups.pending_requests(), [])
        self.client.post(reverse("panel:settings-backup-restore"), {"file": "../../etc/shadow", "confirm": "PRZYWRÓĆ"})
        self.client.post(reverse("panel:settings-backup-restore"),
                         {"file": "ekranis-20990101-000000.dump", "confirm": "PRZYWRÓĆ"})
        self.assertEqual(backups.pending_requests(), [])
        self.client.post(reverse("panel:settings-backup-restore"), {"file": name, "confirm": "przywróć"})
        (req,) = backups.pending_requests()
        self.assertEqual(json.loads(req.read_text(encoding="utf-8"))["action"], "restore")

    def test_history_survives_and_shows_log(self):
        self.write_state()
        (self.dir / "history.json").write_text(json.dumps([
            {"id": "1", "action": "restore", "file": "ekranis-20261124-121000.dump", "user": "admin",
             "started": timezone.now().isoformat(), "finished": timezone.now().isoformat(), "ok": False,
             "message": "odtworzenie nieudane", "log": ["== Odtwarzam", "pg_restore: błąd"]}]), encoding="utf-8")
        page = self.client.get(URL)
        self.assertContains(page, "odtworzenie nieudane")
        self.assertContains(page, "pg_restore: błąd")

    def test_operator_has_no_access(self):
        operator = get_user_model().objects.create_user("op", "o@example.com", "x")
        operator.groups.add(AuthGroup.objects.get(name=OPERATOR_GROUP))
        self.client.force_login(operator)
        self.assertNotEqual(self.client.get(URL).status_code, 200)
        self.client.post(reverse("panel:settings-backup-create"))
        self.assertEqual(backups.pending_requests(), [])


class RemoteBackupPanelTests(_BackupBase):
    """Ustawienia NAS w panelu (zapis trafia do hosta jako zlecenie)."""

    SMB = {"mode": "smb", "smb_share": "//nas.firma.local/kopie", "smb_subdir": "ekranis", "smb_user": "backup",
           "smb_password": "Tajne!123", "smb_domain": "", "smb_port": "445", "smb_vers": "3.0",
           "ssh_host": "", "ssh_port": "22", "ssh_user": "", "ssh_path": ""}

    def test_save_smb_creates_request_with_password_but_not_in_audit(self):
        self.write_state()
        self.client.post(reverse("panel:settings-backup-remote"), self.SMB)
        (req,) = backups.pending_requests()
        payload = json.loads(req.read_text(encoding="utf-8"))
        self.assertEqual(payload["action"], "configure_remote")
        self.assertEqual((payload["remote"]["mode"], payload["remote"]["smb_password"]), ("smb", "Tajne!123"))
        from panel.models import AuditLog
        entry = AuditLog.objects.get(action="zmiana kopii poza serwerem")
        self.assertNotIn("Tajne", entry.details)

    def test_validation_errors(self):
        self.write_state()
        bad = dict(self.SMB, smb_share="nas/kopie", smb_password="")
        page = self.client.post(reverse("panel:settings-backup-remote"), bad, follow=True)
        self.assertEqual(backups.pending_requests(), [])
        self.assertContains(page, "Format: //serwer/udział")
        self.assertContains(page, "Podaj hasło do udziału")
        ssh = dict(self.SMB, mode="ssh", ssh_host="nas", ssh_user="backup", ssh_path="/a/../b")
        self.client.post(reverse("panel:settings-backup-remote"), ssh)
        self.assertEqual(backups.pending_requests(), [])

    def test_page_shows_public_key_and_test_button(self):
        self.write_state(remote=True)
        state = json.loads((self.dir / "state.json").read_text(encoding="utf-8"))
        state["remote"] = {"mode": "ssh", "ssh_host": "192.168.50.20", "ssh_port": "2222", "ssh_user": "backup",
                           "ssh_path": "/kopie", "has_password": False, "public_key": "ssh-ed25519 AAAATEST ekranis-backup"}
        state["remote_test"] = {"time": timezone.now().isoformat(), "ok": True, "message": "połączenie OK, zapis działa"}
        (self.dir / "state.json").write_text(json.dumps(state), encoding="utf-8")
        page = self.client.get(URL)
        self.assertContains(page, "ssh-ed25519 AAAATEST ekranis-backup")
        self.assertContains(page, "Sprawdź połączenie")
        self.assertContains(page, "połączenie OK, zapis działa")
        self.assertContains(page, 'value="192.168.50.20"')
        self.client.post(reverse("panel:settings-backup-remote-test"))
        (req,) = backups.pending_requests()
        self.assertEqual(json.loads(req.read_text(encoding="utf-8"))["action"], "test_remote")


class HostMessagesTests(TestCase):
    """Komunikaty skryptów hosta (zawsze po polsku) tłumaczone przy wyświetlaniu."""

    def test_translate(self):
        from django.utils import translation

        from panel.host_messages import translate

        with translation.override("en"):
            self.assertEqual(translate("połączenie OK, zapis działa"), "connection OK, writing works")
            self.assertEqual(translate("   12 plików, 3,4M"), "   12 files, 3,4M")
            self.assertEqual(translate("BŁĄD: brak prawa zapisu w udziale"), "ERROR: no write permission on the share")
            self.assertEqual(translate("utworzono ekranis-20261218-0300"), "created ekranis-20261218-0300")
            self.assertEqual(translate("coś zupełnie innego"), "coś zupełnie innego")
            self.assertEqual(translate(""), "")
        with translation.override("pl"):
            self.assertEqual(translate("połączenie OK, zapis działa"), "połączenie OK, zapis działa")

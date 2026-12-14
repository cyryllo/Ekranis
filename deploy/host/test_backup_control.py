# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Testy wykonawcy zleceń kopii (bez Dockera: skrypty kopii i odtwarzania zastąpione atrapami).

    python -m unittest deploy/host/test_backup_control.py     (z katalogu głównego repozytorium)
"""

import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("backup_control", HERE / "backup_control.py")
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)

FAKE_BACKUP = r'''
import itertools, json, os, sys, time
from pathlib import Path
d = Path(sys.argv[1])
if "--test-remote" in sys.argv:
    d.mkdir(parents=True, exist_ok=True)
    (d / ".remote-test.json").write_text(json.dumps({"ok": True, "message": "połączenie OK, zapis działa"}),
                                         encoding="utf-8")
    sys.exit(0)
(d / "db").mkdir(parents=True, exist_ok=True); (d / "config").mkdir(exist_ok=True)
for n in itertools.count():
    stamp = time.strftime("%Y%m%d-%H%M") + f"{n:02d}"
    if not (d / "db" / f"ekranis-{stamp}.dump").exists():
        break
(d / "db" / f"ekranis-{stamp}.dump").write_text("baza " + Path(sys.argv[2]).read_text())
(d / "config" / f"config-{stamp}.tar.gz").write_text("konfiguracja")
print("== Kopia zakończona:", stamp)
'''
FAKE_RESTORE = r'''
import sys
from pathlib import Path
dump, live = Path(sys.argv[2]), Path(sys.argv[1])
live.write_text(dump.read_text().removeprefix("baza "))
print("== Odtwarzam", dump.name)
'''


class BackupControlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ekranis-bc-"))
        self.backup_dir, self.control = self.tmp / "backup", self.tmp / "control"
        self.live_db = self.tmp / "baza.txt"
        self.live_db.write_text("stan-1")
        (self.tmp / "fake_backup.py").write_text(FAKE_BACKUP, encoding="utf-8")
        (self.tmp / "fake_restore.py").write_text(FAKE_RESTORE, encoding="utf-8")
        self.env = {
            "EKRANIS_BACKUP_DEFAULTS": str(self.tmp / "brak"),
            "EKRANIS_BACKUP_DIR": str(self.backup_dir),
            "EKRANIS_CONTROL_DIR": str(self.control),
            "EKRANIS_BACKUP_CMD": json.dumps([sys.executable, str(self.tmp / "fake_backup.py"),
                                              str(self.backup_dir), str(self.live_db)]),
            "EKRANIS_RESTORE_CMD": json.dumps([sys.executable, str(self.tmp / "fake_restore.py"), str(self.live_db)]),
            "EKRANIS_REMOTE_FILE": str(self.tmp / "etc" / "ekranis-backup-remote"),
            "EKRANIS_SSH_KEY": str(self.tmp / "ssh" / "ekranis-backup"),
            "EKRANIS_SMB_CRED": str(self.tmp / "nas.cred"),
            "EKRANIS_KEYGEN_CMD": json.dumps([sys.executable, str(self.tmp / "fake_keygen.py")]),
        }
        (self.tmp / "fake_keygen.py").write_text(
            "import sys\nfrom pathlib import Path\nk = Path(sys.argv[sys.argv.index('-f') + 1])\n"
            "k.write_text('PRYWATNY')\nPath(str(k) + '.pub').write_text('ssh-ed25519 AAAATEST ekranis-backup')\n",
            encoding="utf-8")
        self.old_env = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)

    def tearDown(self):
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def request(self, **data):
        req = self.control / "requests"
        req.mkdir(parents=True, exist_ok=True)
        (req / f"{len(list(req.iterdir())):04d}.json").write_text(json.dumps(data), encoding="utf-8")
        bc.main([])
        return json.loads((self.control / "history.json").read_text(encoding="utf-8"))[0]

    def state(self):
        return json.loads((self.control / "state.json").read_text(encoding="utf-8"))

    def test_backup_restore_with_safety_copy(self):
        first = self.request(action="backup", user="admin")
        self.assertTrue(first["ok"], first)
        backups = self.state()["backups"]
        self.assertEqual([(b["label"], b["user"]) for b in backups], [("ręczna", "admin")])
        target = backups[0]["file"]

        self.live_db.write_text("stan-2-po-błędnej-zmianie")
        result = self.request(action="restore", file=target, user="admin")
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.live_db.read_text(), "stan-1")
        labels = [b["label"] for b in self.state()["backups"]]
        self.assertIn(f"przed odtworzeniem {target}", labels)  # cofnięcie możliwe
        self.assertEqual(len(labels), 2)
        status = json.loads((self.control / "status.json").read_text(encoding="utf-8"))
        self.assertIsNone(status["running"])

    def test_rejects_bad_requests(self):
        self.request(action="backup", user="admin")
        for bad in ({"action": "rm -rf /"}, {"action": "restore", "file": "../../etc/shadow"},
                    {"action": "restore", "file": "ekranis-20990101-0000.dump"}, {"action": "delete", "file": "x;y"}):
            result = self.request(user="admin", **bad)
            self.assertFalse(result["ok"], bad)
        (self.control / "requests" / "zly.json").write_text("{to nie json", encoding="utf-8")
        bc.main([])
        self.assertFalse(json.loads((self.control / "history.json").read_text(encoding="utf-8"))[0]["ok"])

    def test_delete_keeps_last_backup(self):
        self.request(action="backup", user="admin")
        only = self.state()["backups"][0]["file"]
        self.assertFalse(self.request(action="delete", file=only, user="admin")["ok"])
        self.request(action="backup", user="admin")
        result = self.request(action="delete", file=only, user="admin")
        self.assertTrue(result["ok"], result)
        self.assertNotIn(only, [b["file"] for b in self.state()["backups"]])
        self.assertFalse((self.backup_dir / "config" / f"config-{only[8:-5]}.tar.gz").exists())

    def test_remote_failure_still_counts_as_backup(self):
        """Kod 2 (NAS niedostępny): kopia lokalna jest, więc przywracanie nadal działa."""
        script = (self.tmp / "fake_backup.py").read_text(encoding="utf-8") + "\nsys.exit(2)\n"
        (self.tmp / "fake_backup.py").write_text(script, encoding="utf-8")
        first = self.request(action="backup", user="admin")
        self.assertTrue(first["ok"], first)
        self.assertIn("wysyłka poza serwer nieudana", "\n".join(first["log"]))
        target = self.state()["backups"][0]["file"]
        self.assertTrue(self.request(action="restore", file=target, user="admin")["ok"])

    def test_refresh_reports_remote_status(self):
        (self.backup_dir / "db").mkdir(parents=True)
        (self.backup_dir / ".remote-status.json").write_text(
            '{"time": "2026-11-24T02:31:00+01:00", "ok": false, "message": "zasób nie jest zamontowany"}',
            encoding="utf-8")
        bc.main(["--refresh"])
        self.assertEqual(self.state()["remote_last"]["message"], "zasób nie jest zamontowany")

    SMB = {"mode": "smb", "smb_share": "//nas.firma.local/kopie", "smb_subdir": "ekranis/serwer1",
           "smb_user": "backup", "smb_domain": "", "smb_port": "445", "smb_vers": "3.0", "smb_password": "Tajne!#$ 123"}

    def test_configure_smb_keeps_password_out_of_panel(self):
        result = self.request(action="configure_remote", user="admin", remote=self.SMB)
        self.assertTrue(result["ok"], result)
        remote_file = (self.tmp / "etc" / "ekranis-backup-remote").read_text(encoding="utf-8")
        self.assertIn("REMOTE_MODE='smb'", remote_file)
        self.assertIn("REMOTE_SMB_SHARE='//nas.firma.local/kopie'", remote_file)
        self.assertNotIn("Tajne", remote_file)
        cred = (self.tmp / "nas.cred").read_text(encoding="utf-8")
        self.assertEqual(cred, "username=backup\npassword=Tajne!#$ 123\n")
        if os.name == "posix":
            self.assertEqual(os.stat(self.tmp / "nas.cred").st_mode & 0o777, 0o600)
        for name in ("state.json", "history.json", "status.json"):
            self.assertNotIn("Tajne", (self.control / name).read_text(encoding="utf-8"), name)
        state = self.state()
        self.assertEqual((state["remote"]["mode"], state["remote"]["has_password"], state["remote_target"]),
                         ("smb", True, True))
        # zapis bez hasła zostawia poprzednie
        again = dict(self.SMB, smb_password="", smb_user="backup2")
        self.assertTrue(self.request(action="configure_remote", user="admin", remote=again)["ok"])
        self.assertIn("password=Tajne!#$ 123", (self.tmp / "nas.cred").read_text(encoding="utf-8"))

    def test_configure_ssh_generates_key_and_shows_public_part(self):
        ssh = {"mode": "ssh", "ssh_host": "192.168.50.20", "ssh_port": "2222", "ssh_user": "backup",
               "ssh_path": "/volume1/ekranis"}
        self.assertTrue(self.request(action="configure_remote", user="admin", remote=ssh)["ok"])
        remote = self.state()["remote"]
        self.assertEqual((remote["mode"], remote["ssh_port"], remote["public_key"]),
                         ("ssh", "2222", "ssh-ed25519 AAAATEST ekranis-backup"))
        self.assertNotIn("PRYWATNY", (self.control / "state.json").read_text(encoding="utf-8"))
        off = self.request(action="configure_remote", user="admin", remote={"mode": "off"})
        self.assertTrue(off["ok"])
        self.assertFalse(self.state()["remote_target"])

    def test_configure_rejects_injection(self):
        bad_values = [
            dict(self.SMB, smb_share="//nas/kopie'; rm -rf / #"),
            dict(self.SMB, smb_subdir="../../etc"),
            dict(self.SMB, smb_port="70000"),
            dict(self.SMB, smb_password="a\nusername=root"),
            {"mode": "ssh", "ssh_host": "nas", "ssh_user": "backup", "ssh_path": "/a/../../root"},
            {"mode": "ssh", "ssh_host": "nas$(reboot)", "ssh_user": "backup", "ssh_path": "/kopie"},
            {"mode": "nfs"},
        ]
        for bad in bad_values:
            result = self.request(action="configure_remote", user="admin", remote=bad)
            self.assertFalse(result["ok"], bad)
        self.assertFalse((self.tmp / "etc" / "ekranis-backup-remote").exists())

    def test_test_remote_action(self):
        result = self.request(action="test_remote", user="admin")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["message"], "połączenie OK, zapis działa")
        self.assertEqual(self.state()["remote_test"]["message"], "połączenie OK, zapis działa")

    def test_refresh_lists_timer_backups_as_automatic(self):
        (self.backup_dir / "db").mkdir(parents=True)
        (self.backup_dir / "db" / "ekranis-20261124-1210.dump").write_text("stara kopia (format HHMM)")
        bc.main(["--refresh"])
        state = self.state()
        self.assertEqual([(b["file"], b["label"]) for b in state["backups"]],
                         [("ekranis-20261124-1210.dump", "automatyczna")])
        self.assertIsNotNone(state["last_backup"])


if __name__ == "__main__":
    unittest.main()

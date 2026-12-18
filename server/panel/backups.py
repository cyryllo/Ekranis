# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Kopie zapasowe w panelu: odczyt stanu z hosta i zapis zleceń.

Panel nie wykonuje kopii sam. Zapisuje zlecenie do <EKRANIS_BACKUP_CONTROL_DIR>/requests/, a usługa
ekranis-backup-control na hoście (deploy/host/backup_control.py) je wykonuje i zapisuje state.json,
status.json i history.json, które tu tylko czytamy. Kopie z hasłami i kluczem CA nie trafiają do kontenera.
"""

import json
import os
import re
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext as _

from panel.host_messages import translate as host_text

DUMP_RE = re.compile(r"^ekranis-\d{8}-\d{4}(?:\d{2})?\.dump$")
ACTIONS = {"backup", "restore", "delete", "configure_remote", "test_remote"}
FILE_ACTIONS = {"restore", "delete"}
STALE_AFTER = timedelta(hours=36)  # kopia codzienna + zapas


class BackupError(Exception):
    pass


def control_dir() -> Path:
    return Path(settings.EKRANIS_BACKUP_CONTROL_DIR)


def _read(name, default):
    try:
        return json.loads((control_dir() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _when(value):
    dt = parse_datetime(value) if isinstance(value, str) else None
    return timezone.localtime(dt) if dt else None


def _label(label):
    """Rodzaj kopii zapisuje host po polsku; znane etykiety tłumaczymy, resztę pokazujemy bez zmian."""
    restore_prefix = "przed odtworzeniem "
    if label == "automatyczna":
        return _("automatyczna")
    if label == "ręczna":
        return _("ręczna")
    if label.startswith(restore_prefix):
        return _("przed odtworzeniem %(file)s") % {"file": label[len(restore_prefix):]}
    return label


def pending_requests():
    folder = control_dir() / "requests"
    return sorted(folder.glob("*.json")) if folder.exists() else []


def overview():
    """Wszystko, czego potrzebuje strona: stan, trwająca operacja, historia, ostrzeżenia."""
    state = _read("state.json", None)
    status = _read("status.json", {})
    history = _read("history.json", [])
    for entry in history:
        entry["started_at"], entry["finished_at"] = _when(entry.get("started")), _when(entry.get("finished"))
        entry["message"] = host_text(entry.get("message"))
        entry["log"] = [host_text(str(line)) for line in entry.get("log") or []]
        entry["log_text"] = "\n".join(entry["log"])
    data = {"installed": state is not None, "state": state or {}, "running": status.get("running"),
            "pending": len(pending_requests()), "history": history[:15], "backups": [], "warnings": []}
    if not state:
        return data
    for b in state.get("backups", []):
        b["created_at"] = _when(b.get("created"))
        b["label"] = _label(b.get("label") or "")
        data["backups"].append(b)
    last = _when(state.get("last_backup"))
    data["last_backup_at"] = last
    if last is None:
        data["warnings"].append(_("Nie ma jeszcze żadnej kopii zapasowej."))
    elif timezone.now() - last > STALE_AFTER:
        data["warnings"].append(_("Ostatnia kopia ma ponad %(hours)s godziny. "
                                  "Sprawdź usługę ekranis-backup na serwerze.")
                                % {"hours": int(STALE_AFTER.total_seconds() // 3600)})
    data["remote_cfg"] = state.get("remote") or {}
    data["remote_test"] = state.get("remote_test") or {}
    if data["remote_test"].get("message"):
        data["remote_test"]["message"] = host_text(data["remote_test"]["message"])
    data["remote_test_at"] = _when(data["remote_test"].get("time"))
    remote = state.get("remote_last") or {}
    if remote.get("message"):
        remote["message"] = host_text(remote["message"])
    data["remote_at"] = _when(remote.get("time"))
    if not state.get("remote_target"):
        data["warnings"].append(_("Kopie leżą tylko na tym serwerze. Na wypadek awarii dysku ustaw kopię poza "
                                  "serwerem (NAS) poniżej."))
    elif remote and not remote.get("ok"):
        data["warnings"].append(_("Ostatnia wysyłka kopii poza serwer nie udała się: %(error)s.")
                                % {"error": remote.get("message", "")})
    elif data["remote_at"] is None or timezone.now() - data["remote_at"] > STALE_AFTER:
        data["warnings"].append(_("Kopia poza serwerem nie była wysyłana od ponad 36 godzin."))
    if data["running"]:
        data["running"]["started_at"] = _when(data["running"].get("started"))
    return data


def busy():
    status = _read("status.json", {})
    return bool(status.get("running")) or bool(pending_requests())


def submit(action, user, file="", remote=None):
    """Zapisuje zlecenie dla hosta. Zwraca identyfikator zlecenia."""
    if action not in ACTIONS:
        raise BackupError(_("Nieznana operacja."))
    if action in FILE_ACTIONS and not DUMP_RE.match(file or ""):
        raise BackupError(_("Nieprawidłowa nazwa kopii."))
    if action in FILE_ACTIONS and file not in {b["file"] for b in _read("state.json", {}).get("backups", [])}:
        raise BackupError(_("Nie ma takiej kopii."))
    if busy():
        raise BackupError(_("Trwa inna operacja na kopiach. Poczekaj, aż się skończy."))
    folder = control_dir() / "requests"
    folder.mkdir(parents=True, exist_ok=True)
    request_id = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}"
    payload = {"action": action, "file": file if action in FILE_ACTIONS else "", "user": user}
    if action == "configure_remote":
        payload["remote"] = remote or {}
    # mkstemp: plik 0600 (zlecenie konfiguracji SMB zawiera hasło; host usuwa je zaraz po odczycie)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".", suffix=".tmp")  # *.tmp nie jest zleceniem
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    os.replace(tmp, folder / f"{request_id}.json")
    return request_id

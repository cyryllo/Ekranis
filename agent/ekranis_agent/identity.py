# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Tożsamość urządzenia: rejestracja z pliku ekranis-enroll.json."""

import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, i18n, sysinfo
from .client import ApiClient
from .i18n import _

log = logging.getLogger(__name__)


def write_private_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def load_identity(cfg):
    path = Path(cfg["identity_file"])
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("server") and data.get("device_secret"):
        return data
    return None


def forget_identity(cfg):
    Path(cfg["identity_file"]).unlink(missing_ok=True)


def find_enroll_file(cfg):
    for candidate in cfg.get("enroll_files", []):
        path = Path(candidate)
        if path.is_file():
            return path
    return None


def ensure_identity(cfg):
    """Zwraca tożsamość; rejestruje urządzenie, jeśli jest plik enroll. Może rzucić ApiError/OSError."""
    identity = load_identity(cfg)
    if identity:
        return identity
    enroll_path = find_enroll_file(cfg)
    if enroll_path is None:
        return None

    data = json.loads(enroll_path.read_text(encoding="utf-8"))
    if data.get("ca_pem"):
        ca_path = Path(cfg["ca_file"])
        ca_path.parent.mkdir(parents=True, exist_ok=True)
        ca_path.write_text(data["ca_pem"], encoding="utf-8")

    server = data["server"].rstrip("/")
    client = ApiClient(server, ca_file=cfg["ca_file"], timeout=cfg["http_timeout"])
    facts = sysinfo.device_facts(server)
    log.info(_("Rejestruję urządzenie (serial %s) na %s"), facts["serial"], server)
    response = client.post_json("/api/v1/enroll", {"token": data["enroll_token"], "agent_version": __version__, **facts})

    i18n.server_language(response.get("language"))
    identity = {
        "server": server,
        "device_id": response["device_id"],
        "device_secret": response["device_secret"],
        "name": response.get("name", ""),
        "enrolled_at": datetime.now(timezone.utc).isoformat(),
    }
    write_private_json(cfg["identity_file"], identity)
    try:
        enroll_path.unlink()
    except OSError:
        log.warning(_("Nie mogę usunąć %s; token i tak jest już zużyty."), enroll_path)
    log.info(_("Zarejestrowano jako „%s” (status: %s)"), identity["name"], response.get("status"))
    return identity

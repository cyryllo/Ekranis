# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Zawartość pliku ekranis-enroll.json dla nowego urządzenia."""

import re
from pathlib import Path

from django.conf import settings


def build_enroll_payload(token, plain):
    payload = {
        "server": settings.EKRANIS_PUBLIC_URL,
        "enroll_token": plain,
        "suggested_name": token.suggested_name,
        "group": str(token.group) if token.group else "",
        "expires": token.expires_at.isoformat(),
    }
    if settings.EKRANIS_CA_PEM_FILE:
        payload["ca_pem"] = Path(settings.EKRANIS_CA_PEM_FILE).read_text(encoding="utf-8")
    return payload


def enroll_filename(name):
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", name or "").strip("-") or "device"
    return f"ekranis-enroll-{safe}.json"

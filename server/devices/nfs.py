# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Plik eksportów NFS dla zaakceptowanych urządzeń.

Serwer (w kontenerze) tylko zapisuje plik. Na hoście jednostka
ekranis-exports.path wykrywa zmianę i uruchamia apply-exports.sh, który
sprawdza format, kopiuje plik do /etc/exports.d/ i wykonuje `exportfs -ra`.
"""

import ipaddress
import logging
import os
import tempfile

from django.conf import settings

log = logging.getLogger(__name__)

HEADER = "# Plik generowany automatycznie przez serwer ekranis. Nie edytuj ręcznie.\n"


def render_exports(ips) -> str:
    valid = sorted({str(ipaddress.ip_address(ip)) for ip in ips if ip})
    if not valid:
        return HEADER
    opts = settings.EKRANIS_NFS_EXPORT_OPTIONS
    clients = " ".join(f"{ip}({opts})" for ip in valid)
    return f"{HEADER}{settings.EKRANIS_NFS_EXPORT_PATH} {clients}\n"


def sync_nfs_exports() -> bool:
    """Przepisuje plik eksportów, jeśli lista IP się zmieniła. Zwraca True przy zmianie."""
    if not settings.EKRANIS_NFS_ENABLED:
        return False
    from .models import Device

    ips = Device.objects.filter(status=Device.Status.ACTIVE).exclude(last_ip=None).values_list("last_ip", flat=True)
    content = render_exports(ips)
    path = settings.EKRANIS_NFS_EXPORTS_FILE
    try:
        if path.exists() and path.read_text(encoding="utf-8") == content:
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".exports-")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except OSError:
        log.exception("Nie udało się zapisać pliku eksportów NFS: %s", path)
        return False
    log.info("Zaktualizowano eksporty NFS (%s)", path)
    return True

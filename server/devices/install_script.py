# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Skrypt instalacyjny ekranu pobierany z panelu: jeden plik zamiast pliku rejestracyjnego i paczki .deb.

W środku: plik rejestracyjny (base64), install-screen.sh i apt-repo.py z kodu agenta. Na ekranie:
`sudo bash ekranis-install-<nazwa>.sh [--no-wifi] [--replace-legacy] [--user admin]` dopisuje repozytorium APT
serwera i instaluje agenta przez apt. Zawiera jednorazowy token, tak jak plik rejestracyjny.
"""

import base64
import json
import re
import shlex
from pathlib import Path

from django.conf import settings
from django.utils import timezone

MARK = "EKRANIS_PLIK_KONIEC"


class InstallScriptError(Exception):
    pass


def _agent_file(name):
    path = Path(settings.EKRANIS_AGENT_INSTALL_DIR) / name
    if not path.is_file():
        raise InstallScriptError(f"brak {name} w {settings.EKRANIS_AGENT_INSTALL_DIR}")
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if f"\n{MARK}\n" in f"\n{text}\n":
        raise InstallScriptError(f"{name} zawiera znacznik {MARK}")
    return text.rstrip("\n") + "\n"


def install_script_filename(name):
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", name or "").strip("-") or "device"
    return f"ekranis-install-{safe}.sh"


def build_install_script(payload, nfs_source=""):
    """Treść skryptu dla jednego urządzenia (payload jak w pliku rejestracyjnym)."""
    enroll = base64.encodebytes(json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")).decode("ascii")
    name = payload.get("suggested_name") or "ekran"
    nfs_arg = f" --nfs {shlex.quote(nfs_source)}" if nfs_source else ""
    return f"""#!/usr/bin/env bash
# Instalacja ekranu „{name}” w {settings.EKRANIS_PRODUCT_NAME} (serwer {payload.get("server", "")}).
# Wygenerowano {timezone.localtime():%Y-%m-%d %H:%M}; działa raz, do {payload.get("expires", "")[:16].replace("T", " ")}.
#
#   sudo bash {install_script_filename(name)} [--no-wifi] [--replace-legacy] [--user admin]
#
#   --no-wifi         odłącza Wi-Fi i usuwa zapisane sieci (ekran działa po kablu)
#   --replace-legacy  wyłącza dotychczasowy skrypt prezentacji na tym urządzeniu
#
# Dopisuje repozytorium agenta z serwera i instaluje agenta przez apt (z mpv, nfs-common, v4l-utils).
# Zawiera jednorazowy token rejestracyjny: nie udostępniaj pliku i usuń go po instalacji.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || {{ echo "Uruchom jako root: sudo bash $0" >&2; exit 1; }}
command -v python3 >/dev/null || {{ echo "Brak python3 (sudo apt install python3)." >&2; exit 1; }}
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
base64 -d > "$WORK/ekranis-enroll.json" <<'{MARK}'
{enroll}{MARK}
cat > "$WORK/apt-repo.py" <<'{MARK}'
{_agent_file("apt-repo.py")}{MARK}
cat > "$WORK/install-screen.sh" <<'{MARK}'
{_agent_file("install-screen.sh")}{MARK}
bash "$WORK/install-screen.sh" --apt-repo "$WORK/apt-repo.py" --enroll-file "$WORK/ekranis-enroll.json"{nfs_arg} "$@"
"""

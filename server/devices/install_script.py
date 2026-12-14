# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Skrypt instalacyjny ekranu pobierany z panelu: jeden plik zamiast pliku rejestracyjnego i paczki .deb.

W środku: plik rejestracyjny (base64), install-screen.sh i apt-repo.py z kodu agenta. Na ekranie:
`sudo bash ekranis-install-<nazwa>.sh [--no-wifi] [--replace-legacy] [--user admin]` dopisuje repozytorium APT
serwera i instaluje agenta przez apt. Zawiera jednorazowy token, tak jak plik rejestracyjny.

Komunikaty skryptu (i skryptów agenta, które uruchamia) są w języku serwera (EKRANIS_LANG ustawiane domyślnie na
settings.LANGUAGE_CODE); użytkownik może go zmienić: `sudo EKRANIS_LANG=pl bash ekranis-install-<nazwa>.sh`.
"""

import base64
import json
import re
import shlex
from pathlib import Path

from django.conf import settings
from django.utils import timezone, translation
from django.utils.translation import gettext as _

MARK = "EKRANIS_PLIK_KONIEC"


class InstallScriptError(Exception):
    pass


def _agent_file(name):
    path = Path(settings.EKRANIS_AGENT_INSTALL_DIR) / name
    if not path.is_file():
        raise InstallScriptError(_("brak %(name)s w %(dir)s") % {
            "name": name, "dir": settings.EKRANIS_AGENT_INSTALL_DIR})
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if f"\n{MARK}\n" in f"\n{text}\n":
        raise InstallScriptError(_("%(name)s zawiera znacznik %(mark)s") % {"name": name, "mark": MARK})
    return text.rstrip("\n") + "\n"


def install_script_filename(name):
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", name or "").strip("-") or "device"
    return f"ekranis-install-{safe}.sh"


def _header(name, payload):
    """Komentarz na początku skryptu, w języku serwera (tym samym, co domyślne EKRANIS_LANG)."""
    filename = install_script_filename(name)
    with translation.override(settings.LANGUAGE_CODE):
        lines = [
            _("Instalacja ekranu „%(name)s” w %(product)s (serwer %(server)s).") % {
                "name": name, "product": settings.EKRANIS_PRODUCT_NAME, "server": payload.get("server", "")},
            _("Wygenerowano %(date)s; działa raz, do %(expires)s.") % {
                "date": f"{timezone.localtime():%Y-%m-%d %H:%M}",
                "expires": payload.get("expires", "")[:16].replace("T", " ")},
            "",
            f"  sudo bash {filename} [--no-wifi] [--replace-legacy] [--user admin]",
            "",
            "  --no-wifi         " + _("odłącza Wi-Fi i usuwa zapisane sieci (ekran działa po kablu)"),
            "  --replace-legacy  " + _("wyłącza dotychczasowy skrypt prezentacji na tym urządzeniu"),
            "",
            _("Dopisuje repozytorium agenta z serwera i instaluje agenta przez apt (z mpv, nfs-common, v4l-utils)."),
            _("Zawiera jednorazowy token rejestracyjny: nie udostępniaj pliku i usuń go po instalacji."),
            _("Język komunikatów: EKRANIS_LANG (pl albo en, domyślnie %(language)s), np. "
              "sudo EKRANIS_LANG=%(example)s bash %(file)s") % {
                "language": settings.LANGUAGE_CODE, "example": "en" if settings.LANGUAGE_CODE == "pl" else "pl",
                "file": filename},
        ]
    return "\n".join(f"# {line}".rstrip() for line in lines)


def build_install_script(payload, nfs_source=""):
    """Treść skryptu dla jednego urządzenia (payload jak w pliku rejestracyjnym)."""
    enroll = base64.encodebytes(json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")).decode("ascii")
    name = payload.get("suggested_name") or "ekran"
    nfs_arg = f" --nfs {shlex.quote(nfs_source)}" if nfs_source else ""
    return f"""#!/usr/bin/env bash
{_header(name, payload)}
set -euo pipefail
# Język komunikatów (pl/en): domyślnie język serwera; skrypty agenta dostają go w zmiennej EKRANIS_LANG.
export EKRANIS_LANG="${{EKRANIS_LANG:-{settings.LANGUAGE_CODE}}}"
msg() {{ case "$EKRANIS_LANG" in pl*) printf '%s\\n' "$1" ;; *) printf '%s\\n' "$2" ;; esac; }}
[ "$(id -u)" -eq 0 ] || {{ msg "Uruchom jako root: sudo bash $0" "Run as root: sudo bash $0" >&2; exit 1; }}
command -v python3 >/dev/null \\
    || {{ msg "Brak python3 (sudo apt install python3)." "python3 is missing (sudo apt install python3)." >&2; exit 1; }}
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

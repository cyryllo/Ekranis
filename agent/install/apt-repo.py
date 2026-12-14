#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Repozytorium APT agenta na serwerze Ekranis: po nim ekran aktualizuje się przez `apt update && apt upgrade`.

    sudo python3 apt-repo.py            # dopisuje źródło (uruchamia je setup.sh przy każdej instalacji)
    sudo python3 apt-repo.py --remove   # usuwa źródło, klucz i ustawienia CA (odinstalowanie)

Adres serwera i jego CA bierze z tożsamości urządzenia (/etc/ekranis/device.json, ca.pem) albo z pliku
rejestracyjnego. Klucz podpisu repozytorium pobiera z serwera po HTTPS sprawdzanym tym CA. CA trafia do apt tylko
dla tego jednego serwera (Acquire::https::<host>::CAInfo), bez zmian w systemowym magazynie certyfikatów.
Gdy serwer nie ma repozytorium (starsza wersja) albo jest nieosiągalny, nic nie zmienia i kończy się sukcesem.
Tylko biblioteka standardowa Pythona.
"""

import json
import os
import ssl
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

SOURCES = Path("/etc/apt/sources.list.d/ekranis.sources")
KEYRING = Path("/usr/share/keyrings/ekranis-archive-keyring.gpg")
CA_FILE = Path("/etc/apt/ekranis-ca.crt")
APT_CONF = Path("/etc/apt/apt.conf.d/60ekranis")
IDENTITY = Path("/etc/ekranis/device.json")
IDENTITY_CA = Path("/etc/ekranis/ca.pem")
ENROLL_FILES = [Path("/etc/ekranis/ekranis-enroll.json"), Path("/boot/firmware/ekranis-enroll.json"),
                Path("/boot/ekranis-enroll.json")]


def write(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".ekranis-")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def server_and_ca():
    """(adres serwera, CA w PEM albo None) z tożsamości urządzenia, a gdy jej nie ma: z pliku rejestracyjnego."""
    if IDENTITY.is_file():
        server = json.loads(IDENTITY.read_text(encoding="utf-8")).get("server")
        if server:
            return server, IDENTITY_CA.read_text(encoding="utf-8") if IDENTITY_CA.is_file() else None
    for path in ENROLL_FILES:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("server"):
                return data["server"], data.get("ca_pem") or None
    return None, None


def remove():
    for path in (SOURCES, KEYRING, CA_FILE, APT_CONF):
        path.unlink(missing_ok=True)
    print("Repozytorium Ekranis usunięte z apt.")


def main(argv):
    if "--remove" in argv:
        remove()
        return 0
    server, ca_pem = server_and_ca()
    if not server:
        print("Repozytorium Ekranis: brak adresu serwera (urządzenie niezarejestrowane, brak pliku rejestracyjnego).")
        return 0
    server = server.rstrip("/")
    context = ssl.create_default_context(cadata=ca_pem) if ca_pem else ssl.create_default_context()
    try:
        with urllib.request.urlopen(f"{server}/apt/ekranis-archive-keyring.gpg", timeout=30, context=context) as resp:
            keyring = resp.read()
    except urllib.error.HTTPError as exc:
        print(f"Repozytorium Ekranis: serwer go nie udostępnia ({exc.code}); aktualizacje paczką .deb.")
        return 0
    except OSError as exc:
        print(f"Repozytorium Ekranis: serwer nieosiągalny ({exc}); spróbuję przy następnej instalacji.")
        return 0
    if not keyring:
        print("Repozytorium Ekranis: pusty klucz na serwerze, pomijam.")
        return 0
    write(KEYRING, keyring)
    host = urlparse(server).hostname
    if ca_pem:
        write(CA_FILE, ca_pem)
        write(APT_CONF, f'// Ekranis: CA serwera tylko dla jego repozytorium.\nAcquire::https::{host}::CAInfo "{CA_FILE}";\n')
    else:
        APT_CONF.unlink(missing_ok=True)
        CA_FILE.unlink(missing_ok=True)
    write(SOURCES, f"# Ekranis: aktualizacje agenta ekranu z serwera {host}\nTypes: deb\nURIs: {server}/apt/\n"
                   f"Suites: ./\nSigned-By: {KEYRING}\n")
    print(f"Repozytorium Ekranis: {server}/apt/ (aktualizacja: sudo apt update && sudo apt upgrade)")
    return 0


if __name__ == "__main__":
    if os.geteuid() != 0:
        print("Uruchom jako root (sudo).", file=sys.stderr)
        sys.exit(1)
    sys.exit(main(sys.argv[1:]))

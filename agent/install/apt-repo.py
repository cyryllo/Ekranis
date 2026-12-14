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
Tylko biblioteka standardowa Pythona. Komunikaty po polsku albo po angielsku: EKRANIS_LANG (pl/en), a gdy pusta,
LC_ALL / LC_MESSAGES / LANG („pl…” → polski, inaczej angielski), jak w skryptach instalacyjnych.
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
SYSTEM_BUNDLE = Path("/etc/ssl/certs/ca-certificates.crt")
APT_CONF = Path("/etc/apt/apt.conf.d/60ekranis")
IDENTITY = Path("/etc/ekranis/device.json")
IDENTITY_CA = Path("/etc/ekranis/ca.pem")
ENROLL_FILES = [Path("/etc/ekranis/ekranis-enroll.json"), Path("/boot/firmware/ekranis-enroll.json"),
                Path("/boot/ekranis-enroll.json")]


def msg(pl, en):
    """Tekst w języku z EKRANIS_LANG, a gdy pusta: z LC_ALL / LC_MESSAGES / LANG („pl…” → polski)."""
    for name in ("EKRANIS_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(name, "").strip().lower()
        if value:
            return pl if value.startswith("pl") else en
    return en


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
    print(msg("Repozytorium Ekranis usunięte z apt.", "Ekranis repository removed from apt."))


def main(argv):
    if "--remove" in argv:
        remove()
        return 0
    server, ca_pem = server_and_ca()
    if not server:
        print(msg("Repozytorium Ekranis: brak adresu serwera (urządzenie niezarejestrowane, brak pliku rejestracyjnego).",
                  "Ekranis repository: no server address (device not enrolled, no enrollment file)."))
        return 0
    server = server.rstrip("/")
    # Systemowe urzędy i wewnętrzne CA serwera (jak agent): działa z certyfikatem z make-certs.sh i z reverse proxy.
    context = ssl.create_default_context()
    if ca_pem:
        context.load_verify_locations(cadata=ca_pem)
    try:
        with urllib.request.urlopen(f"{server}/apt/ekranis-archive-keyring.gpg", timeout=30, context=context) as resp:
            keyring = resp.read()
    except urllib.error.HTTPError as exc:
        print(msg("Repozytorium Ekranis: serwer go nie udostępnia ({}); aktualizacje paczką .deb.",
                  "Ekranis repository: the server does not provide it ({}); update with a .deb package.").format(exc.code))
        return 0
    except OSError as exc:
        print(msg("Repozytorium Ekranis: serwer nieosiągalny ({}); spróbuję przy następnej instalacji.",
                  "Ekranis repository: server unreachable ({}); will try again at the next installation.").format(exc))
        return 0
    if not keyring:
        print(msg("Repozytorium Ekranis: pusty klucz na serwerze, pomijam.",
                  "Ekranis repository: empty key on the server, skipping."))
        return 0
    write(KEYRING, keyring)
    host = urlparse(server).hostname
    if ca_pem:
        # CAInfo zastępuje systemowe urzędy dla tego serwera, więc plik zawiera oba zestawy (odświeżany przy
        # każdej aktualizacji agenta, update-agent.sh).
        system = SYSTEM_BUNDLE.read_text(encoding="utf-8") if SYSTEM_BUNDLE.is_file() else ""
        write(CA_FILE, (system.rstrip() + "\n" if system else "") + ca_pem)
        write(APT_CONF, f'// Ekranis: urzędy systemowe i CA serwera dla jego repozytorium.\nAcquire::https::{host}::CAInfo "{CA_FILE}";\n')
    else:
        APT_CONF.unlink(missing_ok=True)
        CA_FILE.unlink(missing_ok=True)
    write(SOURCES, f"# Ekranis: aktualizacje agenta ekranu z serwera {host}\nTypes: deb\nURIs: {server}/apt/\n"
                   f"Suites: ./\nSigned-By: {KEYRING}\n")
    print(msg("Repozytorium Ekranis: {}/apt/ (aktualizacja: sudo apt update && sudo apt upgrade)",
              "Ekranis repository: {}/apt/ (to update: sudo apt update && sudo apt upgrade)").format(server))
    return 0


if __name__ == "__main__":
    if os.geteuid() != 0:
        print(msg("Uruchom jako root (sudo).", "Run as root (sudo)."), file=sys.stderr)
        sys.exit(1)
    sys.exit(main(sys.argv[1:]))

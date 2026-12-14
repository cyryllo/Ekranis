#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Aktualizacja agenta Ekranis z repozytorium serwera (polecenie „Aktualizuj agenta” z panelu albo ręcznie).
#
#   sudo /opt/ekranis-agent/install/update-agent.sh
#
# Odświeża tylko źródło Ekranis (inne repozytoria systemu, np. niedostępne z zamkniętej sieci, nie przeszkadzają)
# i aktualizuje wyłącznie paczkę ekranis-agent. Pozostałe pakiety systemu zostają bez zmian.
# Agent uruchamia ten skrypt przez systemd-run (osobna jednostka): aktualizacja restartuje agenta.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Uruchom jako root (sudo)." >&2; exit 1; }
SOURCES=/etc/apt/sources.list.d/ekranis.sources
log() { echo "== $*"; command -v logger >/dev/null && logger -t ekranis-update "$*"; }

if [ ! -f "$SOURCES" ]; then
    log "Brak repozytorium Ekranis, dopisuję"
    python3 /opt/ekranis-agent/install/apt-repo.py
    [ -f "$SOURCES" ] || { log "Serwer nie udostępnia repozytorium agenta: aktualizacja niemożliwa"; exit 1; }
fi

before="$(dpkg-query -W -f='${Version}' ekranis-agent 2>/dev/null || echo brak)"
log "Odświeżenie repozytorium Ekranis (agent $before)"
apt-get update -q -o Dir::Etc::sourcelist="$SOURCES" -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0
log "Aktualizacja paczki ekranis-agent"
DEBIAN_FRONTEND=noninteractive apt-get install -y -q --only-upgrade ekranis-agent
after="$(dpkg-query -W -f='${Version}' ekranis-agent 2>/dev/null || echo brak)"
if [ "$before" = "$after" ]; then
    log "Agent $after jest aktualny"
else
    log "Agent zaktualizowany: $before -> $after"
fi

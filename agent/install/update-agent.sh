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
# Komunikaty po polsku albo po angielsku: EKRANIS_LANG (pl/en), a gdy pusta: LC_ALL, LC_MESSAGES, LANG (pl* → polski).
case "${EKRANIS_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pl*) EKRANIS_LANG=pl ;; *) EKRANIS_LANG=en ;; esac
export EKRANIS_LANG
msg() { if [ "$EKRANIS_LANG" = pl ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }
[ "$(id -u)" -eq 0 ] || { msg "Uruchom jako root (sudo)." "Run as root (sudo)." >&2; exit 1; }
SOURCES=/etc/apt/sources.list.d/ekranis.sources
log() { local text; text="$(msg "$1" "$2")"; echo "== $text"; command -v logger >/dev/null && logger -t ekranis-update "$text"; }

if [ ! -f "$SOURCES" ]; then
    log "Brak repozytorium Ekranis, dopisuję" "Ekranis repository missing, adding it"
    python3 /opt/ekranis-agent/install/apt-repo.py
    [ -f "$SOURCES" ] || { log "Serwer nie udostępnia repozytorium agenta: aktualizacja niemożliwa" \
                                  "The server does not provide the agent repository: cannot update"; exit 1; }
fi

before="$(dpkg-query -W -f='${Version}' ekranis-agent 2>/dev/null || msg brak none)"
log "Odświeżenie repozytorium Ekranis (agent $before)" "Refreshing the Ekranis repository (agent $before)"
apt-get update -q -o Dir::Etc::sourcelist="$SOURCES" -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0
log "Aktualizacja paczki ekranis-agent" "Updating the ekranis-agent package"
DEBIAN_FRONTEND=noninteractive apt-get install -y -q --only-upgrade ekranis-agent
after="$(dpkg-query -W -f='${Version}' ekranis-agent 2>/dev/null || msg brak none)"
if [ "$before" = "$after" ]; then
    log "Agent $after jest aktualny" "Agent $after is up to date"
else
    log "Agent zaktualizowany: $before -> $after" "Agent updated: $before -> $after"
fi

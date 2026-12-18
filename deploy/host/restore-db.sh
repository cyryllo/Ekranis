#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Odtworzenie bazy ekranis z kopii (pg_dump -Fc). Nadpisuje obecną bazę!
#
#   sudo ekranis-restore-db /srv/ekranis-backup/db/ekranis-20261120-0230.dump
#   sudo ekranis-restore-db <plik> --yes        bez pytania o potwierdzenie
set -euo pipefail

DEPLOY_DIR=/opt/ekranis/deploy
[ -f /etc/default/ekranis-backup ] && . /etc/default/ekranis-backup
# Komunikaty po polsku albo po angielsku: EKRANIS_LANG (pl/en), a gdy pusta: EKRANIS_LANGUAGE z deploy/.env,
# potem LC_ALL, LC_MESSAGES, LANG (pl* → polski).
if [ -z "${EKRANIS_LANG:-}" ] && [ -f "$DEPLOY_DIR/.env" ]; then
    EKRANIS_LANG="$(sed -n 's/^EKRANIS_LANGUAGE=//p' "$DEPLOY_DIR/.env" | tail -n 1 | tr -d "\"' \r")"
fi
case "${EKRANIS_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pl*) EKRANIS_LANG=pl ;; *) EKRANIS_LANG=en ;; esac
msg() { if [ "$EKRANIS_LANG" = pl ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }

DUMP="${1:-}"
[ -n "$DUMP" ] && [ -f "$DUMP" ] || { msg "Użycie: $0 <plik.dump> [--yes]" "Usage: $0 <file.dump> [--yes]" >&2; exit 64; }

env_value() { sed -n "s/^$1=//p" "$DEPLOY_DIR/.env" | tail -n 1; }
cd "$DEPLOY_DIR"
PG_USER="$(env_value POSTGRES_USER)"; PG_USER="${PG_USER:-ekranis}"
PG_DB="$(env_value POSTGRES_DB)"; PG_DB="${PG_DB:-ekranis}"

msg "Odtworzę bazę '$PG_DB' z pliku: $DUMP" "Restoring database '$PG_DB' from file: $DUMP"
msg "Obecna zawartość bazy zostanie zastąpiona." "The current content of the database will be replaced."
if [ "${2:-}" != "--yes" ]; then
    # Potwierdzenie słowem w języku komunikatów; TAK działa zawsze (dawne instrukcje).
    read -r -p "$(msg "Wpisz TAK, aby kontynuować: " "Type YES to continue: ")" answer
    case "$answer" in TAK|YES) ;; *) msg "Przerwano." "Aborted."; exit 1 ;; esac
fi

docker compose up -d db
until docker compose exec -T db pg_isready -U "$PG_USER" >/dev/null 2>&1; do sleep 2; done
docker compose exec -T db pg_restore --list < "$DUMP" > /dev/null

msg "== Zatrzymuję aplikację" "== Stopping the application"
docker compose stop app worker beat || true
msg "== Odtwarzam" "== Restoring"
docker compose exec -T db pg_restore -U "$PG_USER" -d "$PG_DB" --clean --if-exists --no-owner < "$DUMP"
msg "== Uruchamiam aplikację (migracje wykonają się przy starcie)" "== Starting the application (migrations run at start)"
docker compose up -d
msg "== Gotowe. Sprawdź panel i: docker compose logs --tail 50 app" "== Done. Check the panel and: docker compose logs --tail 50 app"

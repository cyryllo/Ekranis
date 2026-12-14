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

DUMP="${1:-}"
[ -n "$DUMP" ] && [ -f "$DUMP" ] || { echo "Użycie: $0 <plik.dump> [--yes]" >&2; exit 64; }

env_value() { sed -n "s/^$1=//p" "$DEPLOY_DIR/.env" | tail -n 1; }
cd "$DEPLOY_DIR"
PG_USER="$(env_value POSTGRES_USER)"; PG_USER="${PG_USER:-ekranis}"
PG_DB="$(env_value POSTGRES_DB)"; PG_DB="${PG_DB:-ekranis}"

echo "Odtworzę bazę '$PG_DB' z pliku: $DUMP"
echo "Obecna zawartość bazy zostanie zastąpiona."
if [ "${2:-}" != "--yes" ]; then
    read -r -p "Wpisz TAK, aby kontynuować: " answer
    [ "$answer" = "TAK" ] || { echo "Przerwano."; exit 1; }
fi

docker compose up -d db
until docker compose exec -T db pg_isready -U "$PG_USER" >/dev/null 2>&1; do sleep 2; done
docker compose exec -T db pg_restore --list < "$DUMP" > /dev/null

echo "== Zatrzymuję aplikację"
docker compose stop app worker beat || true
echo "== Odtwarzam"
docker compose exec -T db pg_restore -U "$PG_USER" -d "$PG_DB" --clean --if-exists --no-owner < "$DUMP"
echo "== Uruchamiam aplikację (migracje wykonają się przy starcie)"
docker compose up -d
echo "== Gotowe. Sprawdź panel i: docker compose logs --tail 50 app"

#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Aktualizacja kodu na serwerze z paczki (git archive): pliki usunięte w repozytorium znikają też z serwera,
# a pliki istniejące tylko na serwerze (sekrety, certyfikaty, firmowe CA i czcionki) zostają.
#
#   sudo bash sync-code.sh <paczka.tar.gz> [katalog_docelowy=/opt/ekranis] [--dry-run]
set -euo pipefail
ARCHIVE="$1"; TARGET="${2:-/opt/ekranis}"; DRY="${3:-}"
[ -f "$ARCHIVE" ] || { echo "Brak paczki $ARCHIVE" >&2; exit 64; }
SRC="$(mktemp -d /tmp/ekranis-src.XXXXXX)"
trap 'rm -r "$SRC"' EXIT
tar xzf "$ARCHIVE" -C "$SRC"
args=(-a --delete --itemize-changes
      --exclude '/deploy/.env' --exclude '/deploy/certs/' --exclude '/deploy/ca/' --exclude '/deploy/apt-key/'
      --exclude '/deploy/test-nas/.env' --exclude '/deploy/test-nas/authorized_keys'
      --exclude '/server/extra-ca/*.crt' --exclude '/server/extra-fonts/*.ttf' --exclude '/server/extra-fonts/*.otf'
      --exclude '/deploy/extra-ca/*.crt' --exclude '/deploy/extra-fonts/*.ttf' --exclude '/deploy/extra-fonts/*.otf'
      --exclude '/deploy/extra-fonts/*.TTF' --exclude '/deploy/extra-fonts/*.OTF'
      --exclude '/agent/dist/' --exclude '__pycache__/')
[ "$DRY" = "--dry-run" ] && args+=(--dry-run)
mkdir -p "$TARGET"
rsync "${args[@]}" "$SRC/" "$TARGET/" | grep -E '^\*deleting|^>f\+\+\+' | sed 's/^\*deleting  */   usunięto: /; s/^>f+++++++++ /   nowy: /' || true

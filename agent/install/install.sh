#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Instalacja agenta ekranis z katalogu źródłowego (alternatywa dla paczki .deb).
#
#   sudo ./install/install.sh --enroll-file ~/ekranis-enroll.json \
#        --nfs 10.0.0.10:/srv/ekranis/media --replace-legacy
#
# Opcje przekazywane do setup.sh: --user, --nfs, --replace-legacy, --enroll-file
set -euo pipefail
# Komunikaty po polsku albo po angielsku: EKRANIS_LANG (pl/en), a gdy pusta: LC_ALL, LC_MESSAGES, LANG (pl* → polski).
case "${EKRANIS_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pl*) EKRANIS_LANG=pl ;; *) EKRANIS_LANG=en ;; esac
export EKRANIS_LANG
msg() { if [ "$EKRANIS_LANG" = pl ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }

SRC_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_DIR=/opt/ekranis-agent

[ "$(id -u)" -eq 0 ] || { msg "Uruchom jako root (sudo)." "Run as root (sudo)." >&2; exit 1; }

NEED_NFS=no
for arg in "$@"; do [ "$arg" = "--nfs" ] && NEED_NFS=yes; done

msg "== Pakiety systemowe" "== System packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
PKGS="python3 mpv v4l-utils"
[ "$NEED_NFS" = "yes" ] && PKGS="$PKGS nfs-common"
# shellcheck disable=SC2086
apt-get install -y -qq $PKGS

msg "== Kod agenta -> $APP_DIR" "== Agent code -> $APP_DIR"
rm -rf "$APP_DIR.new"
mkdir -p "$APP_DIR.new"
cp -r "$SRC_DIR/ekranis_agent" "$SRC_DIR/systemd" "$SRC_DIR/install" "$APP_DIR.new/"
find "$APP_DIR.new" -name '__pycache__' -prune -exec rm -rf {} +
rm -rf "$APP_DIR"
mv "$APP_DIR.new" "$APP_DIR"
chmod +x "$APP_DIR/install/"*.sh

exec "$APP_DIR/install/setup.sh" "$@"

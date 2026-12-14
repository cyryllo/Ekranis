#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# "Ekran testowy" na zwykłym Debianie z pulpitem (bez Pi): agent z paczki .deb + mpv na Xvfb.
# Użycie (root): install-test-screen.sh <katalog_agenta> <plik_enroll.json> [<serwer_nfs>:/srv/ekranis/media]
set -euo pipefail
SRC="$1"; ENROLL="$2"; NFS="${3:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
[ "$(id -u)" -eq 0 ] || { echo "Uruchom jako root." >&2; exit 1; }

echo "== Pakiety: mpv, xvfb"
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -qq mpv xvfb >/dev/null

echo "== Użytkownik ekranis"
id ekranis >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/ekranis-home \
    --shell /usr/sbin/nologin ekranis

echo "== Wirtualny ekran i nakładka odtwarzacza"
install -m 0644 "$HERE/ekranis-xvfb.service" /etc/systemd/system/ekranis-xvfb.service
install -d /etc/systemd/system/ekranis-player.service.d
install -m 0644 "$HERE/ekranis-player-xvfb.conf" /etc/systemd/system/ekranis-player.service.d/xvfb.conf
printf 'EKRANIS_USER=ekranis\nEKRANIS_NFS=%s\n' "$NFS" > /etc/default/ekranis-agent
systemctl daemon-reload
systemctl enable --now ekranis-xvfb.service >/dev/null

echo "== Paczka agenta"
bash "$SRC/install/build-deb.sh"
apt-get install -y -qq "$SRC"/dist/ekranis-agent_*_all.deb >/dev/null

echo "== Plik rejestracyjny"
install -m 0600 -o ekranis -g ekranis "$ENROLL" /etc/ekranis/ekranis-enroll.json
systemctl restart ekranis-agent.service
sleep 5
systemctl --no-pager --lines=0 status ekranis-xvfb ekranis-player ekranis-agent | grep -E '●|Active:'
journalctl -u ekranis-agent -n 15 --no-pager

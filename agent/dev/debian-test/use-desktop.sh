#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Powrót do pulpitu KDE na monitorze; odtwarzacz dalej działa, ale na wirtualnym ekranie Xvfb.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Uruchom jako root." >&2; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
install -d /etc/systemd/system/ekranis-player.service.d
install -m 0644 "$HERE/ekranis-player-xvfb.conf" /etc/systemd/system/ekranis-player.service.d/xvfb.conf
install -m 0644 "$HERE/ekranis-xvfb.service" /etc/systemd/system/ekranis-xvfb.service
systemctl daemon-reload
systemctl enable --now ekranis-xvfb.service
systemctl restart ekranis-player.service
systemctl enable --now sddm.service
echo "Pulpit KDE wraca na monitor; odtwarzacz gra na Xvfb (:99)."

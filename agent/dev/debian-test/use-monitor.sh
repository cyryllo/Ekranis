#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Ekran testowy jak na Pi: mpv rysuje bezpośrednio na monitorze (DRM, tty1), bez pulpitu KDE.
# Powrót do pulpitu: use-desktop.sh
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Uruchom jako root." >&2; exit 1; }
systemctl disable --now sddm.service 2>/dev/null || true
rm -f /etc/systemd/system/ekranis-player.service.d/xvfb.conf
systemctl disable --now ekranis-xvfb.service 2>/dev/null || true
systemctl daemon-reload
chvt 1 || true
systemctl restart ekranis-player.service
sleep 4
systemctl --no-pager --lines=0 status ekranis-player | grep -E 'Active:'
journalctl -u ekranis-player --since -10s --no-pager -o cat | tail -15

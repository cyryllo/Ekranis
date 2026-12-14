#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Wycofanie ekranu: wyrejestrowanie z serwera i odinstalowanie agenta Ekranis.
#
#   sudo ekranis-uninstall              # zgłasza serwerowi (ekran znika z panelu) i odinstalowuje
#   sudo ekranis-uninstall --offline    # bez zgłaszania (ekran już usunięty w panelu albo serwera nie ma)
#
# Usuwa: usługi ekranis-agent i ekranis-player, kod (/opt/ekranis-agent), klucz i ustawienia (/etc/ekranis,
# /etc/default/ekranis-agent), pobrane pliki (/var/lib/ekranis), wpis NFS z /etc/fstab, sudoers, ustawienia watchdoga.
# Zostają: mpv, nfs-common i reszta systemu.
#
# Przycisk „Wycofaj ekran” w panelu uruchamia ten skrypt przez agenta (opcja --from-agent, przez systemd-run).
set -uo pipefail

OFFLINE=no
FROM_AGENT=no
for arg in "$@"; do
    case "$arg" in
        --offline) OFFLINE=yes ;;
        --from-agent) FROM_AGENT=yes ;;
        -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
        *) echo "Nieznana opcja: $arg" >&2; exit 64 ;;
    esac
done
[ "$(id -u)" -eq 0 ] || { echo "Uruchom jako root (sudo)." >&2; exit 1; }

# Skrypt leży w paczce, którą zaraz usuniemy: dalej działa jego kopia z /run.
if [ "${EKRANIS_UNINSTALL_COPY:-}" != 1 ]; then
    install -m 0700 "$(readlink -f "$0")" /run/ekranis-uninstall.sh
    EKRANIS_UNINSTALL_COPY=1 exec bash /run/ekranis-uninstall.sh "$@"
fi
trap 'rm -f /run/ekranis-uninstall.sh' EXIT

APP_DIR=/opt/ekranis-agent
log() { echo "== $*"; command -v logger >/dev/null && logger -t ekranis-uninstall "$*"; }

if [ "$FROM_AGENT" = yes ]; then
    sleep 5  # agent musi jeszcze odesłać serwerowi wynik polecenia „Wycofaj ekran”
fi

if [ "$OFFLINE" = no ] && [ -f /etc/ekranis/device.json ] && [ -d "$APP_DIR/ekranis_agent" ]; then
    log "Wyrejestrowanie z serwera"
    if ! (cd "$APP_DIR" && python3 -m ekranis_agent --config /etc/ekranis/agent.json --unregister); then
        if [ "$FROM_AGENT" = yes ]; then
            echo "   Nie udało się; odinstalowuję mimo to (ekran usuń w panelu ręcznie)."
        else
            echo "   Nie udało się. Odinstaluj mimo to z opcją --offline i usuń ekran w panelu ręcznie." >&2
            exit 1
        fi
    fi
fi

log "Zatrzymanie usług"
systemctl disable --now ekranis-agent.service ekranis-player.service 2>/dev/null || true

if dpkg-query -W -f='${Status}' ekranis-agent 2>/dev/null | grep -q "ok installed"; then
    log "Usunięcie paczki ekranis-agent"
    DEBIAN_FRONTEND=noninteractive apt-get purge -y -q ekranis-agent || true
fi

# To samo, co robi postrm paczki; tu także dla instalacji skryptem install.sh (bez paczki).
log "Sprzątanie systemu"
rm -f /etc/systemd/system/ekranis-agent.service /etc/systemd/system/ekranis-player.service
rm -f /etc/sudoers.d/ekranis-agent /etc/systemd/system.conf.d/ekranis-watchdog.conf /usr/sbin/ekranis-uninstall
rm -f /etc/default/ekranis-agent
rm -f /etc/apt/sources.list.d/ekranis.sources /usr/share/keyrings/ekranis-archive-keyring.gpg \
      /etc/apt/ekranis-ca.crt /etc/apt/apt.conf.d/60ekranis   # repozytorium APT agenta (install/apt-repo.py)
rm -rf /etc/ekranis /var/lib/ekranis "$APP_DIR"
if grep -q ' /mnt/ekranis/media ' /etc/fstab; then
    # x-systemd.automount: najpierw zatrzymać jednostki montowania, potem usunąć wpis.
    systemctl stop mnt-ekranis-media.automount mnt-ekranis-media.mount 2>/dev/null || true
    umount -l /mnt/ekranis/media 2>/dev/null || true
    sed -i '\# /mnt/ekranis/media #d' /etc/fstab
    echo "   usunięty wpis NFS z /etc/fstab"
fi
rmdir /mnt/ekranis/media /mnt/ekranis 2>/dev/null || true
systemctl daemon-reload

log "Gotowe: agent Ekranis odinstalowany (mpv i nfs-common zostały)."

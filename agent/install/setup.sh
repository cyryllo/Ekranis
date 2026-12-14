#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Konfiguracja systemu dla agenta ekranis (Armbian / Debian / Raspberry Pi OS).
# Zakłada, że kod jest już w /opt/ekranis-agent (robi to install.sh albo paczka .deb).
# Bezpieczny do wielokrotnego uruchamiania.
#
# Ustawienia: argumenty albo /etc/default/ekranis-agent:
#   EKRANIS_USER=admin
#   EKRANIS_NFS=10.0.0.10:/srv/ekranis/media    (puste = bez NFS, tylko HTTPS)
#   EKRANIS_REPLACE_LEGACY=yes                  (wyłącza prezentacja.service i panel.service)
set -euo pipefail
# Komunikaty po polsku albo po angielsku: EKRANIS_LANG (pl/en), a gdy pusta: LC_ALL, LC_MESSAGES, LANG (pl* → polski).
case "${EKRANIS_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pl*) EKRANIS_LANG=pl ;; *) EKRANIS_LANG=en ;; esac
export EKRANIS_LANG
msg() { if [ "$EKRANIS_LANG" = pl ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }

APP_DIR=/opt/ekranis-agent
DEFAULTS=/etc/default/ekranis-agent
EKRANIS_USER=admin
EKRANIS_NFS=""
EKRANIS_REPLACE_LEGACY=no
ENROLL_FILE=""

[ -f "$DEFAULTS" ] && . "$DEFAULTS"

while [ $# -gt 0 ]; do
    case "$1" in
        --user) EKRANIS_USER="$2"; shift 2 ;;
        --nfs) EKRANIS_NFS="$2"; shift 2 ;;
        --replace-legacy) EKRANIS_REPLACE_LEGACY=yes; shift ;;
        --enroll-file) ENROLL_FILE="$2"; shift 2 ;;
        *) msg "Nieznana opcja: $1" "Unknown option: $1" >&2; exit 64 ;;
    esac
done

[ "$(id -u)" -eq 0 ] || { msg "Uruchom jako root (sudo)." "Run as root (sudo)." >&2; exit 1; }
id "$EKRANIS_USER" >/dev/null 2>&1 || { msg "Brak użytkownika $EKRANIS_USER." "User $EKRANIS_USER does not exist." >&2; exit 1; }
EKRANIS_GROUP="$(id -gn "$EKRANIS_USER")"
USER_HOME="$(getent passwd "$EKRANIS_USER" | cut -d: -f6)"

msg "== Katalogi" "== Directories"
install -d -m 0700 -o "$EKRANIS_USER" -g "$EKRANIS_GROUP" /etc/ekranis
install -d -m 0755 -o "$EKRANIS_USER" -g "$EKRANIS_GROUP" /var/lib/ekranis /var/lib/ekranis/cache
if [ ! -f /etc/ekranis/agent.json ]; then
    echo '{}' > /etc/ekranis/agent.json
    chown "$EKRANIS_USER:$EKRANIS_GROUP" /etc/ekranis/agent.json
fi
if [ -n "$ENROLL_FILE" ]; then
    install -m 0600 -o "$EKRANIS_USER" -g "$EKRANIS_GROUP" "$ENROLL_FILE" /etc/ekranis/ekranis-enroll.json
    msg "   plik enroll skopiowany do /etc/ekranis/ekranis-enroll.json" "   enrollment file copied to /etc/ekranis/ekranis-enroll.json"
fi

msg "== Usługi systemd (użytkownik: $EKRANIS_USER)" "== systemd services (user: $EKRANIS_USER)"
for unit in ekranis-player ekranis-agent; do
    sed -e "s/^User=.*/User=$EKRANIS_USER/" \
        -e "s/^Group=.*/Group=$EKRANIS_GROUP/" \
        -e "s#^Environment=MPV_HOME=.*#Environment=MPV_HOME=$USER_HOME#" \
        "$APP_DIR/systemd/$unit.service" > "/etc/systemd/system/$unit.service"
done

msg "== Uprawnienia: restart, wygaszanie ekranu, wycofanie, aktualizacja (sudoers)" \
    "== Permissions: reboot, display power, retirement, update (sudoers)"
SUDOERS=/etc/sudoers.d/ekranis-agent
# Dwie ostatnie pozycje: „Wycofaj ekran” i „Aktualizuj agenta” z panelu (RETIRE_COMMAND, UPDATE_COMMAND w
# ekranis_agent/main.py; bez znaku „=”, który w sudoers trzeba by poprzedzać ukośnikiem wstecznym).
cat > "$SUDOERS.tmp" <<EOF
$EKRANIS_USER ALL=(root) NOPASSWD: /usr/bin/systemctl reboot, /usr/bin/systemctl restart ekranis-player, $APP_DIR/install/display-power.sh on, $APP_DIR/install/display-power.sh off, /usr/bin/systemd-run --unit ekranis-uninstall --collect $APP_DIR/install/uninstall.sh --from-agent, /usr/bin/systemd-run --unit ekranis-update --collect $APP_DIR/install/update-agent.sh
EOF
chmod 0440 "$SUDOERS.tmp"
if visudo -cf "$SUDOERS.tmp" >/dev/null; then mv "$SUDOERS.tmp" "$SUDOERS"; else rm -f "$SUDOERS.tmp"; msg "   UWAGA: sudoers odrzucony" "   WARNING: sudoers rejected" >&2; fi

ln -sfn "$APP_DIR/install/uninstall.sh" /usr/sbin/ekranis-uninstall   # sudo ekranis-uninstall

if [ -e /dev/watchdog ]; then
    msg "== Sprzętowy watchdog" "== Hardware watchdog"
    mkdir -p /etc/systemd/system.conf.d
    printf '[Manager]\nRuntimeWatchdogSec=15s\n' > /etc/systemd/system.conf.d/ekranis-watchdog.conf
fi

if [ -n "$EKRANIS_NFS" ]; then
    msg "== Montowanie NFS: $EKRANIS_NFS" "== NFS mount: $EKRANIS_NFS"
    mkdir -p /mnt/ekranis/media
    if ! grep -q " /mnt/ekranis/media " /etc/fstab; then
        echo "$EKRANIS_NFS /mnt/ekranis/media nfs ro,soft,timeo=50,retrans=2,_netdev,nofail,x-systemd.automount,x-systemd.idle-timeout=600 0 0" >> /etc/fstab
    fi
fi

msg "== Repozytorium APT agenta na serwerze (aktualizacje: apt update && apt upgrade)" \
    "== Agent APT repository on the server (updates: apt update && apt upgrade)"
python3 "$APP_DIR/install/apt-repo.py" | sed 's/^/   /' \
    || msg "   UWAGA: repozytorium nie zostało dopisane" "   WARNING: the repository was not added" >&2

START_PLAYER=yes
if systemctl is-active --quiet prezentacja.service 2>/dev/null; then
    if [ "$EKRANIS_REPLACE_LEGACY" = "yes" ]; then
        msg "== Wyłączam stare rozwiązanie (prezentacja.service, panel.service)" \
            "== Disabling the legacy solution (prezentacja.service, panel.service)"
        systemctl disable --now prezentacja.service || true
        systemctl disable --now panel.service 2>/dev/null || true
    else
        START_PLAYER=no
        msg "UWAGA: działa prezentacja.service (stare rozwiązanie) i zajmuje ekran." \
            "WARNING: prezentacja.service (legacy solution) is running and occupies the screen."
        msg "       Agent zostanie uruchomiony, odtwarzacz NIE. Aby przełączyć: setup.sh --replace-legacy" \
            "         The agent will be started, the player will NOT. To switch: setup.sh --replace-legacy"
    fi
fi

systemctl daemon-reload
if [ -n "$EKRANIS_NFS" ]; then systemctl restart remote-fs.target || true; fi
if [ "$START_PLAYER" = "yes" ]; then
    systemctl enable ekranis-player.service
    systemctl restart ekranis-player.service
fi
systemctl enable ekranis-agent.service
systemctl restart ekranis-agent.service
msg "== Gotowe. Logi: journalctl -u ekranis-agent -f" "== Done. Logs: journalctl -u ekranis-agent -f"

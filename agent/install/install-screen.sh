#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Przygotowanie ekranu Ekranis na świeżym systemie (Armbian minimal, Debian, Raspberry Pi OS).
#
#   z repozytorium serwera (zwykle przez skrypt instalacyjny pobrany z panelu, ekranis-install-<nazwa>.sh):
#   sudo ./install-screen.sh --enroll-file ./ekranis-enroll.json --nfs 10.0.0.10:/srv/ekranis/media --no-wifi
#   z paczki .deb (np. bez dostępu do serwera w czasie instalacji):
#   sudo ./install-screen.sh --deb ./ekranis-agent_X.Y.Z_all.deb --enroll-file ./ekranis-enroll.json ...
#
# Opcje:
#   --deb PLIK          paczka agenta; bez niej agent instaluje się z repozytorium serwera z pliku rejestracyjnego
#   --apt-repo PLIK     skrypt apt-repo.py (domyślnie obok tego skryptu)
#   --enroll-file PLIK  plik rejestracyjny z panelu (wymagany przy pierwszej instalacji)
#   --nfs SERWER:ŚCIEŻKA  udział z plikami (bez tej opcji pliki płyną tylko po HTTPS)
#   --user NAZWA        konto, na którym działa agent (domyślnie admin)
#   --no-wifi           odłącza Wi-Fi i usuwa zapisane sieci (ekran ma działać po kablu)
#   --replace-legacy    wyłącza stary skrypt prezentacji (prezentacja.service, panel.service)
#
# Instalowane pakiety: ekranis-agent i jego zależności: mpv (z bibliotekami, ok. 400 MB na Armbianie minimal),
# nfs-common, v4l-utils (cec-ctl: HDMI-CEC), python3, sudo. Usuwane pliki konfiguracji Wi-Fi trafiają do /root/ekranis-stare-<data>/.
set -euo pipefail

DEB=""
ENROLL=""
APT_REPO="$(dirname "$(readlink -f "$0")")/apt-repo.py"
NFS=""
EKRANIS_USER=admin
NO_WIFI=no
REPLACE_LEGACY=no

while [ $# -gt 0 ]; do
    case "$1" in
        --deb) DEB="$2"; shift 2 ;;
        --apt-repo) APT_REPO="$2"; shift 2 ;;
        --enroll-file) ENROLL="$2"; shift 2 ;;
        --nfs) NFS="$2"; shift 2 ;;
        --user) EKRANIS_USER="$2"; shift 2 ;;
        --no-wifi) NO_WIFI=yes; shift ;;
        --replace-legacy) REPLACE_LEGACY=yes; shift ;;
        -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
        *) echo "Nieznana opcja: $1" >&2; exit 64 ;;
    esac
done

die() { echo "BŁĄD: $*" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || die "uruchom jako root (sudo)."
if [ -n "$DEB" ]; then
    [ -f "$DEB" ] || die "nie ma paczki $DEB"
    DEB="$(realpath "$DEB")"
else
    [ -f "$APT_REPO" ] || die "brak apt-repo.py ($APT_REPO); podaj --apt-repo albo paczkę --deb"
fi
id "$EKRANIS_USER" >/dev/null 2>&1 || die "brak konta $EKRANIS_USER (utwórz je albo podaj --user)."
if [ -n "$ENROLL" ]; then
    [ -f "$ENROLL" ] || die "nie ma pliku rejestracyjnego $ENROLL"
elif [ ! -f /etc/ekranis/device.json ] && [ ! -f /etc/ekranis/ekranis-enroll.json ]; then
    die "urządzenie nie jest zarejestrowane: podaj --enroll-file"
fi
EKRANIS_GROUP="$(id -gn "$EKRANIS_USER")"
BACKUP="/root/ekranis-stare-$(date +%Y%m%d-%H%M)"

is_wireless() { [ -d "/sys/class/net/$1/wireless" ] || [ -L "/sys/class/net/$1/phy80211" ]; }

if [ "$NO_WIFI" = "yes" ]; then
    echo "== Wi-Fi: odłączenie i usunięcie zapisanych sieci"
    wired_ok=no
    for dev in /sys/class/net/*; do
        name="$(basename "$dev")"
        [ -e "$dev/device" ] || continue   # tylko fizyczne karty (bez lo, mostków, Dockera)
        is_wireless "$name" && continue
        ip -4 -o addr show dev "$name" | grep -q inet && wired_ok=yes
    done
    [ "$wired_ok" = "yes" ] || die "brak adresu na łączu kablowym; wyłączenie Wi-Fi odcięłoby urządzenie od sieci."
    moved=0
    for f in /etc/netplan/*.yaml; do
        [ -f "$f" ] && grep -q '^[[:space:]]*wifis:' "$f" || continue
        install -d -m 700 "$BACKUP"; mv "$f" "$BACKUP/"; moved=$((moved + 1))
    done
    if [ -d /etc/NetworkManager/system-connections ]; then
        for f in /etc/NetworkManager/system-connections/*; do
            [ -f "$f" ] && grep -q '^type=wifi' "$f" || continue
            install -d -m 700 "$BACKUP"; mv "$f" "$BACKUP/"; moved=$((moved + 1))
        done
        command -v nmcli >/dev/null && nmcli connection reload || true
    fi
    if [ "$moved" -gt 0 ] && command -v netplan >/dev/null; then
        netplan generate && netplan apply
    fi
    for dev in /sys/class/net/*; do
        name="$(basename "$dev")"
        is_wireless "$name" || continue
        systemctl stop "netplan-wpa-$name.service" 2>/dev/null || true
        ip link set "$name" down || true
    done
    if [ "$moved" -gt 0 ]; then echo "   usunięte konfiguracje: $moved (kopia: $BACKUP)"; else echo "   brak zapisanych sieci Wi-Fi"; fi
fi

echo "== Ustawienia agenta (/etc/default/ekranis-agent)"
DEFAULTS=/etc/default/ekranis-agent
touch "$DEFAULTS"
set_default() {
    if grep -q "^$1=" "$DEFAULTS"; then sed -i "s#^$1=.*#$1=$2#" "$DEFAULTS"; else echo "$1=$2" >> "$DEFAULTS"; fi
}
set_default EKRANIS_USER "$EKRANIS_USER"
[ -n "$NFS" ] && set_default EKRANIS_NFS "$NFS"          # bez --nfs zostaje dotychczasowy udział
[ "$REPLACE_LEGACY" = "yes" ] && set_default EKRANIS_REPLACE_LEGACY yes
grep -E '^EKRANIS_' "$DEFAULTS" | sed 's/^/   /'
if [ -n "$NFS" ] && grep -q " /mnt/ekranis/media " /etc/fstab && ! grep -q "^$NFS /mnt/ekranis/media " /etc/fstab; then
    sed -i "s#^[^ ]* /mnt/ekranis/media #$NFS /mnt/ekranis/media #" /etc/fstab
    echo "   zmieniony udział NFS w /etc/fstab"
fi

if [ -n "$ENROLL" ]; then
    echo "== Plik rejestracyjny"
    install -d -m 0700 -o "$EKRANIS_USER" -g "$EKRANIS_GROUP" /etc/ekranis
    install -m 0600 -o "$EKRANIS_USER" -g "$EKRANIS_GROUP" "$ENROLL" /etc/ekranis/ekranis-enroll.json
fi

export DEBIAN_FRONTEND=noninteractive
# Zależności podane wprost: Armbian nie instaluje pakietów polecanych, a starsze paczki agenta ich nie wymagały.
if [ -n "$DEB" ]; then
    echo "== Pakiety z paczki $(basename "$DEB"): agent, mpv, nfs-common, v4l-utils"
    apt-get update -qq
    installed="$(dpkg-query -W -f='${Status} ${Version}' ekranis-agent 2>/dev/null || true)"
    REINSTALL=""
    # Ta sama wersja: bez --reinstall apt nic nie robi i zostają stare pliki (np. poprawka bez podbicia numeru).
    case "$installed" in *"ok installed $(dpkg-deb -f "$DEB" Version)") REINSTALL="--reinstall" ;; esac
    apt-get install -y -q $REINSTALL "$DEB" nfs-common v4l-utils
else
    echo "== Repozytorium agenta na serwerze"
    python3 "$APT_REPO" | sed 's/^/   /'
    [ -f /etc/apt/sources.list.d/ekranis.sources ] \
        || die "serwer nie udostępnia repozytorium agenta (starsza wersja albo brak połączenia); użyj --deb"
    echo "== Pakiety z repozytorium: agent, mpv, nfs-common, v4l-utils"
    apt-get update -qq
    apt-get install -y -q ekranis-agent nfs-common v4l-utils
fi
echo
echo "== Stan usług"
systemctl is-active ekranis-agent ekranis-player || true
echo
echo "Gotowe. Zaakceptuj urządzenie w panelu (Urządzenia). Logi: journalctl -u ekranis-agent -f"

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
# Komunikaty po polsku albo po angielsku: EKRANIS_LANG (pl/en), a gdy pusta: LC_ALL, LC_MESSAGES, LANG (pl* → polski).
case "${EKRANIS_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pl*) EKRANIS_LANG=pl ;; *) EKRANIS_LANG=en ;; esac
export EKRANIS_LANG
msg() { if [ "$EKRANIS_LANG" = pl ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }
usage() {
    if [ "$EKRANIS_LANG" = pl ]; then cat <<'EOF'
Przygotowanie ekranu Ekranis na świeżym systemie (Armbian minimal, Debian, Raspberry Pi OS).

  z repozytorium serwera (zwykle przez skrypt instalacyjny pobrany z panelu, ekranis-install-<nazwa>.sh):
  sudo ./install-screen.sh --enroll-file ./ekranis-enroll.json --nfs 10.0.0.10:/srv/ekranis/media --no-wifi
  z paczki .deb (np. bez dostępu do serwera w czasie instalacji):
  sudo ./install-screen.sh --deb ./ekranis-agent_X.Y.Z_all.deb --enroll-file ./ekranis-enroll.json ...

Opcje:
  --deb PLIK            paczka agenta; bez niej agent instaluje się z repozytorium serwera z pliku rejestracyjnego
  --apt-repo PLIK       skrypt apt-repo.py (domyślnie obok tego skryptu)
  --enroll-file PLIK    plik rejestracyjny z panelu (wymagany przy pierwszej instalacji)
  --nfs SERWER:ŚCIEŻKA  udział z plikami (bez tej opcji pliki płyną tylko po HTTPS)
  --user NAZWA          konto, na którym działa agent (domyślnie admin)
  --no-wifi             odłącza Wi-Fi i usuwa zapisane sieci (ekran ma działać po kablu)
  --replace-legacy      wyłącza stary skrypt prezentacji (prezentacja.service, panel.service)

Instalowane pakiety: ekranis-agent i jego zależności: mpv (z bibliotekami, ok. 400 MB na Armbianie minimal),
nfs-common, v4l-utils (cec-ctl: HDMI-CEC), python3, sudo. Usuwane pliki konfiguracji Wi-Fi trafiają do
/root/ekranis-stare-<data>/. Język komunikatów: EKRANIS_LANG=pl albo en.
EOF
    else cat <<'EOF'
Prepares an Ekranis screen on a fresh system (Armbian minimal, Debian, Raspberry Pi OS).

  from the server repository (usually through the install script downloaded from the panel, ekranis-install-<name>.sh):
  sudo ./install-screen.sh --enroll-file ./ekranis-enroll.json --nfs 10.0.0.10:/srv/ekranis/media --no-wifi
  from a .deb package (e.g. without access to the server during installation):
  sudo ./install-screen.sh --deb ./ekranis-agent_X.Y.Z_all.deb --enroll-file ./ekranis-enroll.json ...

Options:
  --deb FILE            agent package; without it the agent is installed from the server repository in the enrollment file
  --apt-repo FILE       the apt-repo.py script (default: next to this script)
  --enroll-file FILE    enrollment file from the panel (required on the first installation)
  --nfs SERVER:PATH     share with the files (without this option files come over HTTPS only)
  --user NAME           account the agent runs as (default: admin)
  --no-wifi             disconnects Wi-Fi and removes saved networks (the screen should use a cable)
  --replace-legacy      disables the old presentation script (prezentacja.service, panel.service)

Installed packages: ekranis-agent and its dependencies: mpv (with libraries, about 400 MB on Armbian minimal),
nfs-common, v4l-utils (cec-ctl: HDMI-CEC), python3, sudo. Removed Wi-Fi configuration files go to
/root/ekranis-stare-<date>/. Message language: EKRANIS_LANG=pl or en.
EOF
    fi
}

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
        -h|--help) usage; exit 0 ;;
        *) msg "Nieznana opcja: $1" "Unknown option: $1" >&2; exit 64 ;;
    esac
done

die() { echo "$(msg "BŁĄD" "ERROR"): $(msg "$1" "$2")" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || die "uruchom jako root (sudo)." "run as root (sudo)."
if [ -n "$DEB" ]; then
    [ -f "$DEB" ] || die "nie ma paczki $DEB" "package $DEB does not exist"
    DEB="$(realpath "$DEB")"
else
    [ -f "$APT_REPO" ] || die "brak apt-repo.py ($APT_REPO); podaj --apt-repo albo paczkę --deb" \
        "apt-repo.py not found ($APT_REPO); use --apt-repo or a --deb package"
fi
id "$EKRANIS_USER" >/dev/null 2>&1 || die "brak konta $EKRANIS_USER (utwórz je albo podaj --user)." \
    "user account $EKRANIS_USER does not exist (create it or use --user)."
if [ -n "$ENROLL" ]; then
    [ -f "$ENROLL" ] || die "nie ma pliku rejestracyjnego $ENROLL" "enrollment file $ENROLL does not exist"
elif [ ! -f /etc/ekranis/device.json ] && [ ! -f /etc/ekranis/ekranis-enroll.json ]; then
    die "urządzenie nie jest zarejestrowane: podaj --enroll-file" "the device is not enrolled: use --enroll-file"
fi
EKRANIS_GROUP="$(id -gn "$EKRANIS_USER")"
BACKUP="/root/ekranis-stare-$(date +%Y%m%d-%H%M)"

is_wireless() { [ -d "/sys/class/net/$1/wireless" ] || [ -L "/sys/class/net/$1/phy80211" ]; }

if [ "$NO_WIFI" = "yes" ]; then
    msg "== Wi-Fi: odłączenie i usunięcie zapisanych sieci" "== Wi-Fi: disconnecting and removing saved networks"
    wired_ok=no
    for dev in /sys/class/net/*; do
        name="$(basename "$dev")"
        [ -e "$dev/device" ] || continue   # tylko fizyczne karty (bez lo, mostków, Dockera)
        is_wireless "$name" && continue
        ip -4 -o addr show dev "$name" | grep -q inet && wired_ok=yes
    done
    [ "$wired_ok" = "yes" ] || die "brak adresu na łączu kablowym; wyłączenie Wi-Fi odcięłoby urządzenie od sieci." \
        "no address on a wired link; disabling Wi-Fi would cut the device off the network."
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
    if [ "$moved" -gt 0 ]; then
        msg "   usunięte konfiguracje: $moved (kopia: $BACKUP)" "   removed configurations: $moved (backup: $BACKUP)"
    else
        msg "   brak zapisanych sieci Wi-Fi" "   no saved Wi-Fi networks"
    fi
fi

msg "== Ustawienia agenta (/etc/default/ekranis-agent)" "== Agent settings (/etc/default/ekranis-agent)"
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
    msg "   zmieniony udział NFS w /etc/fstab" "   NFS share changed in /etc/fstab"
fi

if [ -n "$ENROLL" ]; then
    msg "== Plik rejestracyjny" "== Enrollment file"
    install -d -m 0700 -o "$EKRANIS_USER" -g "$EKRANIS_GROUP" /etc/ekranis
    install -m 0600 -o "$EKRANIS_USER" -g "$EKRANIS_GROUP" "$ENROLL" /etc/ekranis/ekranis-enroll.json
fi

export DEBIAN_FRONTEND=noninteractive
# Zależności podane wprost: Armbian nie instaluje pakietów polecanych, a starsze paczki agenta ich nie wymagały.
if [ -n "$DEB" ]; then
    msg "== Pakiety z paczki $(basename "$DEB"): agent, mpv, nfs-common, v4l-utils" \
        "== Packages from $(basename "$DEB"): agent, mpv, nfs-common, v4l-utils"
    apt-get update -qq
    installed="$(dpkg-query -W -f='${Status} ${Version}' ekranis-agent 2>/dev/null || true)"
    REINSTALL=""
    # Ta sama wersja: bez --reinstall apt nic nie robi i zostają stare pliki (np. poprawka bez podbicia numeru).
    case "$installed" in *"ok installed $(dpkg-deb -f "$DEB" Version)") REINSTALL="--reinstall" ;; esac
    apt-get install -y -q $REINSTALL "$DEB" nfs-common v4l-utils
else
    msg "== Repozytorium agenta na serwerze" "== Agent repository on the server"
    python3 "$APT_REPO" | sed 's/^/   /'
    [ -f /etc/apt/sources.list.d/ekranis.sources ] \
        || die "serwer nie udostępnia repozytorium agenta (starsza wersja albo brak połączenia); użyj --deb" \
               "the server does not provide the agent repository (older version or no connection); use --deb"
    msg "== Pakiety z repozytorium: agent, mpv, nfs-common, v4l-utils" "== Packages from the repository: agent, mpv, nfs-common, v4l-utils"
    apt-get update -qq
    apt-get install -y -q ekranis-agent nfs-common v4l-utils
fi
echo
msg "== Stan usług" "== Service status"
systemctl is-active ekranis-agent ekranis-player || true
echo
msg "Gotowe. Zaakceptuj urządzenie w panelu (Urządzenia). Logi: journalctl -u ekranis-agent -f" \
    "Done. Accept the device in the panel (Devices). Logs: journalctl -u ekranis-agent -f"

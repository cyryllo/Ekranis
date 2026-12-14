#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Buduje paczkę ekranis-agent_<wersja>_all.deb (na dowolnym Linuksie z dpkg-deb).
#
#   ./install/build-deb.sh            -> dist/ekranis-agent_<wersja>_all.deb (wersja z ekranis_agent/__init__.py)
#
# Na Pi:
#   sudo cp ekranis-enroll.json /etc/ekranis/ekranis-enroll.json   (albo /boot/...)
#   echo 'EKRANIS_NFS=10.0.0.10:/srv/ekranis/media' | sudo tee /etc/default/ekranis-agent
#   echo 'EKRANIS_REPLACE_LEGACY=yes' | sudo tee -a /etc/default/ekranis-agent
#   sudo apt install ./ekranis-agent_<wersja>_all.deb
set -euo pipefail
# Komunikaty po polsku albo po angielsku: EKRANIS_LANG (pl/en), a gdy pusta: LC_ALL, LC_MESSAGES, LANG (pl* → polski).
case "${EKRANIS_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pl*) EKRANIS_LANG=pl ;; *) EKRANIS_LANG=en ;; esac
export EKRANIS_LANG
msg() { if [ "$EKRANIS_LANG" = pl ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }

SRC_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC_DIR/ekranis_agent/__init__.py")"
BUILD="$(mktemp -d)"
PKG="$BUILD/ekranis-agent_${VERSION}_all"
trap 'rm -rf "$BUILD"' EXIT

mkdir -p "$PKG/DEBIAN" "$PKG/opt/ekranis-agent"
cp -r "$SRC_DIR/ekranis_agent" "$SRC_DIR/systemd" "$SRC_DIR/install" "$PKG/opt/ekranis-agent/"
find "$PKG" -name '__pycache__' -prune -exec rm -rf {} +
chmod 0755 "$PKG/opt/ekranis-agent/install/"*.sh

cat > "$PKG/DEBIAN/control" <<EOF
Package: ekranis-agent
Version: $VERSION
Section: video
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), mpv, sudo, nfs-common, v4l-utils
Maintainer: Dział IT
Description: Agent systemu zarządzania ekranami (ekranis)
 Rejestruje urządzenie na serwerze, pobiera treści do lokalnego cache
 i steruje odtwarzaczem mpv.
EOF

cat > "$PKG/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
    /opt/ekranis-agent/install/setup.sh
fi
EOF

cat > "$PKG/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "remove" ]; then
    systemctl disable --now ekranis-agent.service ekranis-player.service 2>/dev/null || true
fi
EOF

cat > "$PKG/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
    # Udział NFS bez agenta jest zbędny (przy ponownej instalacji setup.sh dopisze go z /etc/default/ekranis-agent).
    if grep -q ' /mnt/ekranis/media ' /etc/fstab; then
        systemctl stop mnt-ekranis-media.automount mnt-ekranis-media.mount 2>/dev/null || true
        umount -l /mnt/ekranis/media 2>/dev/null || true
        sed -i '\# /mnt/ekranis/media #d' /etc/fstab
    fi
    rmdir /mnt/ekranis/media /mnt/ekranis 2>/dev/null || true
    rm -f /usr/sbin/ekranis-uninstall
    rm -rf /opt/ekranis-agent   # resztki po Pythonie (__pycache__), których dpkg nie zna
fi
if [ "$1" = "purge" ]; then
    rm -f /etc/systemd/system/ekranis-agent.service /etc/systemd/system/ekranis-player.service
    rm -f /etc/sudoers.d/ekranis-agent /etc/systemd/system.conf.d/ekranis-watchdog.conf
    rm -f /etc/default/ekranis-agent
    rm -rf /etc/ekranis /var/lib/ekranis
    # Repozytorium APT agenta (install/apt-repo.py); po samym „remove” zostaje, żeby dało się zainstalować z powrotem.
    rm -f /etc/apt/sources.list.d/ekranis.sources /usr/share/keyrings/ekranis-archive-keyring.gpg \
          /etc/apt/ekranis-ca.crt /etc/apt/apt.conf.d/60ekranis
fi
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
    systemctl daemon-reload || true
fi
EOF
chmod 0755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/prerm" "$PKG/DEBIAN/postrm"

mkdir -p "$SRC_DIR/dist"
# -Zxz: serwer czyta control.tar.xz bez dpkg (devices/apt_repo.py), niezależnie od domyślnej kompresji dpkg.
dpkg-deb -Zxz --root-owner-group --build "$PKG" "$SRC_DIR/dist/" >/dev/null
msg "Zbudowano: $SRC_DIR/dist/ekranis-agent_${VERSION}_all.deb" "Built: $SRC_DIR/dist/ekranis-agent_${VERSION}_all.deb"

#!/bin/sh
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Start kontenera serwera: własne certyfikaty CA i czcionki z hosta (deploy/extra-ca/, deploy/extra-fonts/,
# montowane przez docker-compose), żeby gotowy obraz z ghcr.io nie wymagał przebudowy. Puste katalogi
# (albo ich brak) niczego nie zmieniają.
set -e

CA_SRC=/etc/ekranis/extra-ca
FONT_SRC=/etc/ekranis/extra-fonts

if ls "$CA_SRC"/*.crt >/dev/null 2>&1; then
    mkdir -p /usr/local/share/ca-certificates/ekranis-host
    cp "$CA_SRC"/*.crt /usr/local/share/ca-certificates/ekranis-host/
    update-ca-certificates >/dev/null 2>&1 || echo "ekranis: update-ca-certificates nie powiódł się" >&2
fi

if find "$FONT_SRC" -maxdepth 2 -type f \( -iname '*.ttf' -o -iname '*.otf' \) 2>/dev/null | grep -q .; then
    ln -sfn "$FONT_SRC" /usr/local/share/fonts/ekranis-host
    fc-cache -f >/dev/null 2>&1 || echo "ekranis: fc-cache nie powiódł się" >&2
fi

exec "$@"

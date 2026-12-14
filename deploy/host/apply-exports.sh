#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Uruchamiane na hoście (nie w kontenerze) przez ekranis-exports.path, gdy serwer
# zmieni plik eksportów. Sprawdza format każdej linii i dopiero wtedy wprowadza zmiany.
set -euo pipefail

SRC=/srv/ekranis/exports/ekranis.exports
DST=/etc/exports.d/ekranis.exports
EXPORT_PATH=/srv/ekranis/media

[ -f "$SRC" ] || exit 0

# Dozwolone: komentarze, puste linie i jedna postać linii:
# /srv/ekranis/media <IPv4>(ro,root_squash,no_subtree_check) [<IPv4>(...)]...
CLIENT='[0-9]{1,3}(\.[0-9]{1,3}){3}\(ro,root_squash,no_subtree_check\)'
if grep -vE "^(#.*|\s*|${EXPORT_PATH}( ${CLIENT})+)$" "$SRC" >/dev/null; then
    echo "apply-exports: odrzucam $SRC - nieoczekiwana zawartość" >&2
    exit 1
fi

mkdir -p /etc/exports.d
install -m 0644 "$SRC" "$DST"
exportfs -ra
echo "apply-exports: eksporty NFS zaktualizowane"

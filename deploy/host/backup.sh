#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Kopia zapasowa serwera ekranis (uruchamiana na hoście, codziennie przez ekranis-backup.timer).
#
#   ekranis-backup                 pełna kopia (+ wysyłka na NAS, jeśli ustawiona)
#   ekranis-backup --test-remote   tylko sprawdzenie połączenia z NAS (zapis i usunięcie pliku próbnego)
#
# Co trafia do kopii:
#   db/ekranis-<data>.dump        baza PostgreSQL (pg_dump, format custom), sprawdzona pg_restore --list
#   config/config-<data>.tar.gz   deploy/.env, deploy/certs, deploy/ca (klucz CA!), deploy/apt-key, deploy/extra-ca, deploy/extra-fonts
#   media/                        magazyn plików (rsync; pliki są niezmienne, więc kopia przyrostowa)
#   documents/                    oryginały prezentacji PPTX/PDF (do ponownej konwersji)
#
# Ustawienia w /etc/default/ekranis-backup (wszystkie opcjonalne):
#   DEPLOY_DIR=/opt/ekranis/deploy  MEDIA_DIR=/srv/ekranis/media  DOCS_DIR=/srv/ekranis/incoming/documents
#   BACKUP_DIR=/srv/ekranis-backup  KEEP_DAYS=14
# Kopia poza serwerem (NAS): /etc/default/ekranis-backup-remote, zapisywany z panelu (Ustawienia → Kopie):
#   REMOTE_MODE=smb   REMOTE_SMB_SHARE=//nas/udział  REMOTE_SMB_SUBDIR=ekranis  REMOTE_SMB_PORT=445
#                     REMOTE_SMB_VERS=3.0  REMOTE_SMB_CRED=/root/.ekranis-nas.cred (username=, password=, domain=)
#   REMOTE_MODE=ssh   REMOTE_SSH_HOST=nas  REMOTE_SSH_PORT=22  REMOTE_SSH_USER=backup  REMOTE_SSH_PATH=/volume1/ekranis
#                     REMOTE_SSH_KEY=/root/.ssh/ekranis-backup
#   REMOTE_MODE=path  REMOTE_TARGET=/mnt/nas-ekranis   (udział zamontowany na stałe, np. w /etc/fstab)
#   REMOTE_MODE=off   bez wysyłki
# Na NAS nic nie jest kasowane (rsync bez --delete): utrata kopii lokalnych nie czyści kopii zdalnej.
set -euo pipefail

DEPLOY_DIR=/opt/ekranis/deploy
MEDIA_DIR=/srv/ekranis/media
DOCS_DIR=/srv/ekranis/incoming/documents
BACKUP_DIR=/srv/ekranis-backup
KEEP_DAYS=14
REMOTE_MODE=""
REMOTE_TARGET=""
REMOTE_SSH_KEY=/root/.ssh/ekranis-backup
REMOTE_SSH_PORT=22
REMOTE_SMB_PORT=445
REMOTE_SMB_VERS=3.0
REMOTE_SMB_SUBDIR=""
REMOTE_SMB_CRED=/root/.ekranis-nas.cred
[ -f /etc/default/ekranis-backup ] && . /etc/default/ekranis-backup
[ -f /etc/default/ekranis-backup-remote ] && . /etc/default/ekranis-backup-remote
# Zgodność wstecz: samo REMOTE_TARGET (bez REMOTE_MODE) = ścieżka albo user@host:/ścieżka
if [ -z "$REMOTE_MODE" ]; then
    if [ -z "$REMOTE_TARGET" ]; then REMOTE_MODE=off
    elif [[ "$REMOTE_TARGET" == /* ]]; then REMOTE_MODE=path
    else REMOTE_MODE=legacy-ssh; fi
fi

SMB_MOUNT=""
cleanup() { if [ -n "$SMB_MOUNT" ]; then umount "$SMB_MOUNT" 2>/dev/null || true; rmdir "$SMB_MOUNT" 2>/dev/null || true; fi; }
trap cleanup EXIT

ssh_cmd() {
    echo "ssh -i $REMOTE_SSH_KEY -p $REMOTE_SSH_PORT -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20"
}

# Przygotowuje cel wysyłki: ustawia DEST (dla rsync) i RSYNC_SHELL; zwraca błąd z opisem w REASON.
prepare_remote() {
    REASON=""; DEST=""; RSYNC_SHELL=""
    case "$REMOTE_MODE" in
        smb)
            [ -f "$REMOTE_SMB_CRED" ] || { REASON="brak pliku z danymi logowania do udziału"; return 1; }
            command -v mount.cifs >/dev/null || { REASON="brak pakietu cifs-utils na serwerze"; return 1; }
            SMB_MOUNT="$(mktemp -d /run/ekranis-nas.XXXXXX)"
            local err
            if ! err="$(mount -t cifs "$REMOTE_SMB_SHARE" "$SMB_MOUNT" \
                    -o "credentials=$REMOTE_SMB_CRED,vers=$REMOTE_SMB_VERS,port=$REMOTE_SMB_PORT,uid=0,gid=0,file_mode=0600,dir_mode=0700,noperm" 2>&1)"; then
                REASON="nie udało się zamontować $REMOTE_SMB_SHARE: ${err:0:200}"; rmdir "$SMB_MOUNT"; SMB_MOUNT=""; return 1
            fi
            DEST="$SMB_MOUNT${REMOTE_SMB_SUBDIR:+/$REMOTE_SMB_SUBDIR}"
            mkdir -p "$DEST" || { REASON="brak prawa zapisu w udziale"; return 1; }
            ;;
        ssh)
            [ -f "$REMOTE_SSH_KEY" ] || { REASON="brak klucza SSH $REMOTE_SSH_KEY"; return 1; }
            RSYNC_SHELL="$(ssh_cmd)"
            local err
            if ! err="$($RSYNC_SHELL "$REMOTE_SSH_USER@$REMOTE_SSH_HOST" "mkdir -p '$REMOTE_SSH_PATH'" 2>&1)"; then
                REASON="połączenie SSH z $REMOTE_SSH_USER@$REMOTE_SSH_HOST:$REMOTE_SSH_PORT nieudane: ${err:0:200}"; return 1
            fi
            DEST="$REMOTE_SSH_USER@$REMOTE_SSH_HOST:$REMOTE_SSH_PATH"
            ;;
        path)
            # Zasób zamontowany na stałe: musi być osobnym systemem plików, inaczej (NAS odłączony) pisalibyśmy
            # na ten sam dysk, a kopia „poza serwerem” byłaby fikcją.
            local mount_point
            mount_point="$(findmnt -n -o TARGET -T "$REMOTE_TARGET" 2>/dev/null || true)"
            if [ -z "$mount_point" ] || [ "$mount_point" = "/" ] \
               || [ "$mount_point" = "$(findmnt -n -o TARGET -T "$BACKUP_DIR")" ]; then
                REASON="zasób $REMOTE_TARGET nie jest zamontowany (NAS odłączony?)"; return 1
            fi
            DEST="$REMOTE_TARGET"
            ;;
        legacy-ssh)
            RSYNC_SHELL="$(ssh_cmd)"; DEST="$REMOTE_TARGET"
            ;;
        *) REASON="nieznany tryb $REMOTE_MODE"; return 1 ;;
    esac
}

write_remote_status() {  # wynik dla panelu (ekranis-backup-control --refresh); bez danych logowania
    local ok="$1" message="$2" file="$BACKUP_DIR/.remote-status.json"
    [ "${3:-}" = "test" ] && file="$BACKUP_DIR/.remote-test.json"
    mkdir -p "$BACKUP_DIR"
    # Do JSON: bez cudzysłowów, ukośników wstecznych i znaków sterujących (ssh kończy komunikaty na \r\n).
    message="$(printf '%s' "$message" | tr '\000-\037' ' ' | tr -s ' ' | tr '"\\' "'/")"
    printf '{"time": "%s", "ok": %s, "message": "%s", "mode": "%s"}\n' "$(date --iso-8601=seconds)" "$ok" "$message" \
        "$REMOTE_MODE" > "$file"
}

if [ "${1:-}" = "--test-remote" ]; then
    [ "$REMOTE_MODE" = "off" ] && { write_remote_status false "kopia poza serwerem jest wyłączona" test; echo "wyłączona"; exit 1; }
    if prepare_remote; then
        probe=".ekranis-test-$$"
        if [ "$REMOTE_MODE" = ssh ] || [ "$REMOTE_MODE" = legacy-ssh ]; then
            tmp="$(mktemp)"; echo "ekranis $(date)" > "$tmp"
            if rsync -e "$RSYNC_SHELL" "$tmp" "$DEST/$probe" && $RSYNC_SHELL "${DEST%%:*}" "rm -f '${DEST#*:}/$probe'"; then
                rm -f "$tmp"; write_remote_status true "połączenie OK, zapis działa" test; echo "OK"; exit 0
            fi
            rm -f "$tmp"; REASON="zapis pliku próbnego nieudany (prawa do katalogu?)"
        else
            if echo "ekranis $(date)" > "$DEST/$probe" && rm -f "$DEST/$probe"; then
                write_remote_status true "połączenie OK, zapis działa" test; echo "OK"; exit 0
            fi
            REASON="zapis pliku próbnego nieudany (prawa do udziału?)"
        fi
    fi
    write_remote_status false "$REASON" test
    echo "BŁĄD: $REASON" >&2
    exit 1
fi

env_value() {  # odczyt jednej zmiennej z .env bez wykonywania pliku jako skryptu
    sed -n "s/^$1=//p" "$DEPLOY_DIR/.env" | tail -n 1
}

STAMP="$(date +%Y%m%d-%H%M%S)"  # z sekundami: kopia bezpieczeństwa przed odtworzeniem nie nadpisze innej
umask 077
mkdir -p "$BACKUP_DIR/db" "$BACKUP_DIR/config" "$BACKUP_DIR/media" "$BACKUP_DIR/documents"
cd "$DEPLOY_DIR"
PG_USER="$(env_value POSTGRES_USER)"; PG_USER="${PG_USER:-ekranis}"
PG_DB="$(env_value POSTGRES_DB)"; PG_DB="${PG_DB:-ekranis}"

echo "== Baza danych ($PG_DB)"
DUMP="$BACKUP_DIR/db/ekranis-$STAMP.dump"
docker compose exec -T db pg_dump -U "$PG_USER" -d "$PG_DB" -Fc > "$DUMP.part"
docker compose exec -T db pg_restore --list < "$DUMP.part" > /dev/null   # kopia musi dać się odczytać
mv "$DUMP.part" "$DUMP"
echo "   $DUMP ($(du -h "$DUMP" | cut -f1))"

echo "== Konfiguracja (.env, certyfikaty, CA, klucz repozytorium APT)"
items=()
for item in .env certs ca apt-key extra-ca extra-fonts; do [ -e "$DEPLOY_DIR/$item" ] && items+=("$item"); done
tar czf "$BACKUP_DIR/config/config-$STAMP.tar.gz" -C "$DEPLOY_DIR" "${items[@]}"
echo "   $BACKUP_DIR/config/config-$STAMP.tar.gz"

echo "== Media"
rsync -a "$MEDIA_DIR/" "$BACKUP_DIR/media/"
echo "   $(find "$BACKUP_DIR/media" -type f | wc -l) plików, $(du -sh "$BACKUP_DIR/media" | cut -f1)"

echo "== Oryginały prezentacji"
if [ -d "$DOCS_DIR" ]; then
    rsync -a "$DOCS_DIR/" "$BACKUP_DIR/documents/"
    echo "   $(find "$BACKUP_DIR/documents" -type f | wc -l) plików, $(du -sh "$BACKUP_DIR/documents" | cut -f1)"
else
    echo "   brak katalogu $DOCS_DIR (nie wgrywano prezentacji)"
fi

echo "== Sprzątanie starszych niż $KEEP_DAYS dni"
find "$BACKUP_DIR/db" -name 'ekranis-*.dump' -mtime +"$KEEP_DAYS" -print -delete
find "$BACKUP_DIR/db" -name 'ekranis-*.dump.meta.json' -mtime +"$KEEP_DAYS" -delete
find "$BACKUP_DIR/config" -name 'config-*.tar.gz' -mtime +"$KEEP_DAYS" -print -delete
find "$BACKUP_DIR/db" -name '*.part' -mtime +1 -delete

REMOTE_FAILED=0
if [ "$REMOTE_MODE" != "off" ]; then
    echo "== Kopia poza serwerem ($REMOTE_MODE)"
    if prepare_remote; then
        rsync_args=(-a --exclude '*.part' --exclude '.remote-*.json')
        [ -n "$RSYNC_SHELL" ] && rsync_args+=(-e "$RSYNC_SHELL")
        [ "$REMOTE_MODE" = smb ] && rsync_args+=(--no-perms --no-owner --no-group)   # SMB nie przechowuje uprawnień Linuksa
        if rsync "${rsync_args[@]}" "$BACKUP_DIR/" "$DEST/"; then
            echo "   wysłano"
        else
            REASON="rsync zakończył się błędem (kod $?)"
        fi
    fi
    if [ -n "$REASON" ]; then
        echo "   BŁĄD: $REASON" >&2
        REMOTE_FAILED=1
        write_remote_status false "$REASON"
    else
        write_remote_status true "wysłano"
    fi
fi

echo "== Kopia zakończona: $STAMP"
if [ "$REMOTE_FAILED" = 1 ]; then
    echo "UWAGA: kopia lokalna jest, ale wysyłka poza serwer się nie udała." >&2
    exit 2
fi

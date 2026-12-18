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
# Komunikaty w terminalu po polsku albo po angielsku: EKRANIS_LANG (pl/en), a gdy pusta: EKRANIS_LANGUAGE z deploy/.env,
# potem LC_ALL, LC_MESSAGES, LANG (pl* → polski). Pliki dla panelu (.remote-*.json) zawsze po polsku: panel tłumaczy
# je na język osoby, która czyta (server/panel/host_messages.py).
if [ -z "${EKRANIS_LANG:-}" ] && [ -f "$DEPLOY_DIR/.env" ]; then
    EKRANIS_LANG="$(sed -n 's/^EKRANIS_LANGUAGE=//p' "$DEPLOY_DIR/.env" | tail -n 1 | tr -d "\"' \r")"
fi
case "${EKRANIS_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pl*) EKRANIS_LANG=pl ;; *) EKRANIS_LANG=en ;; esac
msg() { if [ "$EKRANIS_LANG" = pl ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }
fail() { REASON="$1"; REASON_EN="$2"; }  # przyczyna błędu: po polsku dla panelu, po angielsku do terminala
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

# Przygotowuje cel wysyłki: ustawia DEST (dla rsync) i RSYNC_SHELL; zwraca błąd z opisem w REASON (i REASON_EN).
prepare_remote() {
    REASON=""; REASON_EN=""; DEST=""; RSYNC_SHELL=""
    case "$REMOTE_MODE" in
        smb)
            [ -f "$REMOTE_SMB_CRED" ] || { fail "brak pliku z danymi logowania do udziału" "missing share credentials file"; return 1; }
            command -v mount.cifs >/dev/null || { fail "brak pakietu cifs-utils na serwerze" "the cifs-utils package is missing on the server"; return 1; }
            SMB_MOUNT="$(mktemp -d /run/ekranis-nas.XXXXXX)"
            local err
            if ! err="$(mount -t cifs "$REMOTE_SMB_SHARE" "$SMB_MOUNT" \
                    -o "credentials=$REMOTE_SMB_CRED,vers=$REMOTE_SMB_VERS,port=$REMOTE_SMB_PORT,uid=0,gid=0,file_mode=0600,dir_mode=0700,noperm" 2>&1)"; then
                fail "nie udało się zamontować $REMOTE_SMB_SHARE: ${err:0:200}" "could not mount $REMOTE_SMB_SHARE: ${err:0:200}"; rmdir "$SMB_MOUNT"; SMB_MOUNT=""; return 1
            fi
            DEST="$SMB_MOUNT${REMOTE_SMB_SUBDIR:+/$REMOTE_SMB_SUBDIR}"
            mkdir -p "$DEST" || { fail "brak prawa zapisu w udziale" "no write permission on the share"; return 1; }
            ;;
        ssh)
            [ -f "$REMOTE_SSH_KEY" ] || { fail "brak klucza SSH $REMOTE_SSH_KEY" "missing SSH key $REMOTE_SSH_KEY"; return 1; }
            RSYNC_SHELL="$(ssh_cmd)"
            local err
            if ! err="$($RSYNC_SHELL "$REMOTE_SSH_USER@$REMOTE_SSH_HOST" "mkdir -p '$REMOTE_SSH_PATH'" 2>&1)"; then
                fail "połączenie SSH z $REMOTE_SSH_USER@$REMOTE_SSH_HOST:$REMOTE_SSH_PORT nieudane: ${err:0:200}" \
                     "SSH connection to $REMOTE_SSH_USER@$REMOTE_SSH_HOST:$REMOTE_SSH_PORT failed: ${err:0:200}"; return 1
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
                fail "zasób $REMOTE_TARGET nie jest zamontowany (NAS odłączony?)" "$REMOTE_TARGET is not mounted (NAS disconnected?)"; return 1
            fi
            DEST="$REMOTE_TARGET"
            ;;
        legacy-ssh)
            RSYNC_SHELL="$(ssh_cmd)"; DEST="$REMOTE_TARGET"
            ;;
        *) fail "nieznany tryb $REMOTE_MODE" "unknown mode $REMOTE_MODE"; return 1 ;;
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
    [ "$REMOTE_MODE" = "off" ] && { write_remote_status false "kopia poza serwerem jest wyłączona" test; msg "wyłączona" "disabled"; exit 1; }
    if prepare_remote; then
        probe=".ekranis-test-$$"
        if [ "$REMOTE_MODE" = ssh ] || [ "$REMOTE_MODE" = legacy-ssh ]; then
            tmp="$(mktemp)"; echo "ekranis $(date)" > "$tmp"
            if rsync -e "$RSYNC_SHELL" "$tmp" "$DEST/$probe" && $RSYNC_SHELL "${DEST%%:*}" "rm -f '${DEST#*:}/$probe'"; then
                rm -f "$tmp"; write_remote_status true "połączenie OK, zapis działa" test; echo "OK"; exit 0
            fi
            rm -f "$tmp"; fail "zapis pliku próbnego nieudany (prawa do katalogu?)" "writing the test file failed (directory permissions?)"
        else
            if echo "ekranis $(date)" > "$DEST/$probe" && rm -f "$DEST/$probe"; then
                write_remote_status true "połączenie OK, zapis działa" test; echo "OK"; exit 0
            fi
            fail "zapis pliku próbnego nieudany (prawa do udziału?)" "writing the test file failed (share permissions?)"
        fi
    fi
    write_remote_status false "$REASON" test
    echo "$(msg "BŁĄD" "ERROR"): $(msg "$REASON" "$REASON_EN")" >&2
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

msg "== Baza danych ($PG_DB)" "== Database ($PG_DB)"
DUMP="$BACKUP_DIR/db/ekranis-$STAMP.dump"
docker compose exec -T db pg_dump -U "$PG_USER" -d "$PG_DB" -Fc > "$DUMP.part"
docker compose exec -T db pg_restore --list < "$DUMP.part" > /dev/null   # kopia musi dać się odczytać
mv "$DUMP.part" "$DUMP"
echo "   $DUMP ($(du -h "$DUMP" | cut -f1))"

msg "== Konfiguracja (.env, certyfikaty, CA, klucz repozytorium APT)" "== Configuration (.env, certificates, CA, APT repository key)"
items=()
for item in .env certs ca apt-key extra-ca extra-fonts; do [ -e "$DEPLOY_DIR/$item" ] && items+=("$item"); done
tar czf "$BACKUP_DIR/config/config-$STAMP.tar.gz" -C "$DEPLOY_DIR" "${items[@]}"
echo "   $BACKUP_DIR/config/config-$STAMP.tar.gz"

msg "== Media" "== Media"
rsync -a "$MEDIA_DIR/" "$BACKUP_DIR/media/"
count="$(find "$BACKUP_DIR/media" -type f | wc -l)"; size="$(du -sh "$BACKUP_DIR/media" | cut -f1)"
msg "   $count plików, $size" "   $count files, $size"

msg "== Oryginały prezentacji" "== Original presentations"
if [ -d "$DOCS_DIR" ]; then
    rsync -a "$DOCS_DIR/" "$BACKUP_DIR/documents/"
    count="$(find "$BACKUP_DIR/documents" -type f | wc -l)"; size="$(du -sh "$BACKUP_DIR/documents" | cut -f1)"
    msg "   $count plików, $size" "   $count files, $size"
else
    msg "   brak katalogu $DOCS_DIR (nie wgrywano prezentacji)" "   no directory $DOCS_DIR (no presentations uploaded)"
fi

msg "== Sprzątanie starszych niż $KEEP_DAYS dni" "== Removing backups older than $KEEP_DAYS days"
find "$BACKUP_DIR/db" -name 'ekranis-*.dump' -mtime +"$KEEP_DAYS" -print -delete
find "$BACKUP_DIR/db" -name 'ekranis-*.dump.meta.json' -mtime +"$KEEP_DAYS" -delete
find "$BACKUP_DIR/config" -name 'config-*.tar.gz' -mtime +"$KEEP_DAYS" -print -delete
find "$BACKUP_DIR/db" -name '*.part' -mtime +1 -delete

REMOTE_FAILED=0
if [ "$REMOTE_MODE" != "off" ]; then
    msg "== Kopia poza serwerem ($REMOTE_MODE)" "== Off-server backup ($REMOTE_MODE)"
    if prepare_remote; then
        rsync_args=(-a --exclude '*.part' --exclude '.remote-*.json')
        [ -n "$RSYNC_SHELL" ] && rsync_args+=(-e "$RSYNC_SHELL")
        [ "$REMOTE_MODE" = smb ] && rsync_args+=(--no-perms --no-owner --no-group)   # SMB nie przechowuje uprawnień Linuksa
        if rsync "${rsync_args[@]}" "$BACKUP_DIR/" "$DEST/"; then
            msg "   wysłano" "   sent"
        else
            code=$?; fail "rsync zakończył się błędem (kod $code)" "rsync failed (code $code)"
        fi
    fi
    if [ -n "$REASON" ]; then
        echo "   $(msg "BŁĄD" "ERROR"): $(msg "$REASON" "$REASON_EN")" >&2
        REMOTE_FAILED=1
        write_remote_status false "$REASON"
    else
        write_remote_status true "wysłano"
    fi
fi

msg "== Kopia zakończona: $STAMP" "== Backup finished: $STAMP"
if [ "$REMOTE_FAILED" = 1 ]; then
    msg "UWAGA: kopia lokalna jest, ale wysyłka poza serwer się nie udała." \
        "WARNING: the local backup exists, but sending it off the server failed." >&2
    exit 2
fi

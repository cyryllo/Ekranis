#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Instalacja maszyny deweloperskiej na czystym Debianie (12/13):
#  - na hoście: Apache2 + PHP, PostgreSQL (do testów innych aplikacji), NFS, NTP, aktualizacje;
#  - Docker z oficjalnego repozytorium Dockera;
#  - Ekranis w kontenerach na własnych portach (domyślnie 8443 HTTPS, 8080 przekierowanie),
#    bo 80/443 zajmuje Apache.
# Bezpieczny do wielokrotnego uruchamiania (istniejące .env, certyfikaty i dane zostają).
#
# Kod musi już być w katalogu wdrożenia (domyślnie /opt/ekranis). Najprościej z Windows:
#   PS> .\deploy\deploy-dev.ps1
# albo ręcznie na serwerze:
#   sudo bash /opt/ekranis/deploy/host/install-dev-host.sh --ip 192.168.50.15 [--dns ekranis-dev.firma.local]
#
# Opcje:
#   --ip ADRES            adres serwera (domyślnie pierwszy z `hostname -I`)
#   --dns NAZWA           nazwa DNS serwera (opcjonalnie; trafia do certyfikatu i adresu panelu)
#   --user LOGIN          konto dopisywane do grupy docker (domyślnie: kto uruchomił sudo)
#   --proxy URL           proxy HTTP do internetu (apt, Docker, budowanie obrazów)
#   --http-port N         port przekierowania Ekranis (domyślnie 8080; 80 z --no-web-stack)
#   --https-port N        port HTTPS Ekranis (domyślnie 8443; 443 z --no-web-stack)
#   --no-web-stack        bez Apache/PHP/PostgreSQL na hoście (sam serwer Ekranis na 80/443)
#   --no-start            tylko przygotuj system, bez uruchamiania kontenerów
#   --build-from-source   obraz serwera budowany z kodu (docker-compose.build.yml, COMPOSE_FILE w .env)
#                         zamiast gotowego z ghcr.io; dla programistów i testów niewydanego kodu
# Porty zapisują się w deploy/.env przy pierwszej instalacji; później rządzi .env.
set -euo pipefail

DEPLOY_ROOT=/opt/ekranis
DATA_DIR=/srv/ekranis
BACKUP_DIR=/srv/ekranis-backup
IP=""
DNS=""
TARGET_USER="${SUDO_USER:-}"
PROXY=""
WEB_STACK=yes
HTTP_PORT=""
HTTPS_PORT=""
START=yes
BUILD=no

while [ $# -gt 0 ]; do
    case "$1" in
        --ip) IP="$2"; shift 2 ;;
        --dns) DNS="$2"; shift 2 ;;
        --user) TARGET_USER="$2"; shift 2 ;;
        --proxy) PROXY="$2"; shift 2 ;;
        --http-port) HTTP_PORT="$2"; shift 2 ;;
        --https-port) HTTPS_PORT="$2"; shift 2 ;;
        --no-web-stack) WEB_STACK=no; shift ;;
        --no-start) START=no; shift ;;
        --build-from-source) BUILD=yes; shift ;;
        --deploy-root) DEPLOY_ROOT="$2"; shift 2 ;;
        *) echo "Nieznana opcja: $1" >&2; exit 64 ;;
    esac
done

step() { printf '\n\033[1m== %s\033[0m\n' "$1"; }
fail() { echo "BŁĄD: $*" >&2; exit 1; }
env_get() { sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1; }

[ "$(id -u)" -eq 0 ] || fail "Uruchom jako root (sudo)."
. /etc/os-release
[ "${ID:-}" = "debian" ] || fail "Skrypt jest dla Debiana (wykryto: ${PRETTY_NAME:-?})."
DEPLOY_DIR="$DEPLOY_ROOT/deploy"
ENV_FILE="$DEPLOY_DIR/.env"
[ -f "$DEPLOY_DIR/docker-compose.yml" ] || fail "Brak kodu w $DEPLOY_ROOT (nie ma $DEPLOY_DIR/docker-compose.yml)."
[ -n "$IP" ] || IP="$(hostname -I | awk '{print $1}')"
[ -n "$IP" ] || fail "Nie udało się ustalić adresu IP; podaj --ip."
HOSTNAME_PUBLIC="${DNS:-$IP}"

# --- porty Ekranis: z istniejącego .env albo z opcji/domyślne ----------------
if [ -f "$ENV_FILE" ]; then
    ENV_HTTP="$(env_get EKRANIS_HTTP_PORT)"; ENV_HTTPS="$(env_get EKRANIS_HTTPS_PORT)"
    ENV_HTTP="${ENV_HTTP:-80}"; ENV_HTTPS="${ENV_HTTPS:-443}"
    if { [ -n "$HTTP_PORT" ] && [ "$HTTP_PORT" != "$ENV_HTTP" ]; } || \
       { [ -n "$HTTPS_PORT" ] && [ "$HTTPS_PORT" != "$ENV_HTTPS" ]; }; then
        echo "Uwaga: porty z opcji pominięte; obowiązuje $ENV_FILE ($ENV_HTTP/$ENV_HTTPS)." >&2
    fi
    HTTP_PORT="$ENV_HTTP"; HTTPS_PORT="$ENV_HTTPS"
elif [ "$WEB_STACK" = "yes" ]; then
    HTTP_PORT="${HTTP_PORT:-8080}"; HTTPS_PORT="${HTTPS_PORT:-8443}"
else
    HTTP_PORT="${HTTP_PORT:-80}"; HTTPS_PORT="${HTTPS_PORT:-443}"
fi
if [ "$WEB_STACK" = "yes" ]; then
    for p in "$HTTP_PORT" "$HTTPS_PORT"; do
        case "$p" in 80|443) fail "Port $p zajmie Apache. Wybierz inny dla Ekranis albo użyj --no-web-stack." ;; esac
    done
fi
if [ "$HTTPS_PORT" = "443" ]; then BASE_URL="https://$HOSTNAME_PUBLIC"; else BASE_URL="https://$HOSTNAME_PUBLIC:$HTTPS_PORT"; fi
echo "Debian $VERSION_CODENAME · Ekranis: $BASE_URL (IP $IP) · kod: $DEPLOY_ROOT · Apache/PHP/PostgreSQL na hoście: $WEB_STACK"

# --- proxy -------------------------------------------------------------------
if [ -n "$PROXY" ]; then
    step "Proxy: $PROXY"
    export http_proxy="$PROXY" https_proxy="$PROXY" HTTP_PROXY="$PROXY" HTTPS_PROXY="$PROXY"
    printf 'Acquire::http::Proxy "%s";\nAcquire::https::Proxy "%s";\n' "$PROXY" "$PROXY" > /etc/apt/apt.conf.d/95ekranis-proxy
fi

# --- pakiety systemowe -------------------------------------------------------
step "Pakiety systemowe"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
PKGS="ca-certificates curl gnupg git rsync openssl nfs-kernel-server cifs-utils chrony iproute2 sudo unattended-upgrades
      htop jq unzip"
# shellcheck disable=SC2086
apt-get install -y -qq $PKGS >/dev/null
echo "   zainstalowane:" $PKGS
# Automatyczne aktualizacje bezpieczeństwa Debiana (bez restartów).
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' \
    > /etc/apt/apt.conf.d/20auto-upgrades
systemctl enable --now chrony >/dev/null 2>&1 || true

# --- Apache2 + PHP + PostgreSQL na hoście ------------------------------------
if [ "$WEB_STACK" = "yes" ]; then
    step "Apache2, PHP i PostgreSQL (na hoście, do innych aplikacji)"
    WEB_PKGS="apache2 libapache2-mod-php php php-cli php-common php-pgsql php-mysql php-sqlite3 php-mbstring
              php-xml php-curl php-zip php-intl php-gd php-bcmath php-ldap php-opcache composer
              postgresql postgresql-contrib ssl-cert"
    # shellcheck disable=SC2086
    apt-get install -y -qq $WEB_PKGS >/dev/null
    a2enmod -q ssl rewrite headers proxy proxy_http expires >/dev/null
    a2ensite -q default-ssl >/dev/null
    systemctl enable --now apache2 postgresql >/dev/null
    systemctl reload apache2
    echo "   Apache $(apache2 -v | sed -n 's/^Server version: Apache\/\([^ ]*\).*/\1/p'), " \
         "PHP $(php -r 'echo PHP_VERSION;'), PostgreSQL $(psql --version | awk '{print $3}')"
fi

# --- Docker z oficjalnego repozytorium ---------------------------------------
step "Docker (repozytorium download.docker.com)"
for pkg in docker.io docker-doc docker-compose podman-docker containerd runc; do
    if dpkg -s "$pkg" >/dev/null 2>&1; then
        apt-get remove -y -qq "$pkg" >/dev/null
        echo "   usunięto pakiet z repozytorium Debiana: $pkg"
    fi
done
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $VERSION_CODENAME stable" \
    > /etc/apt/sources.list.d/docker.list
apt-get update -qq
apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin >/dev/null
if [ -n "$PROXY" ]; then
    mkdir -p /etc/systemd/system/docker.service.d /root/.docker
    printf '[Service]\nEnvironment="HTTP_PROXY=%s" "HTTPS_PROXY=%s" "NO_PROXY=localhost,127.0.0.1"\n' "$PROXY" "$PROXY" \
        > /etc/systemd/system/docker.service.d/http-proxy.conf
    printf '{"proxies":{"default":{"httpProxy":"%s","httpsProxy":"%s","noProxy":"localhost,127.0.0.1,db,redis,app"}}}\n' \
        "$PROXY" "$PROXY" > /root/.docker/config.json
    systemctl daemon-reload
    systemctl restart docker 2>/dev/null || true
fi
systemctl enable --now docker >/dev/null
docker --version
docker compose version
if [ -n "$TARGET_USER" ] && id "$TARGET_USER" >/dev/null 2>&1; then
    usermod -aG docker "$TARGET_USER"
    echo "   $TARGET_USER dopisany do grupy docker (zadziała po ponownym zalogowaniu)"
fi

# --- porty -------------------------------------------------------------------
step "Porty Ekranis: $HTTPS_PORT (HTTPS), $HTTP_PORT (przekierowanie)"
# Nasz własny kontener (docker-proxy) przy ponownym uruchomieniu nie jest konfliktem.
busy="$(ss -ltnpH "( sport = :$HTTP_PORT or sport = :$HTTPS_PORT )" | grep -v docker-proxy || true)"
if [ -n "$busy" ]; then
    echo "$busy" >&2
    fail "Porty $HTTP_PORT/$HTTPS_PORT są zajęte przez inny proces (powyżej). Wybierz inne: --http-port/--https-port."
fi
echo "   wolne"

# --- katalogi ----------------------------------------------------------------
step "Katalogi danych"
install -d -m 0755 "$DATA_DIR" "$DATA_DIR/media" "$DATA_DIR/incoming" "$DATA_DIR/exports" "$DATA_DIR/screenshots" \
    "$DATA_DIR/thumbs" "$DATA_DIR/backup-control" "$DATA_DIR/backup-control/requests"
install -d -m 0700 "$BACKUP_DIR"
echo "   $DATA_DIR/{media,incoming,exports,screenshots,thumbs,backup-control}, $BACKUP_DIR"

# --- .env --------------------------------------------------------------------
step "Konfiguracja (deploy/.env)"
if [ -f "$ENV_FILE" ]; then
    echo "   istnieje, zostawiam bez zmian"
else
    rnd() { openssl rand -base64 64 | tr -dc 'A-Za-z0-9' | head -c "$1"; }
    DB_PASS="$(rnd 32)"
    SECRET="$(rnd 60)"
    HOSTS="$IP${DNS:+,$DNS}"
    ORIGINS="$BASE_URL"
    [ -n "$DNS" ] && ORIGINS="$ORIGINS,${BASE_URL/$DNS/$IP}"
    cat > "$ENV_FILE" <<EOF
# Wygenerowane przez install-dev-host.sh $(date '+%Y-%m-%d %H:%M'). Opis zmiennych: deploy/.env.example
POSTGRES_DB=ekranis
POSTGRES_USER=ekranis
POSTGRES_PASSWORD=$DB_PASS

EKRANIS_SECRET_KEY=$SECRET
EKRANIS_DEBUG=0
EKRANIS_ALLOWED_HOSTS=$HOSTS
EKRANIS_CSRF_TRUSTED_ORIGINS=$ORIGINS
EKRANIS_PUBLIC_URL=$BASE_URL
EKRANIS_BEHIND_PROXY=1
EKRANIS_TIME_ZONE=Europe/Warsaw

# Porty nginx na hoście (80/443 zajmuje Apache)
EKRANIS_HTTP_PORT=$HTTP_PORT
EKRANIS_HTTPS_PORT=$HTTPS_PORT

EKRANIS_DATABASE_URL=postgres://ekranis:$DB_PASS@db:5432/ekranis
EKRANIS_REDIS_URL=redis://redis:6379/0

EKRANIS_MEDIA_STORE=/srv/ekranis/media
EKRANIS_INCOMING_DIR=/srv/ekranis/incoming
EKRANIS_SCREENSHOT_DIR=/srv/ekranis/screenshots
EKRANIS_THUMB_DIR=/srv/ekranis/thumbs
EKRANIS_BACKUP_CONTROL_DIR=/srv/ekranis/backup-control
EKRANIS_USE_X_ACCEL=1

EKRANIS_NFS_ENABLED=1
EKRANIS_NFS_EXPORT_PATH=/srv/ekranis/media
EKRANIS_NFS_EXPORTS_FILE=/srv/ekranis/exports/ekranis.exports
EKRANIS_NFS_MOUNT_PATH=/mnt/ekranis/media

EKRANIS_CA_PEM_FILE=/srv/ekranis/certs/ca.crt
EKRANIS_AUTO_APPROVE=0
EKRANIS_HEARTBEAT_INTERVAL=60
EOF
    chmod 600 "$ENV_FILE"
    echo "   utworzono z losowym hasłem bazy i kluczem aplikacji"
fi

# --- certyfikaty -------------------------------------------------------------
step "Certyfikaty HTTPS"
if [ -f "$DEPLOY_DIR/certs/server.crt" ]; then
    echo "   istnieją, zostawiam (odnowienie: deploy/make-certs.sh ... --renew)"
else
    args=(--ip "$IP")
    [ -n "$DNS" ] && args+=(--dns "$DNS")
    bash "$DEPLOY_DIR/make-certs.sh" "${args[@]}" | grep -E '^==|notAfter' || true
fi

# Apache dostaje ten sam certyfikat (z wewnętrznego CA), żeby przeglądarki IT nie ostrzegały.
if [ "$WEB_STACK" = "yes" ]; then
    install -d -m 0755 /etc/ssl/ekranis-dev
    install -m 0644 "$DEPLOY_DIR/certs/server.crt" /etc/ssl/ekranis-dev/server.crt
    install -m 0600 "$DEPLOY_DIR/certs/server.key" /etc/ssl/ekranis-dev/server.key
    # Zawsze nasz certyfikat w default-ssl (zastępuje domyślny snakeoil albo ścieżkę z wcześniejszej instalacji).
    sed -i -e 's#^\(\s*SSLCertificateFile\s\+\).*#\1/etc/ssl/ekranis-dev/server.crt#' \
           -e 's#^\(\s*SSLCertificateKeyFile\s\+\).*#\1/etc/ssl/ekranis-dev/server.key#' \
        /etc/apache2/sites-available/default-ssl.conf
    apache2ctl configtest >/dev/null 2>&1 || fail "apache2ctl configtest zgłasza błąd."
    systemctl reload apache2
    echo "   Apache HTTPS (443) używa certyfikatu z wewnętrznego CA"
fi

# --- NFS i kopie zapasowe ----------------------------------------------------
step "Usługi hosta: NFS i kopie zapasowe"
install -m 755 "$DEPLOY_DIR/host/apply-exports.sh" /usr/local/sbin/ekranis-apply-exports
install -m 755 "$DEPLOY_DIR/host/backup.sh" /usr/local/sbin/ekranis-backup
install -m 755 "$DEPLOY_DIR/host/restore-db.sh" /usr/local/sbin/ekranis-restore-db
install -m 755 "$DEPLOY_DIR/host/backup_control.py" /usr/local/sbin/ekranis-backup-control
install -m 644 "$DEPLOY_DIR/host/ekranis-exports.path" "$DEPLOY_DIR/host/ekranis-exports.service" \
    "$DEPLOY_DIR/host/ekranis-backup.service" "$DEPLOY_DIR/host/ekranis-backup.timer" \
    "$DEPLOY_DIR/host/ekranis-backup-control.path" "$DEPLOY_DIR/host/ekranis-backup-control.service" /etc/systemd/system/
if [ ! -f /etc/default/ekranis-backup ]; then
    printf 'DEPLOY_DIR=%s\nMEDIA_DIR=%s/media\nBACKUP_DIR=%s\nKEEP_DAYS=14\nCONTROL_DIR=%s/backup-control\n' \
        "$DEPLOY_DIR" "$DATA_DIR" "$BACKUP_DIR" "$DATA_DIR" > /etc/default/ekranis-backup
elif ! grep -q '^CONTROL_DIR=' /etc/default/ekranis-backup; then
    echo "CONTROL_DIR=$DATA_DIR/backup-control" >> /etc/default/ekranis-backup
fi
mkdir -p /etc/exports.d
systemctl daemon-reload
systemctl enable --now nfs-server ekranis-exports.path ekranis-backup.timer ekranis-backup-control.path >/dev/null
/usr/local/sbin/ekranis-backup-control --refresh || true   # stan kopii dla panelu
echo "   NFS, obserwacja eksportów, codzienna kopia (02:30) i zlecenia kopii z panelu włączone"

# --- dodatkowe CA dla kontenerów --------------------------------------------
# Certyfikaty CA zaufane przez hosta (np. firmowa inspekcja TLS, wewnętrzny SMTP): deploy/extra-ca/ dla
# działających kontenerów (dokłada je skrypt startowy obrazu) i server/extra-ca/ dla budowy z kodu (pip).
step "Dodatkowe CA dla kontenerów"
CA_DIR="$DEPLOY_ROOT/deploy/extra-ca"
BUILD_CA_DIR="$DEPLOY_ROOT/server/extra-ca"
install -d -m 0755 "$CA_DIR" "$BUILD_CA_DIR" "$DEPLOY_ROOT/deploy/extra-fonts"
rm -f "$CA_DIR"/*.crt "$BUILD_CA_DIR"/*.crt
n=0
while IFS= read -r -d '' crt; do
    if openssl x509 -in "$crt" -noout 2>/dev/null; then
        install -m 0644 "$crt" "$CA_DIR/$(basename "$crt")"
        install -m 0644 "$crt" "$BUILD_CA_DIR/$(basename "$crt")"
        echo "   $(basename "$crt"): $(openssl x509 -in "$crt" -noout -subject | sed 's/^subject=//')"
        n=$((n + 1))
    fi
done < <(find /usr/local/share/ca-certificates -type f -name '*.crt' -print0 2>/dev/null)
[ "$n" -gt 0 ] || echo "   brak (kontenery użyją tylko standardowych CA)"

# --- start -------------------------------------------------------------------
if [ "$START" = "yes" ]; then
    cd "$DEPLOY_DIR"
    if [ "$BUILD" = "yes" ] && ! grep -q '^COMPOSE_FILE=' "$ENV_FILE"; then
        printf '\n# Obraz serwera budowany z kodu (install-dev-host.sh --build-from-source)\n' >> "$ENV_FILE"
        echo 'COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml' >> "$ENV_FILE"
    fi
    if grep -q '^COMPOSE_FILE=.*docker-compose.build.yml' "$ENV_FILE"; then
        step "Budowa obrazu z kodu i start kontenerów (pierwszy raz kilka minut)"
        docker compose up -d --build
    else
        step "Pobranie obrazów i start kontenerów"
        docker compose pull
        docker compose up -d
    fi
    echo "   czekam na aplikację..."
    ok=no
    for _ in $(seq 1 60); do
        if curl -sk -o /dev/null -w '%{http_code}' "https://127.0.0.1:$HTTPS_PORT/panel/logowanie/" \
                -H "Host: $HOSTNAME_PUBLIC" | grep -q 200; then
            ok=yes; break
        fi
        sleep 3
    done
    docker compose ps
    [ "$ok" = "yes" ] && echo "   panel odpowiada" || echo "   UWAGA: panel nie odpowiada; sprawdź: docker compose logs app nginx" >&2
fi

step "Gotowe"
cat <<EOF
Ekranis:      $BASE_URL/panel/
Konto admina: sudo docker compose -f $DEPLOY_DIR/docker-compose.yml exec app python manage.py createsuperuser
CA do zaufanych (komputery IT): $DEPLOY_DIR/certs/ca.crt
Logi:         sudo docker compose -f $DEPLOY_DIR/docker-compose.yml logs -f app
Pierwsza kopia teraz: sudo systemctl start ekranis-backup.service
EOF
if [ "$WEB_STACK" = "yes" ]; then
    cat <<EOF

Na hoście, do innych aplikacji:
Apache:       http://$HOSTNAME_PUBLIC/ i https://$HOSTNAME_PUBLIC/ (pliki: /var/www/html, strony: /etc/apache2/sites-available)
PHP:          $(php -r 'echo PHP_VERSION;') (mod_php, composer)
PostgreSQL:   tylko 127.0.0.1:5432; konsola: sudo -u postgres psql
              (nie jest to baza Ekranis; ta działa w kontenerze i nie jest wystawiona)
EOF
fi

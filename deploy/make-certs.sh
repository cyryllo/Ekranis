#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Wewnętrzne CA i certyfikat HTTPS serwera ekranis.
#
#   ./make-certs.sh --dns ekranis.firma.local --ip 192.168.50.5
#   ./make-certs.sh --dns ekranis.firma.local --ip 192.168.50.5 --renew   # nowy certyfikat serwera, to samo CA
#
# Wynik:
#   deploy/ca/ca.key      klucz CA: nie jest podpinany do żadnego kontenera; trzymaj go w kopii zapasowej
#   deploy/ca/ca.crt      certyfikat CA (oryginał)
#   deploy/certs/ca.crt   kopia certyfikatu CA: trafia do plików enroll i do zaufanych w przeglądarkach IT
#   deploy/certs/server.crt, server.key   certyfikat i klucz serwera (nginx)
#
# Rozszerzenia spełniają ścisłą weryfikację X.509 (Python 3.13+ ją włącza domyślnie).
set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
CA_DIR="$DEPLOY_DIR/ca"
CERT_DIR="$DEPLOY_DIR/certs"
CA_NAME="Ekranis Internal CA"
CA_DAYS=3650
SERVER_DAYS=825
DNS_NAMES=()
IPS=()
RENEW=no

while [ $# -gt 0 ]; do
    case "$1" in
        --dns) DNS_NAMES+=("$2"); shift 2 ;;
        --ip) IPS+=("$2"); shift 2 ;;
        --renew) RENEW=yes; shift ;;
        --ca-name) CA_NAME="$2"; shift 2 ;;
        *) echo "Nieznana opcja: $1" >&2; exit 64 ;;
    esac
done
[ ${#DNS_NAMES[@]} -gt 0 ] || [ ${#IPS[@]} -gt 0 ] || { echo "Podaj co najmniej --dns albo --ip." >&2; exit 64; }

mkdir -p "$CA_DIR" "$CERT_DIR"
chmod 700 "$CA_DIR" "$CERT_DIR"
cd "$CA_DIR"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

if [ -f ca.key ] && [ -f ca.crt ]; then
    echo "== CA istnieje, używam go: $(openssl x509 -in ca.crt -noout -subject)"
else
    [ "$RENEW" = "yes" ] && { echo "Brak CA do odnowienia certyfikatu." >&2; exit 1; }
    echo "== Tworzę CA: $CA_NAME (ważne $CA_DAYS dni)"
    cat > "$TMP/ca.cnf" <<EOF
[req]
distinguished_name = dn
prompt = no
x509_extensions = v3_ca
[dn]
CN = $CA_NAME
[v3_ca]
basicConstraints = critical, CA:TRUE, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
EOF
    openssl req -x509 -new -newkey rsa:4096 -nodes -sha256 -days "$CA_DAYS" \
        -keyout ca.key -out ca.crt -config "$TMP/ca.cnf" 2>/dev/null
    chmod 600 ca.key
fi

SAN=""
for name in "${DNS_NAMES[@]}"; do SAN="${SAN:+$SAN, }DNS:$name"; done
for ip in "${IPS[@]}"; do SAN="${SAN:+$SAN, }IP:$ip"; done
CN="${DNS_NAMES[0]:-${IPS[0]}}"

echo "== Certyfikat serwera dla: $SAN (ważny $SERVER_DAYS dni)"
cat > "$TMP/server.cnf" <<EOF
[req]
distinguished_name = dn
prompt = no
[dn]
CN = $CN
EOF
cat > "$TMP/server.ext" <<EOF
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = $SAN
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid, issuer
EOF
openssl req -new -newkey rsa:2048 -nodes -keyout "$TMP/server.key" -out "$TMP/server.csr" \
    -config "$TMP/server.cnf" 2>/dev/null
openssl x509 -req -in "$TMP/server.csr" -CA ca.crt -CAkey ca.key -CAcreateserial \
    -out "$TMP/server.crt" -days "$SERVER_DAYS" -sha256 -extfile "$TMP/server.ext" 2>/dev/null
openssl verify -CAfile ca.crt "$TMP/server.crt" >/dev/null

chmod 644 ca.crt
install -m 644 ca.crt "$CERT_DIR/ca.crt"
install -m 644 "$TMP/server.crt" "$CERT_DIR/server.crt"
install -m 600 "$TMP/server.key" "$CERT_DIR/server.key"

echo "== Gotowe: $CERT_DIR (dla kontenerów), $CA_DIR (klucz CA)"
openssl x509 -in "$CERT_DIR/server.crt" -noout -subject -enddate
echo
echo "Dalej:"
echo " 1. W deploy/.env: EKRANIS_CA_PEM_FILE=/srv/ekranis/certs/ca.crt (CA trafi do plików enroll)."
echo " 2. docker compose restart nginx app"
echo " 3. ca.crt dodaj do zaufanych na komputerach IT (np. zasadą grupy), żeby przeglądarka nie ostrzegała."
echo " 4. deploy/ca/ca.key nie trafia do kontenerów; kopię zapasową robi backup.sh."

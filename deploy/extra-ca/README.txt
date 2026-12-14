Własne certyfikaty CA (PEM, *.crt) dla kontenerów serwera, np. wewnętrzny serwer SMTP albo firmowa
inspekcja TLS. Dokłada je skrypt startowy obrazu; po zmianie: docker compose up -d --force-recreate.
Wypełnia go install-dev-host.sh certyfikatami zaufanymi przez hosta. Pliki *.crt nie trafiają do repozytorium.

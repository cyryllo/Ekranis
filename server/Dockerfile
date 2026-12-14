# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Paczka agenta ekranów (repozytorium APT /apt/, devices/apt_repo.py): budowana z kodu agenta przy budowie obrazu,
# więc wersja agenta zawsze odpowiada wersji serwera. Kod agenta przychodzi z dodatkowego kontekstu „agent”
# (docker-compose: build.additional_contexts). Paczka jest niezależna od architektury (all), więc ten etap
# zawsze działa na platformie budującej (przy obrazie arm64 bez emulacji).
FROM --platform=$BUILDPLATFORM python:3.12-slim AS agent-deb
COPY --from=agent . /agent
RUN bash /agent/install/build-deb.sh && mkdir /agent-dist && cp /agent/dist/*.deb /agent-dist/

FROM python:3.12-slim

# Dodatkowe zaufane CA przy budowie z kodu (np. firmowa inspekcja TLS dla pip). Pusty katalog niczego
# nie zmienia. W działającym kontenerze CA z hosta dokłada docker-entrypoint.sh (deploy/extra-ca/).
COPY extra-ca/ /usr/local/share/ca-certificates/extra/
RUN update-ca-certificates
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    PIP_CERT=/etc/ssl/certs/ca-certificates.crt

# ffmpeg: odczyt plików i filmy z prezentacji; LibreOffice (bez GUI) i poppler: konwersja PPTX/PDF.
# Czcionki zgodne metrycznie z Office (Carlito=Calibri, Caladea=Cambria, Liberation=Arial/Times/Courier),
# żeby slajdy nie „rozjeżdżały się” po konwersji. gnupg: podpis repozytorium APT agenta.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libreoffice-impress-nogui poppler-utils gnupg \
       fonts-liberation2 fonts-crosextra-carlito fonts-crosextra-caladea fonts-dejavu-core fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

# Dodatkowe czcionki przy budowie z kodu (extra-fonts/: *.ttf, *.otf). W gotowym obrazie czcionki z hosta
# (deploy/extra-fonts/) dokłada docker-entrypoint.sh przy starcie kontenera.
COPY extra-fonts/ /usr/local/share/fonts/extra/
RUN fc-cache -f >/dev/null

WORKDIR /app
COPY requirements.txt .
# Ponowienia: proxy z inspekcją TLS potrafi zerwać połączenie w trakcie pobierania pliku,
# a tego pip sam nie ponawia, więc cała instalacja ma do 5 prób.
RUN for i in 1 2 3 4 5; do \
        pip install --no-cache-dir --retries 10 --timeout 60 -r requirements.txt && exit 0; \
        echo "pip: próba $i nieudana, ponawiam"; sleep 5; \
    done; exit 1

COPY . .
# Tłumaczenia panelu: .po → .mo (własny kompilator w Pythonie, bez programów gettext).
RUN python -m ekranis.i18n compile locale
COPY --from=agent-deb /agent-dist/ /app/agent-dist/
# Wbudowywane w skrypt instalacyjny ekranu pobierany z panelu (devices/install_script.py).
COPY --from=agent-deb /agent/install/install-screen.sh /agent/install/apt-repo.py /app/agent-install/
ENV DJANGO_SETTINGS_MODULE=ekranis.settings \
    PYTHONUNBUFFERED=1 \
    EKRANIS_STATIC_ROOT=/srv/ekranis/static

# Start: własne CA i czcionki z hosta, potem właściwe polecenie (gunicorn, celery, manage.py).
COPY --chmod=0755 docker-entrypoint.sh /usr/local/bin/ekranis-entrypoint
ENTRYPOINT ["ekranis-entrypoint"]

EXPOSE 8000
CMD ["gunicorn", "ekranis.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "300"]

# Ekranis dla programistów

Ten dokument jest dla osób, które zmieniają kod Ekranis: budowa obrazu serwera z kodu, testy, tłumaczenia,
zrzuty ekranu, strona projektu i wydania. Instalacja produkcyjna używa gotowego obrazu z ghcr.io i nie wymaga
niczego z tego dokumentu: [serwer-instalacja.md](serwer-instalacja.md).

## Struktura repozytorium

| Katalog | Zawartość |
| --- | --- |
| `server/` | Django 5.2 + Django REST Framework, Celery + Valkey (zgodny z Redisem), PostgreSQL (lokalnie SQLite); panel na szablonach i HTMX, bez zależności od internetu. Aplikacje: `devices`, `library`, `playlists`, `api`, `notifications`, `panel` |
| `agent/` | agent ekranu (tylko biblioteka standardowa Pythona), usługi systemd, instalator i paczka `.deb` |
| `deploy/` | Docker Compose (db, Valkey jako `redis`, app, worker, beat, nginx), certyfikaty, skrypty hosta: NFS, kopie zapasowe, odtwarzanie |
| `tools/` | zrzuty ekranu do pomocy i README, strona projektu, logo i ikony |
| `.github/workflows/` | testy i obraz serwera (`obraz-serwera.yml`), strona projektu (`strona.yml`) |

## Panel na własnym komputerze

Wystarczy Python 3.12 lub nowszy. Panel startuje z przykładowymi danymi w lokalnej bazie SQLite, bez Dockera:

```bash
cd server
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt     # Windows: .venv\Scripts\python
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo                    # --lang en: dane demo po angielsku
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Logowanie: `admin` / `admin-dev-12345` (administrator) albo `marketing` / `marketing-dev-12345` (operator treści).
Konwersja prezentacji wymaga LibreOffice i ffmpeg, więc działa dopiero w kontenerze.

Agent bez Raspberry Pi i bez mpv, jeden cykl wobec lokalnego serwera:

```bash
cd server && .venv/bin/python manage.py enroll_file --name Dev-TV --out ../agent/dev/var/ekranis-enroll.json
cd ../agent && python -m ekranis_agent --config dev/agent.dev.json --once
```

Ekran testowy na zwykłym Debianie (mpv na monitorze albo w Xvfb): `agent/dev/debian-test/`.

## Testy

```bash
# serwer (z katalogu server/)
.venv/bin/python manage.py test
# agent (z katalogu głównego)
server/.venv/bin/python -m unittest discover -s agent/tests -t agent
# wykonawca kopii zapasowych zlecanych z panelu (działa na hoście)
server/.venv/bin/python -m unittest deploy/host/test_backup_control.py
```

Testy uruchomione przez `manage.py test` są odizolowane od środowiska: Celery wykonuje zadania od razu, poczta
zostaje w pamięci, pliki trafiają do katalogów tymczasowych. Lokalnie baza to SQLite, który nie wyłapuje części
błędów PostgreSQL (np. `select_for_update()` z `select_related` po opcjonalnym kluczu wymaga `of=("self",)`), więc
testy warto puścić też na PostgreSQL w kontenerze. Tam działają również testy z prawdziwym LibreOffice i ffmpeg
(`RealToolsTests`, miniatury, transkodowanie):

```bash
cd deploy
docker compose run --rm -T -v "$PWD/../agent:/agent:ro" app python manage.py test --noinput
```

GitHub Actions (`obraz-serwera.yml`) przy każdym wypchnięciu i pull requeście uruchamia testy serwera na
PostgreSQL, testy agenta i wykonawcy kopii oraz sprawdza kompletność tłumaczeń i migracji. Nazwy padniętych
testów z końcówką śladu pojawiają się jako adnotacje na stronie przebiegu.

## Obraz serwera z kodu

Gotowy obraz `ghcr.io/cyryllo/ekranis-server` buduje GitHub Actions. Żeby uruchomić serwer z własnym kodem,
włącz w `deploy/.env` plik `docker-compose.build.yml`:

```bash
COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml
```

Potem `docker compose up -d --build` buduje obraz `ekranis-server:local` z katalogów `server/` i `agent/`
(jeden obraz dla `app`, `worker` i `beat`). Bez zmiany `.env`, jednorazowo:

```bash
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

Budowa z kodu:

- obraz zawiera paczkę `.deb` agenta zbudowaną z `agent/` (`agent/install/build-deb.sh`), więc wersja agenta
  w repozytorium APT ekranów zawsze odpowiada wersji serwera;
- tłumaczenia `.po` są kompilowane do `.mo` przy budowie (`python -m ekranis.i18n compile locale`);
- `server/extra-ca/*.crt` trafia do obrazu przy budowie, np. CA firmowej inspekcji TLS, przez którą `pip`
  pobiera pakiety (pobieranie ma pętlę ponowień); certyfikaty i czcionki dla działającego kontenera leżą
  w `deploy/extra-ca/` i `deploy/extra-fonts/` (dokłada je `server/docker-entrypoint.sh` przy starcie, także
  w gotowym obrazie).

Serwer od zera z budową z kodu: `install-dev-host.sh --build-from-source` (dopisuje `COMPOSE_FILE` do `.env`).

### Wdrożenie na serwer testowy

Z Windows, po uzupełnieniu `deploy/dev-host.env` (plik lokalny, poza repozytorium: `DEV_HOST`, `DEV_USER`,
opcjonalnie `DEV_DNS_NAME`, `DEV_PROXY`, `DEV_HTTP_PORT`, `DEV_HTTPS_PORT`) i zatwierdzeniu zmian:

```
PS> .\deploy\deploy-dev.ps1                  # pierwszy raz i przy każdej aktualizacji (instalator z --build-from-source)
PS> .\deploy\deploy-dev.ps1 -CodeOnly        # sama aktualizacja kodu i przebudowa obrazu z kodu
PS> .\deploy\deploy-dev.ps1 -NoWebStack      # serwer tylko dla Ekranis: bez Apache/PHP/PostgreSQL, Ekranis na 80/443
```

Ręcznie: `git archive --format=tar.gz -o ekranis.tar.gz HEAD`, na serwerze
`sudo bash deploy/host/sync-code.sh ekranis.tar.gz /opt/ekranis` (rsync z `--delete`: pliki usunięte
w repozytorium znikają, sekrety, certyfikaty, CA i czcionki zostają; `--dry-run` pokazuje zmiany), potem
`cd /opt/ekranis/deploy && sudo docker compose up -d --build`. Samo `tar xzf` nad istniejącym katalogiem
zostawia skasowane pliki.

## Paczka agenta

```bash
agent/install/build-deb.sh                                 # na Linuksie z dpkg-deb: agent/dist/ekranis-agent_<wersja>_all.deb
docker compose exec app python manage.py publish_agent_repo  # odświeżenie repozytorium APT (robi to start kontenera app)
```

Repozytorium APT `/apt/` raz opublikowanej wersji nie zmienia: `apt upgrade` na ekranach wymaga rosnącego
numeru. Przy testach poprawek bez podbicia wersji paczkę instaluje się z `--reinstall`
(`agent/install/install-screen.sh` robi to sam).

## Tłumaczenia

Teksty w kodzie i szablonach są po polsku (`gettext`, `{% translate %}`), tłumaczenia w
`server/locale/<język>/LC_MESSAGES/django.po`. Po zmianie tekstów:

```bash
cd server
.venv/bin/python manage.py update_translations                  # zbiera teksty, aktualizuje .po, kompiluje .mo
.venv/bin/python manage.py update_translations --check          # to samo sprawdza test i CI
.venv/bin/python manage.py update_translations --import nowe.json   # tłumaczenia z pliku JSON
```

Narzędzia są w czystym Pythonie (`server/ekranis/i18n.py`), bez programów gettext. Pomoc po angielsku:
`server/panel/help/en/` (te same pliki i kroki co po polsku), zrzuty `server/panel/static/panel/help/en/`.
Agent ma własny słownik (`agent/ekranis_agent/i18n.py`), skrypty instalacyjne funkcję `msg "polski" "english"`.

## Zrzuty ekranu i strona projektu

```bash
pip install -r tools/requirements-docs.txt          # raz: Playwright (przeglądarka Edge albo Chromium)
server/.venv/bin/python tools/make_help_screenshots.py --assets <katalog ze slajdami i prezentacja.mp4>
server/.venv/bin/python tools/make_help_screenshots.py --lang en       # zrzuty angielskie
server/.venv/bin/python tools/make_diagram.py                           # schemat działania (SVG) do README i strony
server/.venv/bin/python tools/make_site.py                              # strona do _site/
```

Zrzuty powstają na tymczasowej instancji demo (`seed_demo`). Strona projektu
([cyryllo.github.io/Ekranis](https://cyryllo.github.io/Ekranis/)) powstaje z plików pomocy, README i `docs/`;
publikuje ją `strona.yml` po każdej zmianie tych plików. Podgląd: `python -m http.server -d _site 8000`.

## Wersje i wydania

- Jeden numer dla serwera i agenta: `server/ekranis/__init__.py` i `agent/ekranis_agent/__init__.py` (test pilnuje
  zgodności); zmiany opisuje `CHANGELOG.md` w sekcji `## [Nieopublikowane]`.
- Wydanie: podbicie numeru, sekcja `## [X.Y.Z]` w CHANGELOG, tag `vX.Y.Z`. Po wypchnięciu tagu GitHub Actions
  publikuje obraz z tagami `X.Y.Z`, `X.Y` i `latest`; każde wypchnięcie na `main` aktualizuje `edge`. Potem zakłada
  wydanie w GitHub Releases: paczka `ekranis-agent_X.Y.Z_all.deb` z `SHA256SUMS` i opis z sekcji wersji w CHANGELOG
  (`tools/release_notes.py X.Y.Z` pokazuje go lokalnie). Tag niezgodny z numerem w kodzie albo brak sekcji
  w CHANGELOG zatrzymuje wydanie (obraz jest już wtedy opublikowany).

## Licencje

Ekranis jest na licencji AGPL-3.0-only. Nowe pliki z kodem mają nagłówek:

```
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
```

(test `server/ekranis/test_spdx.py`). Nowe zależności muszą mieć licencję zgodną z AGPL i trafiają do
[licencje.md](licencje.md). Programy na licencji GPL (mpv, ffmpeg, LibreOffice) uruchamiamy jako osobne procesy.

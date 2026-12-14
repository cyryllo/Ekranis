# Licencje zależności

Kod Ekranis: **AGPL-3.0-only** (plik [LICENSE](../LICENSE)); pliki źródłowe mają nagłówki
`SPDX-License-Identifier` i `SPDX-FileCopyrightText`.

Zasada: biblioteki importowane przez kod muszą mieć licencję zgodną z AGPL-3.0. Programy na GPL (mpv, ffmpeg,
LibreOffice, poppler) Ekranis uruchamia jako osobne procesy, a usługi (PostgreSQL, Valkey, nginx) działają
w osobnych kontenerach z oficjalnych obrazów.

## Biblioteki Pythona serwera (`server/requirements.txt`)

| Pakiet | Licencja |
| --- | --- |
| Django | BSD-3-Clause |
| djangorestframework | BSD-3-Clause |
| dj-database-url | BSD-2-Clause |
| celery (z kombu, billiard, vine) | BSD-3-Clause |
| redis (klient Redis/Valkey) | MIT |
| psycopg (binary) | LGPL-3.0-or-later |
| gunicorn | MIT |
| Pillow | MIT-CMU (HPND) |

Agent ekranu (`agent/`) używa tylko biblioteki standardowej Pythona (PSF-2.0).

## Dołączone do repozytorium

| Zasób | Licencja | Plik |
| --- | --- | --- |
| HTMX 2.0.4 | 0BSD | `server/panel/static/panel/htmx.min.js` |
| Inter | OFL-1.1 | `server/panel/static/panel/fonts/` (tekst licencji: `OFL-Inter.txt`) |
| Space Grotesk | OFL-1.1 | `server/panel/static/panel/fonts/` (tekst licencji: `OFL-SpaceGrotesk.txt`) |

## Programy w obrazie serwera (osobne procesy, pakiety Debiana)

| Program | Licencja | Do czego |
| --- | --- | --- |
| Python 3.12 (obraz `python:3.12-slim`) | PSF-2.0 | środowisko |
| FFmpeg | GPL-2.0-or-later (kompilacja Debiana) | miniatury, film ze slajdów, zmniejszanie filmów |
| LibreOffice Impress | MPL-2.0 | PPTX/ODP → PDF |
| poppler-utils (`pdftoppm`) | GPL-2.0-only / GPL-3.0-only | PDF → obrazy |
| GnuPG | GPL-3.0-or-later | podpis repozytorium APT agenta |
| Czcionki Liberation 2, Carlito, Caladea, Noto | OFL-1.1 | wierne odwzorowanie prezentacji |
| Czcionki DejaVu | Bitstream Vera / domena publiczna | jw. |

## Usługi w osobnych kontenerach (`deploy/docker-compose.yml`)

| Obraz | Licencja |
| --- | --- |
| `postgres:16` | PostgreSQL License |
| `valkey/valkey:8-alpine` | BSD-3-Clause |
| `nginx:1.27-alpine` | BSD-2-Clause |

Kolejka zadań Celery to [Valkey](https://valkey.io/), zgodny z protokołem Redisa (klient `redis`, adresy
`redis://`). Wcześniej był tu Redis, ale od wersji 7.4 nie ma licencji open source zatwierdzonej przez OSI
(RSALv2/SSPLv1).

## Ekran (paczka `ekranis-agent`, zależności z Debiana/Armbiana)

| Program | Licencja |
| --- | --- |
| mpv | GPL-2.0-or-later (kompilacja Debiana) |
| nfs-common | GPL-2.0-or-later |
| v4l-utils | GPL-2.0-or-later / LGPL-2.1-or-later |
| sudo | ISC |

## Narzędzia do dokumentacji (`tools/requirements-docs.txt`, tylko lokalnie)

| Pakiet | Licencja |
| --- | --- |
| playwright | Apache-2.0 |
| fonttools | MIT |

# Ekranis for developers

This document is for people who change the Ekranis code: building the server image from source, tests, translations,
screenshots, the project site and releases. A production installation uses the ready-made image from ghcr.io and does
not need anything from this document: [server-installation.md](server-installation.md).

Code comments, panel source strings and commit messages are in Polish; English comes from the translation files.

## Repository layout

| Directory | Contents |
| --- | --- |
| `server/` | Django 5.2 + Django REST Framework, Celery + Valkey (Redis compatible), PostgreSQL (SQLite locally); panel built on templates and HTMX, with no dependency on the internet. Apps: `devices`, `library`, `playlists`, `api`, `notifications`, `panel` |
| `agent/` | screen agent (Python standard library only), systemd services, installer and `.deb` package |
| `deploy/` | Docker Compose (db, Valkey as `redis`, app, worker, beat, nginx), certificates, host scripts: NFS, backups, restore |
| `tools/` | screenshots for the help pages and README, project site, logo and icons |
| `.github/workflows/` | tests and server image (`obraz-serwera.yml`), project site (`strona.yml`) |

## Panel on your own computer

Python 3.12 or newer is enough. The panel starts with sample data in a local SQLite database, without Docker:

```bash
cd server
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt     # Windows: .venv\Scripts\python
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo                    # --lang en: demo data in English
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Login: `admin` / `admin-dev-12345` (administrator) or `marketing` / `marketing-dev-12345` (content operator).
Presentation conversion needs LibreOffice and ffmpeg, so it only works in the container.

The agent without a Raspberry Pi and without mpv, one cycle against the local server:

```bash
cd server && .venv/bin/python manage.py enroll_file --name Dev-TV --out ../agent/dev/var/ekranis-enroll.json
cd ../agent && python -m ekranis_agent --config dev/agent.dev.json --once
```

Test screen on plain Debian (mpv on a monitor or in Xvfb): `agent/dev/debian-test/`.

## Tests

```bash
# server (from the server/ directory)
.venv/bin/python manage.py test
# agent (from the repository root)
server/.venv/bin/python -m unittest discover -s agent/tests -t agent
# runner for backups requested from the panel (runs on the host)
server/.venv/bin/python -m unittest deploy/host/test_backup_control.py
```

Tests run through `manage.py test` are isolated from the environment: Celery executes tasks immediately, mail
stays in memory, files go to temporary directories. Locally the database is SQLite, which does not catch some
PostgreSQL errors (e.g. `select_for_update()` with `select_related` over an optional foreign key needs
`of=("self",)`), so it is worth running the tests on PostgreSQL in the container as well. The tests with real
LibreOffice and ffmpeg (`RealToolsTests`, thumbnails, transcoding) also run there:

```bash
cd deploy
docker compose run --rm -T -v "$PWD/../agent:/agent:ro" app python manage.py test --noinput
```

On every push and pull request, GitHub Actions (`obraz-serwera.yml`) runs the server tests on PostgreSQL, the agent
and backup runner tests, and checks that translations and migrations are complete. The names of failed tests, with
the tail of the traceback, appear as annotations on the run page.

## Server image from source

The ready-made image `ghcr.io/cyryllo/ekranis-server` is built by GitHub Actions. To run the server with your own
code, enable the `docker-compose.build.yml` file in `deploy/.env`:

```bash
COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml
```

After that, `docker compose up -d --build` builds the `ekranis-server:local` image from the `server/` and `agent/`
directories (one image for `app`, `worker` and `beat`). Without changing `.env`, as a one-off:

```bash
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

Building from source:

- the image contains the agent `.deb` package built from `agent/` (`agent/install/build-deb.sh`), so the agent
  version in the screens' APT repository always matches the server version;
- the `.po` translations are compiled to `.mo` during the build (`python -m ekranis.i18n compile locale`);
- `server/extra-ca/*.crt` goes into the image at build time, e.g. the CA of a corporate TLS inspection proxy through
  which `pip` downloads packages (downloading has a retry loop); certificates and fonts for the running container
  live in `deploy/extra-ca/` and `deploy/extra-fonts/` (`server/docker-entrypoint.sh` adds them at startup, also
  in the ready-made image).

A server from scratch, built from source: `install-dev-host.sh --build-from-source` (adds `COMPOSE_FILE` to `.env`).

### Deploying to a test server

From Windows, after filling in `deploy/dev-host.env` (a local file, outside the repository: `DEV_HOST`, `DEV_USER`,
optionally `DEV_DNS_NAME`, `DEV_PROXY`, `DEV_HTTP_PORT`, `DEV_HTTPS_PORT`) and committing the changes:

```
PS> .\deploy\deploy-dev.ps1                  # first time and on every update (installer with --build-from-source)
PS> .\deploy\deploy-dev.ps1 -CodeOnly        # code update and image rebuild from source only
PS> .\deploy\deploy-dev.ps1 -NoWebStack      # server dedicated to Ekranis: no Apache/PHP/PostgreSQL, Ekranis on 80/443
```

Manually: `git archive --format=tar.gz -o ekranis.tar.gz HEAD`, on the server
`sudo bash deploy/host/sync-code.sh ekranis.tar.gz /opt/ekranis` (rsync with `--delete`: files deleted in the
repository disappear, secrets, certificates, CA and fonts stay; `--dry-run` shows the changes), then
`cd /opt/ekranis/deploy && sudo docker compose up -d --build`. A plain `tar xzf` over an existing directory
leaves deleted files behind.

## Agent package

```bash
agent/install/build-deb.sh                                 # on Linux with dpkg-deb: agent/dist/ekranis-agent_<version>_all.deb
docker compose exec app python manage.py publish_agent_repo  # refresh the APT repository (the app container does this on start)
```

The `/apt/` APT repository never changes a version once it has been published: `apt upgrade` on the screens needs an
increasing number. When testing fixes without bumping the version, the package is installed with `--reinstall`
(`agent/install/install-screen.sh` does this itself).

## Translations

Strings in the code and templates are in Polish (`gettext`, `{% translate %}`), translations are in
`server/locale/<language>/LC_MESSAGES/django.po`. After changing strings:

```bash
cd server
.venv/bin/python manage.py update_translations                  # collects strings, updates .po, compiles .mo
.venv/bin/python manage.py update_translations --check          # the same check run by the test and CI
.venv/bin/python manage.py update_translations --import nowe.json   # translations from a JSON file
```

The tools are pure Python (`server/ekranis/i18n.py`), with no gettext programs. Help in English:
`server/panel/help/en/` (the same files and steps as in Polish), screenshots in `server/panel/static/panel/help/en/`.
The agent has its own dictionary (`agent/ekranis_agent/i18n.py`), the installation scripts a `msg "polski" "english"`
function.

## Screenshots and project site

```bash
pip install -r tools/requirements-docs.txt          # once: Playwright (Edge or Chromium browser)
server/.venv/bin/python tools/make_help_screenshots.py --assets <dir with slides and prezentacja.mp4>
server/.venv/bin/python tools/make_help_screenshots.py --lang en       # English screenshots
server/.venv/bin/python tools/make_diagram.py                           # how-it-works diagram (SVG) for README and site
server/.venv/bin/python tools/make_site.py                              # site into _site/
```

Screenshots are taken on a temporary demo instance (`seed_demo`). The project site
([cyryllo.github.io/Ekranis](https://cyryllo.github.io/Ekranis/)) is generated from the help files, README and `docs/`;
`strona.yml` publishes it after every change to those files. Preview: `python -m http.server -d _site 8000`.

## Versions and releases

- One number for the server and the agent: `server/ekranis/__init__.py` and `agent/ekranis_agent/__init__.py` (a test
  checks that they match); changes are described in `CHANGELOG.md` under the `## [Nieopublikowane]` (unreleased)
  section.
- Release: bump the number, add a `## [X.Y.Z]` section to the CHANGELOG, tag `vX.Y.Z`. After the tag is pushed,
  GitHub Actions publishes the image with the tags `X.Y.Z`, `X.Y` and `latest`; every push to `main` updates `edge`.
  It then creates a GitHub Release: the `ekranis-agent_X.Y.Z_all.deb` package with `SHA256SUMS` and the description
  from the version's CHANGELOG section (`tools/release_notes.py X.Y.Z` shows it locally). A tag that does not match the
  version in the code, or a missing CHANGELOG section, stops the release (the image is already published by then).

## Licenses

Ekranis is licensed under AGPL-3.0-only. New code files have the header:

```
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
```

(test `server/ekranis/test_spdx.py`). New dependencies must have an AGPL-compatible license and are listed in
[licencje.md](../licencje.md) (in Polish). Programs licensed under the GPL (mpv, ffmpeg, LibreOffice) are run as
separate processes.

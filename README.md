**Polski** | [English](README.en.md) | [Strona i instrukcja](https://cyryllo.github.io/Ekranis/)

<img src="server/panel/static/panel/brand/ekranis-logo.svg" alt="Ekranis" height="64">

# Ekranis: ekrany informacyjne pod jedną kontrolą

Ekranis to darmowy system do zarządzania ekranami informacyjnymi (digital signage) w firmie, szkole czy urzędzie.
Z jednego panelu w przeglądarce wgrywasz filmy, obrazy i prezentacje, układasz je w playlisty, planujesz, co
i kiedy ma grać na których ekranach, i widzisz, czy każdy ekran działa. Ekranami są tanie komputery Raspberry Pi
podłączone do telewizorów albo monitorów.

Całość działa w Twojej sieci, bez chmury, abonamentu i kont w zewnętrznych usługach.

![Pulpit: stan wszystkich ekranów ze zrzutem tego, co pokazują](docs/zrzuty/pulpit.png)

> **Stan projektu:** wersja 0.9.4, przed pierwszym wydaniem 1.0. Serwer i agent działają na serwerze testowym
> z Debianem, na ekranie testowym i na Raspberry Pi 5 z Armbianem (testy w toku). Panel jest po polsku i po angielsku.
> Zmiany w kolejnych wersjach: [CHANGELOG.md](CHANGELOG.md).
>
> Potrzebujesz tylko **jednego** ekranu? Zobacz młodszego brata, **[Ekranis Solo](https://github.com/cyryllo/Ekranis-solo)**:
> kiosk na jeden ekran z panelem WWW na urządzeniu, interfejsy dotykowe w HTML, gotowy pakiet `.deb`.

## Co potrafi

**Treści**
- Biblioteka mediów: wideo (MP4, MOV, MKV, WEBM), obrazy (JPG, PNG, GIF, WEBP), foldery, tagi, daty ważności
  („ważne do”), miniatury i podgląd w przeglądarce.
- Prezentacje PowerPoint, LibreOffice i PDF zamieniane automatycznie na film MP4 albo osobne slajdy. Czas slajdu
  i tryb można później zmienić bez ponownego wgrywania.
- Playlisty z kolejnością i czasem wyświetlania każdego obrazu.
- Tygodniowy harmonogram z priorytetami: osobno dla grup ekranów (z dziedziczeniem w podgrupach) albo pojedynczych
  ekranów, z godzinami, dniami tygodnia i okresem obowiązywania.

**Ekrany**
- Dodawanie ekranu skryptem instalacyjnym z panelu (jednorazowy klucz w środku); nowy ekran czeka na akceptację.
- Aktualizacje agenta z repozytorium APT na serwerze: przyciskiem w panelu albo `apt upgrade`, bez internetu;
  wycofanie ekranu jednym przyciskiem (ekran sam się odinstalowuje).
- Grupy i podgrupy (np. firma → budynek → recepcja).
- Godziny pracy: poza nimi ekran jest wygaszany (telewizor w stan czuwania przez HDMI-CEC albo monitor bez sygnału).
- Ekran gra z lokalnej kopii plików, więc awaria sieci albo serwera go nie gasi.
- Polecenia zdalne: przeładowanie playlisty, synchronizacja, restart odtwarzacza i urządzenia, wygaszenie.

**Monitoring i administracja**
- Stan każdego ekranu na żywo: online/offline, odłączony kabel HDMI, zawieszony obraz, synchronizacja,
  zrzut tego, co jest na ekranie.
- Powiadomienia e-mail o awariach, z wyciszaniem na czas prac.
- Role: administrator i operator treści; operatora można ograniczyć do wybranych grup ekranów.
- Dziennik zmian (kto, co i kiedy zmienił).
- Kopie zapasowe uruchamiane i przywracane z panelu, z wysyłką na NAS (udział SMB albo rsync przez SSH).
- Pomoc w panelu: instrukcje krok po kroku ze zrzutami ekranu.

<table>
<tr>
<td width="50%"><img src="docs/zrzuty/biblioteka.png" alt="Biblioteka mediów"><br><sub>Biblioteka mediów: wgrywanie plików i prezentacji</sub></td>
<td width="50%"><img src="docs/zrzuty/playlista.png" alt="Edytor playlisty"><br><sub>Playlista: kolejność i czas wyświetlania</sub></td>
</tr>
<tr>
<td><img src="docs/zrzuty/harmonogram.png" alt="Harmonogram tygodnia"><br><sub>Harmonogram tygodnia dla grupy ekranów</sub></td>
<td><img src="docs/zrzuty/urzadzenie.png" alt="Strona ekranu"><br><sub>Ekran: co gra teraz, zrzut, stan i polecenia</sub></td>
</tr>
</table>

## Jak to działa

```mermaid
flowchart LR
    admin["Przeglądarka<br/>(panel WWW)"] -- HTTPS --> server
    subgraph server["Serwer (Linux + Docker)"]
        app["Panel i API<br/>Django"] --- worker["Konwersje<br/>LibreOffice, ffmpeg"]
        app --- db[("PostgreSQL")]
    end
    server -- "HTTPS: manifest, raporty, polecenia" --- pi
    server -. "NFS tylko do odczytu<br/>(zapasowo HTTPS): pliki" .-> pi
    subgraph pi["Ekran (Raspberry Pi)"]
        agent["Agent Ekranis"] --> cache[("Lokalna kopia<br/>plików")] --> mpv["mpv"]
    end
    mpv -- HDMI --> tv["Telewizor<br/>albo monitor"]
```

- **Serwer** wylicza dla każdego ekranu manifest: co ma grać, kiedy i w jakich plikach (sumy sha256).
- **Agent** na ekranie co minutę wysyła raport o stanie, pobiera manifest i polecenia, ściąga brakujące pliki
  do lokalnej kopii i dopiero gdy ma komplet, przełącza odtwarzacz na nową playlistę.
- Pliki płyną po NFS (tylko do odczytu, osobny dostęp dla każdego adresu IP ekranu), a gdy NFS nie działa, po HTTPS.
- Agent korzysta wyłącznie z biblioteki standardowej Pythona; obraz wyświetla [mpv](https://mpv.io/).

Pełny opis architektury i decyzji projektowych: [docs/koncepcja-ekranis.md](docs/koncepcja-ekranis.md).

## Wymagania

| | |
| --- | --- |
| **Serwer** | Linux (Debian 12/13 albo Ubuntu 24.04) z Dockerem; na 20–30 ekranów: 4–8 vCPU, 8 GB RAM, dysk ok. 2× rozmiar biblioteki mediów |
| **Ekran** | Raspberry Pi z [Armbianem](https://www.armbian.com/) (albo inny komputer z Debianem) z kontem `admin`, telewizor lub monitor, sieć przewodowa |
| **Sieć** | serwer i ekrany w jednej sieci wewnętrznej; serwer NTP (ekrany i serwer muszą mieć ten sam czas) |

## Szybki start

### 1. Obejrzyj panel na własnym komputerze (5 minut)

Wystarczy Python 3.12 lub nowszy. Panel ruszy z przykładowymi danymi (ekrany w różnych stanach, materiały, playlisty,
harmonogram) w lokalnej bazie SQLite, bez Dockera i bez prawdziwych ekranów.

```bash
git clone https://github.com/cyryllo/Ekranis.git ekranis
cd ekranis/server
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt     # Windows: .venv\Scripts\python
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Otwórz http://127.0.0.1:8000/panel/ i zaloguj się jako `admin` / `admin-dev-12345` (administrator) albo
`marketing` / `marketing-dev-12345` (operator treści). Konwersja prezentacji wymaga LibreOffice i ffmpeg, więc
w tym trybie jej nie sprawdzisz; zadziała na serwerze w Dockerze.

### 2. Postaw serwer

Na czystym Debianie skopiuj repozytorium do `/opt/ekranis` i uruchom instalator. Zainstaluje Dockera,
NFS, NTP, wygeneruje hasła i certyfikaty HTTPS (wewnętrzny urząd certyfikacji), ustawi kopie zapasowe
i uruchomi kontenery:

```bash
sudo git clone https://github.com/cyryllo/Ekranis.git /opt/ekranis
sudo bash /opt/ekranis/deploy/host/install-dev-host.sh --no-web-stack --ip <IP_SERWERA>
sudo docker compose -f /opt/ekranis/deploy/docker-compose.yml exec app python manage.py createsuperuser
```

Panel: `https://<IP_SERWERA>/panel/`. Bez `--no-web-stack` instalator stawia też na hoście Apache, PHP
i PostgreSQL (dla innych aplikacji), a Ekranis przechodzi na porty 8443/8080.

Gotowy obraz serwera (amd64, arm64) jest w GitHub Container Registry: `ghcr.io/cyryllo/ekranis-server`.
Żeby go używać zamiast budować, ustaw w `deploy/.env` `EKRANIS_IMAGE=ghcr.io/cyryllo/ekranis-server:latest`
i uruchom `docker compose pull && docker compose up -d`.

Instalacja krok po kroku, zapora, kopie zapasowe, odtwarzanie i aktualizacje:
[docs/serwer-instalacja.md](docs/serwer-instalacja.md).

### 3. Dodaj pierwszy ekran

1. W panelu: **Dodaj urządzenie** → nazwa, grupa, obrót → **Pobierz skrypt** (`ekranis-install-<nazwa>.sh`).
2. Skopiuj skrypt na ekran: Raspberry Pi albo inny komputer z Armbianem lub Debianem, z kontem `admin`
   (tworzy się je przy pierwszym uruchomieniu systemu) i siecią po kablu.
3. Na ekranie:

   ```bash
   sudo bash ekranis-install-<nazwa>.sh --no-wifi
   ```

   Skrypt dopisuje repozytorium agenta z serwera i instaluje agenta z odtwarzaczem mpv. Bez dostępu do serwera
   w czasie instalacji: plik rejestracyjny i paczka `https://<IP_SERWERA>/apt/ekranis-agent_<wersja>_all.deb`
   (opis w kreatorze).

4. Po minucie ekran pojawia się w panelu jako oczekujący. Zaakceptuj go, a zacznie grać playlistę zaplanowaną
   dla jego grupy.

Aktualizacja ekranów po aktualizacji serwera: przycisk **Aktualizuj agenta** w panelu albo
`sudo apt update && sudo apt upgrade` na ekranie. Szczegóły i lista kontrolna:
[docs/test-na-pi.md](docs/test-na-pi.md), diagnostyka na ekranie: `sudo /opt/ekranis-agent/install/diagnose.sh`.

## Dokumentacja

| Dla kogo | Gdzie |
| --- | --- |
| Użytkownicy panelu | instrukcje w panelu (**Pomoc**, lewy dolny róg) i na stronie [cyryllo.github.io/Ekranis](https://cyryllo.github.io/Ekranis/instrukcja/); źródła: [server/panel/help/](server/panel/help/README.md) |
| Administrator serwera | [docs/serwer-instalacja.md](docs/serwer-instalacja.md) |
| Instalacja ekranu | [docs/test-na-pi.md](docs/test-na-pi.md) |
| Architektura | [docs/koncepcja-ekranis.md](docs/koncepcja-ekranis.md) |
| Plany | [docs/todo.md](docs/todo.md) |

## Rozwój

| Katalog | Zawartość |
| --- | --- |
| `server/` | Django 5.2 + Django REST Framework, Celery + Valkey (zgodny z Redisem), PostgreSQL (lokalnie SQLite); panel na szablonach i [HTMX](https://htmx.org/), bez zależności od internetu |
| `agent/` | agent ekranu (tylko biblioteka standardowa Pythona), usługi systemd, instalator i paczka `.deb` |
| `deploy/` | Docker Compose (db, Valkey jako `redis`, app, worker, beat, nginx), certyfikaty, skrypty hosta: NFS, kopie zapasowe, odtwarzanie |
| `tools/` | zrzuty ekranu do pomocy i README, logo i ikony |

```bash
# testy serwera (z katalogu server/)
.venv/bin/python manage.py test
# testy agenta (z katalogu głównego)
server/.venv/bin/python -m unittest discover -s agent/tests -t agent
# agent bez Raspberry Pi i bez mpv: jeden cykl wobec lokalnego serwera
cd server && .venv/bin/python manage.py enroll_file --name Dev-TV --out ../agent/dev/var/ekranis-enroll.json
cd ../agent && python -m ekranis_agent --config dev/agent.dev.json --once
```

Testy konwersji z prawdziwym LibreOffice i ffmpeg uruchamiają się tylko tam, gdzie są te programy, np. w kontenerze:
`docker compose run --rm app python manage.py test` (z katalogu `deploy/`).

Zgłoszenia błędów i propozycje zmian są mile widziane. Zależności muszą mieć licencję zgodną z AGPL; programy na
licencji GPL (mpv, ffmpeg, LibreOffice) są uruchamiane jako osobne procesy.

## Licencja

Copyright (C) 2026 Cyryl Sochacki

Ten program jest wolnym oprogramowaniem: możesz go rozpowszechniać i modyfikować na warunkach
[GNU Affero General Public License](LICENSE) w wersji 3 (AGPL-3.0-only), opublikowanej przez Free Software Foundation.

Program jest rozpowszechniany bez jakiejkolwiek gwarancji, nawet domyślnej gwarancji przydatności handlowej
albo przydatności do określonego celu. Szczegóły w pliku [LICENSE](LICENSE).

AGPL obejmuje także używanie przez sieć: kto udostępnia zmodyfikowaną wersję panelu innym użytkownikom,
musi im udostępnić jej kod źródłowy.

Dołączone zasoby mają własne licencje:
- czcionki Inter i Space Grotesk: SIL Open Font License 1.1 (`server/panel/static/panel/fonts/`);
- HTMX: licencja Zero-Clause BSD (`server/panel/static/panel/htmx.min.js`).

Licencje wszystkich zależności (biblioteki, programy w obrazie, usługi, paczki na ekranie): [docs/licencje.md](docs/licencje.md).

---

**In English:** Ekranis is a self-hosted digital signage system: a Django web panel to manage media (including
PowerPoint/PDF conversion), playlists, weekly schedules and monitoring for screens running on Raspberry Pi with mpv.
Files are distributed over read-only NFS with HTTPS fallback and played from a local cache. The user interface
and documentation are currently in Polish only. License: AGPL-3.0-only.

# Dziennik zmian

Najważniejsze zmiany w kolejnych wersjach Ekranis. Numery wersji: `główna.pomniejsza.poprawka`
([Semantic Versioning](https://semver.org/lang/pl/)); serwer i agent ekranu mają zawsze ten sam numer.
Do wersji 1.0 projekt jest w fazie testów.

## [Nieopublikowane]

### Agent ekranu
- Usunięta obsługa poprzedniego rozwiązania (opcja `--replace-legacy`, `EKRANIS_REPLACE_LEGACY`, wykrywanie
  `prezentacja.service`): ekrany instaluje się na czystym systemie. Instalator, skrypt z panelu, kreator, pomoc
  i dokumentacja bez odniesień do starego skryptu.

### Pomoc
- Angielski zrzut karty „Prezentacja źródłowa” (`prezentacje-zmiana.png`); pomoc po angielsku pokazywała dotąd polski.

## [0.9.7] – 2026-12-18

Podpowiedzi „?” w panelu prowadzące do pomocy, testy w zbudowanym obrazie serwera, instalacja ekranu z gotowej
paczki `.deb` i przykład reguł zapory w dokumentacji.

### Panel
- Podpowiedzi „?” przy trudniejszych polach i sekcjach (harmonogram i priorytety, prezentacje, daty ważności, godziny
  pracy, ustawienia ekranu, dodawanie ekranów, użytkownicy, poczta, kopia na NAS): link do właściwego rozdziału pomocy
  w nowej karcie, w języku panelu.

### Budowanie i dystrybucja
- CI uruchamia testy także w zbudowanym obrazie serwera (prawdziwe LibreOffice, ffmpeg, gpg), przed publikacją obrazu.

### Dokumentacja
- Instalacja ekranu z paczki `.deb`: gotowa paczka z serwera (`/apt/`) albo z GitHub Releases zamiast budowania jej
  na Pi z kodu; skrypt z paczki (`/opt/ekranis-agent/install/install-screen.sh`) do wyłączenia Wi-Fi i starego skryptu.
- Instalacja serwera: przykład reguł zapory w łańcuchu `DOCKER-USER` (porty Ekranis tylko z wybranych sieci,
  dopasowanie po porcie oryginalnym, uruchamianie przy starcie). Zaporę ustawia administrator, Ekranis jej nie zmienia.

## [0.9.6] – 2026-12-18

Tryb za reverse proxy, strona projektu i dokumentacja po angielsku, zmiana hasła w panelu („Moje konto”),
sprzątanie magazynu plików, wydania w GitHub Releases z paczką agenta.

### Serwer
- Tryb za zewnętrznym reverse proxy (Nginx Proxy Manager, Apache, nginx, Caddy), które obsługuje HTTPS i certyfikat:
  `COMPOSE_FILE=docker-compose.yml:docker-compose.proxy.yml`, wbudowany nginx słucha wtedy tylko HTTP
  (`EKRANIS_HTTP_BIND`, `EKRANIS_HTTP_PORT`). Adres ekranu (potrzebny do eksportu NFS) przyjmowany z `X-Forwarded-For`
  tylko od zaufanego proxy (`EKRANIS_TRUSTED_PROXY`).
- Sprzątanie magazynu: pliki usuniętych materiałów (oryginał, miniatura, wersje pod profile wyświetlania, źródło
  prezentacji) oraz pozostałości przerwanego wgrywania worker kasuje sam co 6 godzin, po
  `EKRANIS_ORPHAN_GRACE_HOURS` (domyślnie 48) godzinach bez użycia. Podgląd: `manage.py cleanup_storage --dry-run`.
  Przy pustej bibliotece i pełnym magazynie (np. zła baza po odtworzeniu) niczego nie usuwa.
- `EKRANIS_NFS_HOST`: adres serwera NFS dla ekranów, gdy nazwa z `EKRANIS_PUBLIC_URL` wskazuje na proxy na innej maszynie.

- Polecenia `manage.py` (`enroll_file`, `import_media`, `make_thumbnails`, `prepare_renditions`, `check_alerts`,
  `publish_agent_repo`, `seed_demo`) piszą w języku serwera (`EKRANIS_LANGUAGE`); opcje mają też angielskie nazwy
  (`--playlist`, `--group`, `--device`, `--priority`, `--all`, `--retry`), polskie działają dalej.
- Skrypty kopii zapasowych na hoście (`backup.sh`, `restore-db.sh`) piszą w języku serwera; przy odtwarzaniu
  potwierdzenie `TAK` albo `YES`.

### Panel
- Strona **Moje konto** (kliknięcie loginu w lewym dolnym rogu): zmiana własnego hasła po podaniu obecnego. Administrator
  ustawia nowe hasło innym użytkownikom w **Ustawienia → Użytkownicy i role** („Ustaw hasło”). Obie zmiany trafiają do
  dziennika zmian.
- Strona materiału: sekcja **Gdzie jest używany** z playlistami i ich wpisami w harmonogramie (ekran albo grupa, dni,
  godziny) oraz wyjaśnieniem, że przed usunięciem trzeba usunąć materiał z playlist; komunikat przy próbie usunięcia
  wymienia te playlisty.
- Komunikaty kopii zapasowych z hosta (stan, dziennik ostatniej kopii, test kopii poza serwerem) wyświetlane w języku
  użytkownika.
- Dziennik zdarzeń: wpis o wyrejestrowaniu ekranu (ekran sam odinstalował agenta) ma tłumaczenie.

### Agent ekranu
- Agent i repozytorium APT na ekranie ufają urzędom systemowym oraz dodatkowo CA z pliku rejestracyjnego (dotąd tylko
  temu CA). Działa więc certyfikat publiczny (Let's Encrypt) albo firmowy na proxy.
- `install-screen.sh --help` i `uninstall.sh --help` po angielsku, gdy system ekranu nie jest polski.

### Budowanie i dystrybucja
- Tag `vX.Y.Z` zakłada wydanie w GitHub Releases: paczka agenta `.deb` z sumą SHA-256 i opis z CHANGELOG
  (`tools/release_notes.py`); tag niezgodny z numerem w kodzie zatrzymuje wydanie.

### Dokumentacja
- Strona projektu także po angielsku ([cyryllo.github.io/Ekranis/en/](https://cyryllo.github.io/Ekranis/en/)): instrukcja
  użytkownika, instalacja serwera i ekranu, dokument dla programistów (`docs/en/`); przełącznik języka na każdej stronie.
- Zalecany system ekranu: Armbian (Minimal, na Debianie).
- README (polskie i angielskie) skrócone do podstaw: co to jest, co potrafi, jak działa, jak zacząć; szczegóły na stronie
  projektu. Schemat działania jako grafika SVG po polsku i po angielsku (`docs/zrzuty/schemat.svg`,
  `tools/make_diagram.py`), ta sama na stronie głównej projektu.
- Instalacja serwera: certyfikat HTTPS najlepiej przez reverse proxy; kroki dla Nginx Proxy Manager, przykładowe
  konfiguracje Apache, nginx i Caddy, Let's Encrypt w sieci wewnętrznej (wyzwanie DNS). Wbudowane CA zostaje jako
  najprostsza droga.

## [0.9.5] – 2026-12-14

Panel, pomoc, e-maile i agent po angielsku; gotowy obraz serwera w ghcr.io (instalacja bez budowania);
strona projektu z instrukcją użytkownika.

### Dokumentacja
- Strona projektu [cyryllo.github.io/Ekranis](https://cyryllo.github.io/Ekranis/): opis, zrzuty, instrukcja użytkownika
  (te same tematy co pomoc w panelu, z wyszukiwarką), instalacja serwera i ekranu. Buduje ją
  `tools/make_site.py` z plików pomocy, README i `docs/`; publikuje GitHub Actions (`strona.yml`).

### Serwer
- Gotowy obraz serwera w GitHub Container Registry: `ghcr.io/cyryllo/ekranis-server` (amd64 i arm64), budowany
  przez GitHub Actions po testach (serwer na PostgreSQL, agent, tłumaczenia, migracje). Tagi: wersja z wydania,
  `latest`, `edge` (gałąź `main`).
- **Instalacja i aktualizacja tylko z gotowego obrazu**: `docker compose pull && docker compose up -d`, bez budowania
  na serwerze. Wersję można przypiąć w `deploy/.env` (`EKRANIS_IMAGE=ghcr.io/cyryllo/ekranis-server:X.Y.Z`).
  Budowa z kodu przeszła do `deploy/docker-compose.build.yml` (`COMPOSE_FILE` w `.env`,
  `install-dev-host.sh --build-from-source`), opis dla programistów w `docs/rozwoj.md`.
- Własne certyfikaty CA i czcionki bez przebudowy obrazu: pliki w `deploy/extra-ca/` i `deploy/extra-fonts/`,
  kontenery dokładają je przy starcie; są też w kopii zapasowej konfiguracji. **Przy aktualizacji** serwera
  budowanego dotąd z kodu: certyfikaty z `server/extra-ca/` i czcionki z `server/extra-fonts/` przenieś do
  `deploy/extra-ca/` i `deploy/extra-fonts/` (`install-dev-host.sh` robi to sam dla CA hosta).

### Panel
- Panel po angielsku: przełącznik języka (PL/EN) w menu i na stronie logowania, wybór zapisuje się na koncie
  użytkownika. Strona logowania bez wyboru używa języka przeglądarki. Język domyślny serwera (dla nowych
  użytkowników i e-maili z alertami) ustawia `EKRANIS_LANGUAGE` (`pl` albo `en`, domyślnie `pl`).
- Tłumaczenia w plikach `server/locale/<język>/LC_MESSAGES/django.po`; `manage.py update_translations` zbiera nowe
  teksty z kodu i szablonów, test pilnuje, żeby żaden tekst nie został bez tłumaczenia.
- Pomoc w panelu po angielsku (`server/panel/help/en/`), te same tematy i kroki; zrzuty ekranu w wersji
  angielskiej, a gdy jakiegoś brak, pokazuje się polski. Komunikaty zdarzeń ekranów i alerty zapisują się
  w języku domyślnym serwera.
- Agent ekranu i skrypty instalacyjne też mówią po angielsku: agent bierze język z serwera (albo z klucza
  `language` w `agent.json`), skrypty z `EKRANIS_LANG` (`pl`/`en`) albo z `LANG`; skrypt instalacyjny z panelu
  ustawia domyślnie język serwera.
- Strona logowania: przełącznik języka i stopka pod formularzem; nazwa i wersja w stopce znów widoczne.
  Wzór CSV do dodawania wielu ekranów pobiera się w języku użytkownika (`name;group;rotation`).

### Ekrany
- Filmy większe niż 1920×1080 (np. 4K) serwer sam zmniejsza do 1080p (H.264) zaraz po wgraniu; ekran dostaje
  mniejszą wersję, a filmy, które się mieszczą, nadal w oryginale. Raspberry Pi 5 dekoduje filmy programowo,
  więc 4K grałoby nierówno. Orientacja nie ma znaczenia (film pionowy 1080×1920 się mieści), obrót z telefonu
  jest uwzględniany.
- Profile wyświetlania działają: domyślny **1080p** tworzy się sam, w Ustawieniach można dodać własny (np. 4K
  dla mocniejszego odtwarzacza, kodek H.264 albo HEVC), ustawić go jako domyślny albo wybrać dla jednego ekranu.
  Nowy profil przygotowuje wersje filmów z biblioteki w tle; do tego czasu i przy błędzie ekran gra oryginał.
  Lista profili pokazuje liczbę ekranów, przygotowanych wersji i błędów (przycisk „Ponów”), strona materiału
  przygotowane wersje.
- Istniejące filmy dostają wersje automatycznie przy starcie serwera (`manage.py prepare_renditions`,
  z `--ponow` ponawia błędne). Z profilu zniknęły nieużywane pola „obrót” i „przygotowuj pliki”.

### Serwer
- Kolejka zadań na Valkey 8 (BSD-3) zamiast Redisa: Redis od wersji 7.4 nie ma licencji open source. Valkey jest
  zgodny z Redisem, więc ustawienia (`EKRANIS_REDIS_URL`, usługa `redis`) się nie zmieniają; przy aktualizacji
  `docker compose up -d` pobiera nowy obraz. Kolejka nie przechowuje trwałych danych.

### Publikacja
- Kod źródłowy na GitHubie: https://github.com/cyryllo/Ekranis (wersja testowa przed 1.0). Link „Kod źródłowy” w stopce panelu
  domyślnie prowadzi tam (zmieniona wersja ustawia własny adres w `EKRANIS_SOURCE_URL`).
- Nagłówki licencji SPDX w plikach z kodem (test pilnuje nowych) i lista licencji zależności `docs/licencje.md`.

## [0.9.4] – 2026-12-03

Samoczynne odświeżanie panelu i poprawka fałszywych alertów o zamrożeniu.

### Panel
- Pulpit, lista ekranów, strona ekranu, alerty i harmonogram odświeżają się same co minutę (bez przeładowania
  całej strony). Odświeżanie czeka, gdy ktoś coś wpisuje albo zaznacza, kursor jest w polu, otwarte jest okno
  albo karta jest w tle; po wygaśnięciu sesji przestaje. Wskaźnik w rogu z przyciskiem wyłączenia (zapamiętany
  w przeglądarce). Formularze (wpis harmonogramu, playlisty, ustawienia) się nie odświeżają.

### Ekrany
- Repozytorium APT: raz opublikowana wersja agenta się nie zmienia. Przebudowa obrazu bez podbicia numeru nie
  podmienia już paczki (inna suma kontrolna psułaby pobieranie na ekranach), tylko zapisuje ostrzeżenie w logu.
- Poprawka: fałszywe, minutowe alerty „Obraz zamrożony” przy obrazach. mpv podaje dla obrazu pozycję 0.0, więc
  ten sam obraz w kolejnym obiegu playlisty wyglądał jak stojący film. Agent nie ocenia już czasu przy obrazach,
  a serwer ignoruje zamrożenie dla plików obrazów (działa też ze starszymi agentami).

## [0.9.3] – 2026-12-02

Prostsza instalacja i aktualizacja ekranów z panelu.

### Ekrany
- Skrypt instalacyjny z kreatora „Dodaj urządzenie” (`ekranis-install-<nazwa>.sh`): plik rejestracyjny, CA i NFS
  w środku, instaluje agenta z repozytorium serwera (`sudo bash ekranis-install-<nazwa>.sh --no-wifi`), bez noszenia
  paczki `.deb`. W paczce ZIP z CSV obok każdego pliku rejestracyjnego. `install-screen.sh` bez `--deb` instaluje
  z repozytorium.
- Przycisk „Aktualizuj agenta do X” na stronie ekranu i akcja zbiorcza na liście: ekran aktualizuje agenta
  z repozytorium serwera (`update-agent.sh`, tylko źródło Ekranis i tylko paczka agenta).
- Lista ekranów: starsza wersja agenta wyróżniona („0.9.2 → 0.9.3”), filtr „Starszy agent”; na stronie ekranu
  „dostępna X”.

## [0.9.2] – 2026-12-02

Aktualizacja ekranów przez repozytorium APT na serwerze.

### Ekrany
- Repozytorium APT agenta na serwerze (`https://<serwer>/apt/`): obraz serwera buduje paczkę agenta w tej samej
  wersji, panel przy starcie publikuje ją podpisaną kluczem GPG (`deploy/apt-key/`, w kopii zapasowej; w obrazie
  doszedł `gnupg`). Instalacja agenta sama dopisuje repozytorium, więc ekrany aktualizuje się przez
  `apt update && apt upgrade`, bez dostępu do internetu. Serwer trzyma trzy ostatnie wersje agenta.

## [0.9.1] – 2026-12-02

Poprawki z testów na Raspberry Pi 5 (T1–T19, T21, T23, T24 zaliczone).

### Ekrany
- Poprawka: obrót zmieniony w panelu w trakcie grania znikał przy następnym pliku (mpv z `--reset-on-next-file`);
  obrót idzie teraz jako opcja każdej pozycji playlisty.
- Odtwarzacz zatrzymany przy wygaszaniu nie jest już oznaczany jako „failed” (mpv kończy się wtedy kodem 4).
- HDMI-CEC przez każde złącze (`/dev/cec*`, Pi 5 ma osobne dla HDMI0 i HDMI1), nie tylko `/dev/cec0`.
- Paczka agenta wymaga `v4l-utils` (`cec-ctl`: usypianie i budzenie telewizora); Armbian minimal go nie ma.
- `install-screen.sh` przy tej samej wersji paczki instaluje ją ponownie (`--reinstall`), żeby poprawki docierały.

## [0.9.0] – 2026-12-02

Pierwsze testy na Raspberry Pi 5 z Armbianem: rejestracja, akceptacja, NFS i odtwarzanie działają.

### Harmonogram
- Ostrzeżenie przy zapisie wpisu i w kalendarzu, gdy inny wpis z tym samym priorytetem obowiązuje
  w tym samym czasie na tych samych ekranach (przy remisie gra wpis dodany wcześniej); opis w pomocy.
- Godziny pracy ekranów (grupy i urządzenia) można edytować: przycisk **Edytuj** przy oknie wypełnia formularz
  jego dniami i godzinami, zmiana trafia do dziennika zmian jako „przed → po”.
- Nowy wybór godziny (harmonogram, godziny pracy, cisza powiadomień): pole tekstowe z listą co 15 minut zamiast pola
  przeglądarki; rozumie wpisy typu `7`, `730`, `7.30` (→ 07:30), działa z klawiatury (strzałki, Enter, Esc) i bez
  JavaScriptu (serwer rozumie te same wpisy).

### Ekrany
- Wycofanie ekranu: w panelu **Wycofaj ekran** (agent sam się odinstalowuje i znika z panelu razem ze swoimi
  wpisami) albo **Usuń z panelu bez czekania**; na Pi polecenie `sudo ekranis-uninstall` (`--offline` bez serwera).
  Usuwany jest też wpis NFS z `/etc/fstab`; mpv i `nfs-common` zostają. API: `POST /api/v1/devices/me/unregister`.
- `apt remove`/`purge` paczki agenta sprząta wpis NFS z `/etc/fstab` i resztki w `/opt/ekranis-agent`;
  `purge` usuwa też `/etc/default/ekranis-agent`.
- Skrypt `agent/install/install-screen.sh`: przygotowanie ekranu na świeżym Armbianie z paczki .deb (ustawienia NFS,
  plik rejestracyjny, pakiety, opcjonalnie odłączenie Wi-Fi), można uruchamiać ponownie.
- Paczka agenta wymaga `nfs-common` (wcześniej tylko polecała): Armbian nie instaluje pakietów polecanych, więc ekran
  działał tylko po HTTPS.
- Instrukcja testu na Raspberry Pi: lista instalowanych pakietów; sprawdzona na Raspberry Pi 5 z Armbianem 26.11
  (Debian 13).

### Budowanie
- Zestaw i instrukcja uruchomienia Forgejo Runnera z Docker-in-Docker (`deploy/ci-runner/`, `docs/ci-runner.md`),
  workflow „Próba runnera”.

## [0.8.0] – 2026-11-25

Pierwsza oznaczona wersja: komplet funkcji sprawdzony na serwerze testowym (Debian, Docker, PostgreSQL) i ekranie
testowym z monitorem; testy na Raspberry Pi z Armbianem jeszcze przed nami.

### Treści
- Biblioteka mediów: wideo i obrazy, foldery, tagi, daty ważności, deduplikacja po sha256, miniatury z kadru wideo,
  podgląd i odtwarzacz w panelu.
- Prezentacje PPTX/PPT/ODP/PDF zamieniane na film MP4 albo osobne slajdy (LibreOffice, poppler, ffmpeg);
  ponowna konwersja z innym trybem albo czasem slajdu bez ponownego wgrywania, z podmianą w playlistach.
- Playlisty z kolejnością i czasem wyświetlania obrazów.
- Harmonogram tygodniowy z priorytetami, dla grup (z dziedziczeniem w podgrupach) i pojedynczych ekranów,
  z wpisami nocnymi i okresem obowiązywania.

### Ekrany
- Agent ekranu (tylko biblioteka standardowa Pythona): rejestracja plikiem z jednorazowym tokenem, raporty co minutę,
  manifest, pobieranie plików przez NFS (tylko do odczytu, eksport dla każdego adresu IP) albo zapasowo przez HTTPS,
  odtwarzanie z lokalnej kopii w mpv, zrzuty ekranu, polecenia zdalne.
- Grupy i podgrupy ekranów, akceptacja nowych ekranów w panelu, obrót obrazu.
- Godziny pracy ekranów: wygaszanie poza nimi (HDMI-CEC albo uśpienie wyjścia obrazu) i ręczne „Wygaś/Włącz ekran”.
- Paczka `.deb` i skrypt instalacyjny; ekran testowy na zwykłym Debianie.

### Monitoring i administracja
- Pulpit ze stanem ekranów: online/offline, odłączone HDMI, zawieszony obraz, synchronizacja, wygaszenie.
- Alerty e-mail z wyciszaniem; dziennik zmian w panelu.
- Role administratora i operatora treści; ograniczenie operatora do wybranych grup ekranów.
- Kopie zapasowe uruchamiane, przywracane i usuwane z panelu, z wysyłką na NAS (SMB albo rsync przez SSH).
- Pomoc w panelu: 12 tematów krok po kroku ze zrzutami ekranu, wyszukiwarka.
- Instalator serwera (Docker, NFS, NTP, wewnętrzne CA, kopie zapasowe), nginx z HTTPS.

### Projekt
- Nazwa Ekranis, znak i logo; licencja AGPL-3.0-only; README dla osób spoza projektu.

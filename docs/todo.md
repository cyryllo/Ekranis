# Do zrobienia

Lista roboczych pomysłów i zadań. Kolejność w sekcjach to mniej więcej priorytet.

## Panel

- [ ] **Wielojęzyczność, angielski**: mechanizm (wybór języka, `EKRANIS_LANGUAGE`, `update_translations`), panel oraz agent i skrypty instalacyjne ekranu (język z serwera albo `EKRANIS_LANG`/`LANG`) gotowe; pomoc po angielsku z angielskimi zrzutami (`seed_demo --lang en`, `make_help_screenshots.py --lang en`) gotowa; zostały: e-maile (sprawdzić na żywo), polecenia `manage.py`, komunikaty kopii zapasowych z hosta (`deploy/host/backup.sh`), `--help` w `install-screen.sh`/`uninstall.sh`, angielski zrzut `prezentacje-zmiana.png` (wymaga `--assets`).
- [x] **Podgląd materiałów w bibliotece**: odtwarzanie wideo w panelu (odtwarzacz w przeglądarce, przewijanie), duży podgląd obrazu, miniatura z kadru wideo (ffmpeg w workerze) zamiast samego rozszerzenia na karcie.
- [x] **Pomoc w panelu**: „Pomoc” w lewym dolnym rogu, instrukcja z `server/panel/help/` (jedna wersja tekstu), spis treści, wyszukiwarka, uzupełniony adres panelu i kontakt do IT (`EKRANIS_SUPPORT_CONTACT`).
- [x] Pomoc przebudowana: kafle tematów, 12 tematów krok po kroku (także dla administratorów), zrzuty ekranu z ramkami generowane skryptem, wyszukiwarka po rozdziałach.
- [ ] Pomoc, ciąg dalszy: podpowiedzi „?” przy trudniejszych polach (harmonogram, priorytety, prezentacje) prowadzące do właściwego rozdziału.
- [x] **Strona projektu** (GitHub Pages, `tools/make_site.py`, `.github/workflows/strona.yml`): opis z README, instrukcja użytkownika z pomocy panelu, instalacja z `docs/`. Na razie po polsku.
- [x] Strona po angielsku (`/en/`): instrukcja z `help/en/`, zrzuty `en/`, dokumenty z `docs/en/` (instalacja serwera i ekranu, dla programistów). Przy zmianach w `docs/*.md` poprawiać też `docs/en/`.
- [x] **Przydziały użytkowników do grup ekranów**: na koncie operatora opcja „Ogranicz do grup” (Ustawienia → Użytkownicy); widzi tylko ekrany swoich grup z podgrupami, planuje tylko na nich, zmienia playlisty i materiały grające wyłącznie na jego ekranach. Bez opcji: dostęp do wszystkich ekranów.
- [ ] Ewentualnie „administrator oddziału”: ograniczenie do grup także dla urządzeń, grup i godzin pracy (dziś te części ma tylko pełny administrator).
- [x] Ponowna konwersja gotowej prezentacji z innymi ustawieniami (czas slajdu, film/slajdy) bez ponownego wgrywania: karta „Prezentacja źródłowa” na stronie materiału, nowy wynik zastępuje stary w playlistach.
- [x] Nazwa produktu w konfiguracji (`EKRANIS_PRODUCT_NAME`), znak Ekranis (propozycja A) w panelu, logowaniu i ikonkach przeglądarki; autor i licencja w menu.
- [x] Logo z napisem (krzywe, Space Grotesk 600): `server/panel/static/panel/brand/ekranis-logo(-dark).svg/png`, generuje `tools/make_brand_logo.py`.

## Ekrany

- [x] Transkodowanie pod profil wyświetlania: domyślny profil 1080p (H.264) zmniejsza większe filmy, własne profile (np. 4K) w Ustawieniach; mniejsze filmy grają w oryginale. Pi 5 z Armbianem dekoduje programowo (1080p ok. 10% CPU, test 2026-12-02).
- [ ] Transkodowanie, ciąg dalszy (jeśli będzie potrzeba): limit klatek (np. 60 kl./s), zamiana kodeków ciężkich do dekodowania (ProRes, 10-bit HDR z mapowaniem tonów), zmniejszanie dużych obrazów.
- [ ] Sterowanie telewizorem przez HDMI-CEC: włączanie/wyłączanie według harmonogramu.
- [x] Wyłączanie obrazu na noc: godziny pracy ekranów dla grup i urządzeń, ręczne „Wygaś/Włącz ekran” (sprawdzone na monitorze DP serwera testowego); edycja istniejących okien.
- [ ] Testy na Raspberry Pi 5 z Armbianem (`docs/test-na-pi.md`, wyniki w `docs/agent/wyniki-testu-pi.md`): T1–T19, T21, T23, T24 OK (2026-12-02, T7 po poprawce obrotu); T20 (25 h) OK 2026-12-03; zostały T22 (SMTP) i CEC na telewizorze.
- [x] Wycofanie ekranu: „Wycofaj ekran” w panelu (agent sam się odinstalowuje), „Usuń z panelu bez czekania”, `sudo ekranis-uninstall` na Pi; sprzątanie `/etc/fstab` przy odinstalowaniu.
- [ ] Plan przejścia 5 obecnych ekranów ze starego skryptu (import plików, instalacja agenta, powrót).

## Serwer i bezpieczeństwo

- [x] Próba kopii zapasowej i odtworzenia na serwerze testowym (2026-11-24: 9/9 OK, odtworzenie bazy w 17 s, ekran wrócił sam).
- [x] Kopie zapasowe w panelu (zrób teraz, lista, przywróć z kopią bezpieczeństwa, usuń, historia).
- [x] Oryginały prezentacji w kopii; obsługa kopii na NAS (SSH albo zamontowany udział, kontrola montowania, wynik w panelu).
- [x] Konfiguracja NAS w panelu: udział SMB albo rsync przez SSH, test połączenia, klucz SSH generowany przez serwer; sprawdzone na testowym NAS (`deploy/test-nas/`).
- [ ] Podłączyć prawdziwy NAS autora i sprawdzić wysyłkę.
- [ ] Testowy NAS jako VM z OpenMediaVault (KVM), gdy autor włączy wirtualizację (VT-x) w BIOS-ie serwera testowego.
- [ ] Powiadomienia e-mail na żywo (dane SMTP).
- [ ] Reguły zapory dla portów Ekranis w łańcuchu `DOCKER-USER`.
- [x] Tryb za reverse proxy (`docker-compose.proxy.yml`, `EKRANIS_TRUSTED_PROXY`, `EKRANIS_NFS_HOST`), opis z Nginx Proxy Manager, Apache, nginx i Caddy w `docs/serwer-instalacja.md`.
- [x] Tryb proxy na serwerze testowym (2026-12-14, obraz 0.9.5 + zewnętrzny nginx z przykładu w dokumentacji): prawdziwy adres klienta, podrobiony `X-Forwarded-For` odrzucony, logowanie (CSRF przez `X-Forwarded-Proto`), ciasteczka `Secure`, APT i wznawianie (206), żądanie 50 MB przez oba nginx, port HTTP niedostępny z sieci.
- [ ] Tryb proxy z prawdziwym ekranem: rejestracja, eksport NFS na adres ekranu, pobieranie przez HTTPS (X-Accel); ewentualnie opcja `--behind-proxy` w `install-dev-host.sh`.
- [ ] Sprzątanie magazynu plików: usunięcie materiału kasuje tylko wpis w bazie, plik (po sha256), miniatura i zrzuty zostają na dysku. Okresowe zadanie usuwające pliki bez materiału (z zapasem czasu, bo ekrany mogą jeszcze pobierać).

## Budowanie i dystrybucja

- [x] GitHub Actions (`.github/workflows/obraz-serwera.yml`): testy przy każdym wypchnięciu i PR (serwer na PostgreSQL, agent, wykonawca kopii, tłumaczenia, migracje), potem obraz.
- [ ] W CI także testy z prawdziwym LibreOffice/ffmpeg (`RealToolsTests`) w zbudowanym obrazie.
- [x] Obraz serwera na ghcr.io (`ghcr.io/cyryllo/ekranis-server`, amd64 i arm64): `edge` z `main`, przy tagu `vX.Y.Z` wersja i `latest`.
- [ ] Przy tagu `vX.Y.Z`: paczka `.deb` agenta i wydanie w GitHub Releases z opisem z CHANGELOG.
- [x] Instalacja serwera z gotowych obrazów: domyślnie `ghcr.io/cyryllo/ekranis-server:latest`, `docker compose pull`; budowa z kodu w `docker-compose.build.yml` (`docs/rozwoj.md`), CA i czcionki z `deploy/extra-ca|extra-fonts` przy starcie kontenera.
- [x] Pierwsze wydanie z tagiem (0.9.5; `latest` w ghcr.io powstaje tylko z tagu `vX.Y.Z`). Instalacja z gotowego obrazu sprawdzona na serwerze testowym (2026-12-14, osobna instancja na 9443).
- [x] **Repozytorium APT agenta na serwerze Ekranis**: serwer publikuje podpisane repozytorium, instalacja agenta
  je dopisuje, aktualizacja przez `apt upgrade` sprawdzona na Test-Pi i Test-Debian (0.9.0 → 0.9.1, 2026-12-02).
  W 0.9.3 także: skrypt instalacyjny z kreatora (bez noszenia `.deb`), przycisk „Aktualizuj agenta” i wersja agenta
  na liście ekranów (sprawdzone na Test-Pi i Test-Debian).

## Publikacja (AGPL)

- [x] Nazwa projektu: **Ekranis** (wybrana 2026-11-24).
- [ ] Sprawdzenie nazwy w EUIPO/UPRP i ewentualnie domena (wolne 2026-12-14: ekranis.pl/.com/.org/.app).
- [x] Zmiana nazw technicznych na Ekranis (panel, agent, usługi, katalogi, zmienne); serwer testowy postawiony od nowa (2026-11-24).
- [x] Kod na GitHubie: https://github.com/cyryllo/Ekranis (od 2026-12-14, wersja testowa przed 1.0).
- [ ] Dokumentacja po migracji ekranów: usunąć odniesienia do poprzedniego rozwiązania (koncepcja, test na Pi,
  opcja `--replace-legacy` instalatora).
- [x] `LICENSE` (AGPL-3.0, oficjalny tekst z gnu.org) i informacja o licencji w README.
- [x] Oznaczenia SPDX w plikach z kodem i konfiguracją (test pilnuje `.py` i `.sh`), lista licencji zależności w `docs/licencje.md`.
- [x] Kolejka zadań na Valkey 8 (BSD-3) zamiast Redisa 7.4+ (RSALv2/SSPL, nie OSI), 2026-12-14.
- [x] Link „Kod źródłowy” w stopce panelu (AGPL §13): domyślnie repozytorium na GitHubie, `EKRANIS_SOURCE_URL` dla zmienionych wersji.
- [x] README dla obcych osób: czym jest projekt, funkcje, schemat działania, wymagania, szybki start (demo lokalnie, serwer, pierwszy ekran), zrzuty w `docs/zrzuty/` (generuje `tools/make_help_screenshots.py`, nazwy `readme-*`).

## Na później

- [ ] **Kreator plansz z szablonów** (szybkie komunikaty bez PowerPointa): 3–4 szablony (komunikat: tytuł + tekst; ogłoszenie ze zdjęciem; lista, np. menu albo plan dnia; pilne w wyróżniającym kolorze), formularz z podglądem na żywo renderowanym przez serwer (ten sam kod co plik dla ekranu). Wynik: PNG w poziomie albo pionie jako zwykły materiał w bibliotece (playlisty, harmonogram, „ważne do” bez zmian). Plansza pamięta pola, więc można ją poprawić; nowa wersja podmienia starą w playlistach (jak przy ponownej konwersji prezentacji). Kolory, logo i czcionki ustawia administrator. Bez nowych zależności (Pillow) + otwarta czcionka z polskimi znakami (OFL) w repozytorium. Nie edytor typu Canva (przeciąganie, warstwy). Treści na żywo (zegar, pogoda, RSS) to osobny, większy temat.
- [ ] **Klient na Androida (Android TV / Google TV)** (pomysł do rozważenia): dla miejsc, gdzie treść ma grać
  bezpośrednio na telewizorze albo przystawce z Androidem, bez Pi.
  - Aplikacja (Kotlin, odtwarzacz Media3/ExoPlayer, Apache 2.0 – zgodne z AGPL) mówiąca tym samym API co agent:
    rejestracja, raport, manifest, polecenia, zrzuty. Pliki tylko po HTTPS (bez NFS), pamięć podręczna na urządzeniu.
  - Rejestracja zamiast pliku: kod do wpisania pilotem albo kod QR z panelu; wewnętrzne CA z pliku rejestracyjnego
    zaufane tylko przez aplikację.
  - Tryb kiosku: start po włączeniu, aplikacja jako launcher, powrót po awarii.
  - Ograniczenia do sprawdzenia: wygaszanie (aplikacja nie wyłączy TV jak CEC; czarny ekran / uśpienie),
    zrzuty (PixelCopy z własnego widoku), obrót, dekodowanie zależne od TV, aktualizacje aplikacji (własne APK albo
    F-Droid), różnice między producentami.
  - Wymaga stabilnego, opisanego API (wersjonowanie `/api/v1/`, dokumentacja), co i tak przyda się przy publikacji.
  - Osobny temat: Tizen (Samsung) i webOS (LG), jeśli będzie potrzeba.
- [ ] **Strona WWW jako pozycja playlisty** (pomysł do rozważenia, oba warianty ciekawe):
  - Wariant A, zrzut na serwerze: serwer otwiera stronę w przeglądarce bez okna (np. Playwright + Chromium) w rozdzielczości
    ekranu i co N minut zapisuje zrzut jako zwykły obraz w bibliotece. Ekran bez zmian (mpv, NFS), przy awarii strony
    gra ostatni dobry zrzut, hasła zostają na serwerze. Bez animacji, treść opóźniona o czas odświeżania. Pasuje do
    raportów i wykresów, jadłospisu, kalendarza, kolejki zgłoszeń.
  - Wariant B, przeglądarka na ekranie: agent na czas pozycji uruchamia `cog` (WPE WebKit, bez pulpitu, rysuje przez DRM
    jak mpv), potem wraca do mpv. Strona żywa (animacje, wideo), ale: możliwe mignięcie przy przełączaniu, więcej
    pamięci na Pi, zrzuty i diagnostyka do przemyślenia, bez sieci ekran pokaże błąd. Chromium + `cage` jako zapas.
  - Etap 1: tylko strony bez logowania. Etap 2: logowanie, kolejno: Basic Auth lub token w nagłówku, formularz logowania
    (adres, login, hasło, selektory), zapamiętana sesja z alertem po wygaśnięciu. SSO z MFA (Microsoft 365, Google)
    praktycznie nie do zautomatyzowania: publiczny link z systemu źródłowego albo konto techniczne. Dla ekranów
    osobne konto tylko do odczytu; hasła zaszyfrowane, nigdy w panelu ani logach (w wariancie B trafiłyby na Pi).
  - Do przemyślenia: SSRF (serwer otwiera adres z panelu: tylko administrator, lista dozwolonych domen), ustawienia
    „poczekaj na element”, powiększenie, wycięcie fragmentu, ukrycie banerów o ciasteczkach. Licencje: Playwright
    (Apache 2.0), Chromium (BSD), WPE/cog (LGPL) jako osobne procesy są zgodne z AGPL. Chromium w obrazie serwera to
    kilkaset MB, instalacja za zgodą autora.

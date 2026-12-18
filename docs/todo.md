# Do zrobienia

Lista roboczych pomysłów i zadań (tylko otwarte; zrobione są w `CHANGELOG.md`). Kolejność w sekcjach to mniej więcej
priorytet.

## Panel

- [ ] Angielski, resztki: polecenia `manage.py`, komunikaty kopii zapasowych z hosta (`deploy/host/backup.sh`),
  `--help` w `install-screen.sh`/`uninstall.sh`, angielski zrzut `prezentacje-zmiana.png` (wymaga `--assets`).
- [ ] Pomoc, ciąg dalszy: podpowiedzi „?” przy trudniejszych polach (harmonogram, priorytety, prezentacje) prowadzące do właściwego rozdziału.
- [ ] Ewentualnie „administrator oddziału”: ograniczenie do grup także dla urządzeń, grup i godzin pracy (dziś te części ma tylko pełny administrator).

## Ekrany

- [ ] HDMI-CEC na prawdziwym telewizorze: usypianie i budzenie według godzin pracy (ostatni test z `docs/test-na-pi.md`).
- [ ] Plan przejścia 5 obecnych ekranów ze starego skryptu (import plików, instalacja agenta, powrót).
- [ ] Transkodowanie, ciąg dalszy (jeśli będzie potrzeba): limit klatek (np. 60 kl./s), zamiana kodeków ciężkich do dekodowania (ProRes, 10-bit HDR z mapowaniem tonów), zmniejszanie dużych obrazów.

## Serwer i bezpieczeństwo

- [ ] Tryb proxy z prawdziwym ekranem: rejestracja, eksport NFS na adres ekranu, pobieranie przez HTTPS (X-Accel); ewentualnie opcja `--behind-proxy` w `install-dev-host.sh`.
- [ ] Podłączyć prawdziwy NAS autora i sprawdzić wysyłkę.
- [ ] Reguły zapory dla portów Ekranis w łańcuchu `DOCKER-USER`.
- [ ] Sprzątanie magazynu plików: usunięcie materiału kasuje tylko wpis w bazie, plik (po sha256), miniatura i zrzuty zostają na dysku. Okresowe zadanie usuwające pliki bez materiału (z zapasem czasu, bo ekrany mogą jeszcze pobierać).
- [ ] Testowy NAS jako VM z OpenMediaVault (KVM), gdy autor włączy wirtualizację (VT-x) w BIOS-ie serwera testowego.

## Budowanie i dystrybucja

- [ ] Przy tagu `vX.Y.Z`: paczka `.deb` agenta i wydanie w GitHub Releases z opisem z CHANGELOG.
- [ ] W CI także testy z prawdziwym LibreOffice/ffmpeg (`RealToolsTests`) w zbudowanym obrazie.

## Publikacja

- [ ] Dokumentacja po migracji ekranów: usunąć odniesienia do poprzedniego rozwiązania (koncepcja, test na Pi,
  opcja `--replace-legacy` instalatora).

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

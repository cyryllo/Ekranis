# System zarządzania ekranami (Ekranis) — koncepcja

Stan na: 2026-11-19 · Wersja online: https://claude.ai/artifact/5Q4JCjUvsE1bxAcbsSmZQi

## Podsumowanie i zakres

Jeden serwer w Pythonie zarządza wszystkimi ekranami na Raspberry Pi: mediami, playlistami, grupami, harmonogramami, dodawaniem urządzeń i monitoringiem. Końcówki pobierają treści do lokalnego cache i odtwarzają je w mpv, więc awaria sieci lub serwera nie gasi ekranów.

System zastępuje obecne rozwiązanie, w którym każde Pi ma własny panel do wgrywania plików (Flask), a skrypt `prezentacja.py` restartuje mpv po każdej zmianie w katalogu.

**Założenia**

- Na start 20–30 urządzeń. Serwer i wszystkie końcówki są w jednej zamkniętej podsieci; dostęp ma wyłącznie dział IT.
- Końcówka to Raspberry Pi (głównie Pi 5) z telewizorem po HDMI; mpv działa bez środowiska graficznego (DRM/KMS).
- Cały system powstaje w Pythonie: serwer, worker do obróbki mediów i agent na Pi.
- Pliki trafiają na Pi przez NFS (tylko do odczytu, dostęp po IP); zapasowym kanałem jest HTTPS.
- Wersja bazowa nie używa VPN. WireGuard jest opcją, domyślnie wyłączoną.

**W zakresie:** biblioteka mediów, konwersje (wideo, obrazy, PPTX/PDF do MP4), playlisty, grupy, harmonogramy, dodawanie i akceptacja urządzeń, dystrybucja plików, monitoring z alertami, zdalne polecenia.

**Później:** kompozytor prezentacji, układy wielostrefowe i widgety na żywo (zegar, RSS).

## Architektura

Serwer decyduje, co ma grać, a końcówka tylko to wykonuje. Dla każdego urządzenia serwer wylicza **manifest**: listę plików z sumami sha256 i harmonogramem. Agent na Pi pobiera manifest, ściąga brakujące pliki do lokalnego cache i przekazuje playlistę do mpv.

- **Komunikacja:** zawsze inicjuje Pi (heartbeat, manifest), więc serwer nie musi utrzymywać połączeń.
- **Pliki:** są nazwane po sha256 i nigdy się nie zmieniają. Ten sam plik w wielu playlistach zajmuje miejsce raz, a podmiana w trakcie odtwarzania jest niemożliwa.
- **Odporność:** Pi gra ostatni poprawny manifest z dysku, także gdy serwer jest wyłączony.

```mermaid
flowchart LR
    browser["Przeglądarka (IT)<br/>panel WWW"]

    subgraph server["Serwer (docker-compose + NFS)"]
        nginx["nginx<br/>HTTPS, API, pliki zapasowe"]
        django["Django + DRF<br/>panel, API, manifesty"]
        worker["Worker Celery<br/>ffmpeg, LibreOffice, render"]
        pg[("PostgreSQL<br/>dane, historia metryk")]
        store[("Magazyn mediów<br/>/srv/ekranis/media (sha256)")]
        nfs["Serwer NFS<br/>ro, tylko IP urządzeń"]
    end

    subgraph pi["Raspberry Pi × N"]
        agent["Agent (Python)<br/>sync, raporty, mpv"]
        cache[("Cache lokalny<br/>sprawdzone sha256")]
        mpv["mpv (DRM/KMS)<br/>gra z dysku"]
    end

    tv["Telewizor<br/>HDMI + CEC"]

    browser -- HTTPS --> nginx
    nginx --> django
    django --> pg
    django -- "zadania (Redis)" --> worker
    worker --> store
    store -- pliki --> nginx
    store -- eksport --> nfs
    agent == "HTTPS: API + zapasowe pliki" ==> nginx
    nfs -. "NFS ro: główne źródło plików" .-> cache
    agent --> cache
    cache --> mpv
    mpv -- HDMI --> tv
```

Przeglądarka IT i agenci na Pi łączą się z serwerem przez nginx. Pliki trafiają na Pi przez NFS albo zapasowo przez HTTPS, a mpv gra je wyłącznie z lokalnego cache.

## Stack technologiczny

Cały system jest w Pythonie. Django daje gotowe logowanie, uprawnienia, migracje i panel admina, a tego typu system to głównie formularze i listy.

| Warstwa | Technologia | Rola |
| --- | --- | --- |
| Backend i API | Django + Django REST Framework | Logika, uprawnienia, API dla agentów i panelu |
| Panel WWW | Szablony Django + HTMX | Zarządzanie urządzeniami, mediami, playlistami |
| Kompozytor (później) | Vue 3 + Konva.js lub Fabric.js | Edytor w przeglądarce, korzysta z tego samego API |
| Zadania w tle | Celery + Valkey (zgodny z Redisem) | Konwersje, miniatury, render, sprzątanie, alerty |
| Obróbka mediów | ffmpeg, ffprobe, LibreOffice, PyMuPDF | Transkodowanie, PPTX/PDF do MP4 |
| Baza danych | PostgreSQL | Dane i historia metryk |
| Serwer WWW | nginx | HTTPS, serwowanie plików (X-Accel-Redirect) |
| Udostępnianie plików | serwer NFS na hoście | Eksport tylko do odczytu dla IP zaakceptowanych urządzeń |
| Wdrożenie | docker-compose | nginx, app, worker, postgres, redis |
| Agent na Pi | Python + systemd | Synchronizacja, sterowanie mpv, raporty |
| Odtwarzacz | mpv (DRM/KMS) sterowany przez IPC | Odtwarzanie bez restartów |

## Model danych

Playlista nie trafia na ekran bezpośrednio. Harmonogram przypisuje ją do urządzenia lub grupy, a serwer z tych reguł wylicza jeden manifest dla każdego urządzenia.

| Encja | Najważniejsze pola | Uwagi |
| --- | --- | --- |
| Device | nazwa, numer seryjny CPU, MAC, ostatnie IP, model, profil wyświetlania, status, last_seen, wersja agenta | Status: oczekuje / aktywne / zablokowane |
| Group | nazwa, rodzic | Hierarchia, np. Firma → Budynek A → Recepcja; urządzenie może być w kilku grupach |
| Location | nazwa, opis | Opcjonalna, do filtrowania |
| DisplayProfile | rozdzielczość, orientacja, kodek, fps, bitrate | Zastępuje stałe `--video-rotate=90` |
| Media | sha256, typ, nazwa, tagi, folder, ważność od–do | Plik źródłowy wgrany przez użytkownika |
| Rendition | media, profil, sha256, czas trwania, status | Wersja wyjściowa pod profil; tylko ona trafia na Pi |
| Playlist | nazwa, opis | |
| PlaylistItem | playlista, media lub kompozycja, kolejność, czas wyświetlania, ważność od–do | |
| Schedule | playlista, urządzenie lub grupa, dni, godziny, daty, priorytet | Wyższy priorytet wygrywa w danym czasie |
| EnrollmentToken | hash tokenu, sugerowana nazwa i grupa, ważność, użyty | Jednorazowy |
| Command | urządzenie, typ, status, wynik | Kolejka poleceń: reboot, reload, screenshot itd. |
| Heartbeat / Metric | urządzenie, czas, metryki | Historia do wykresów |
| Event / Alert | urządzenie, typ, poziom, od–do | Dziennik zdarzeń i alertów |
| AuditLog | użytkownik, akcja, obiekt, czas | Kto co zmienił |
| Composition (później) | szablon, dane | Wynik kompozytora |

## Dodawanie urządzeń

Nowe urządzenie dołącza za pomocą jednorazowego pliku wygenerowanego w panelu. Po pierwszym połączeniu serwer przypisuje je na stałe do numeru seryjnego CPU Raspberry Pi.

```mermaid
sequenceDiagram
    participant A as Admin IT (panel)
    participant S as Serwer
    participant P as Raspberry Pi (agent)
    A->>S: 1. Dodaj urządzenie: nazwa, grupa
    S->>A: 2. ekranis-enroll.json (token jednorazowy)
    A->>P: 3. plik na kartę SD (/boot/firmware)
    P->>S: 4. POST /enroll: token, serial, MAC, IP
    S->>P: 5. device_id + device_secret
    Note over S: token zużyty<br/>status: oczekuje
    A->>S: 6. Akceptuj urządzenie
    Note over S: IP do eksportu NFS<br/>exportfs -ra
    P->>S: 7. heartbeat co 60 s
    S->>P: 8. manifest; pliki przez NFS lub HTTPS
```

Do kroku 6 urządzenie jest znane serwerowi, ale nie dostaje plików. Dopiero akceptacja IT otwiera mu eksport NFS i manifest.

```json
{
  "server": "https://ekranis.firma.local",
  "enroll_token": "jednorazowy, ważny np. 7 dni",
  "suggested_name": "Recepcja-TV1",
  "group": "Budynek A/Recepcja",
  "ca_fingerprint": "sha256:..."
}
```

1. W panelu: **Dodaj urządzenie**, podajesz nazwę i grupę. System generuje plik `ekranis-enroll.json`.
2. Plik trafia na kartę SD do `/boot/firmware/`. Ta partycja jest w FAT, więc widać ją z Windowsa zaraz po nagraniu obrazu. Druga droga to skrypt instalacyjny z wbudowanym tokenem.
3. Agent przy starcie wysyła `POST /api/v1/enroll`: token, numer seryjny, MAC, hostname, IP, model, wersję systemu.
4. Serwer sprawdza token (jednorazowy, z terminem, w bazie tylko jego hash). Odsyła `device_id` i `device_secret`.
5. Agent zapisuje dane w `/etc/ekranis/device.json` (uprawnienia 0600) i usuwa plik z tokenem.
6. Urządzenie ma status **Oczekuje na akceptację**. Po akceptacji w panelu serwer dopisuje jego IP do `/etc/exports.d/ekranis.exports` i wykonuje `exportfs -ra`.
7. Każdy heartbeat zawiera bieżące IP. Gdy się zmieni, serwer sam poprawia eksport NFS i zapisuje zdarzenie.

Urządzenia powinny mieć stałe adresy z rezerwacji DHCP. Sklonowana karta SD z innym numerem seryjnym CPU nie przejmie tożsamości urządzenia.

Przy 20–30 urządzeniach przyda się generowanie plików hurtem: wgrywasz CSV z nazwami i grupami, a dostajesz paczkę plików `ekranis-enroll.json`.

Wariant na przyszłość: jeden wspólny obraz systemu, a ekran pokazuje 6-cyfrowy kod, który admin wpisuje w panelu.

## Komunikacja i API

Agent sam łączy się z serwerem: co 60 s wysyła heartbeat i w odpowiedzi dostaje wersję manifestu oraz oczekujące polecenia. Manifest pobiera tylko wtedy, gdy jego wersja się zmieniła.

| Endpoint | Kto wywołuje | Do czego |
| --- | --- | --- |
| `POST /api/v1/enroll` | agent, raz | Rejestracja nowego urządzenia tokenem jednorazowym |
| `POST /api/v1/devices/me/heartbeat` | agent, co 60 s | Raport stanu; odpowiedź: wersja manifestu + polecenia |
| `GET /api/v1/devices/me/manifest` | agent, przy zmianie wersji | Co i kiedy grać (z ETag) |
| `POST /api/v1/devices/me/screenshot` | agent, co 10–15 min lub na żądanie | Miniatura obrazu z ekranu |
| `POST /api/v1/devices/me/commands/{id}/result` | agent | Wynik wykonanego polecenia |
| `GET /media/{sha256}` | agent | Zapasowe pobieranie pliku po HTTPS |
| `/api/v1/...` (devices, groups, media, playlists, schedules) | panel, kompozytor | Zarządzanie; to samo API dla przyszłych narzędzi |

Agent uwierzytelnia się nagłówkiem `Authorization: Bearer <device_secret>`. Polecenia z serwera: `reboot`, `reload`, `screenshot`, `sync`, `tv_on`, `tv_off`, `restart_player`.

Przykładowy manifest:

```json
{
  "version": "a91f…",
  "profile": "pi5-1080p-pion",
  "sources": [
    {"type": "nfs", "path": "/mnt/ekranis/media"},
    {"type": "https", "url": "https://ekranis.firma.local/media/"}
  ],
  "schedule": [
    {"days": "mon-fri", "from": "07:00", "to": "18:00", "priority": 10,
     "items": [
       {"sha256": "ab12…", "file": "ab/12/ab12….mp4", "duration": null},
       {"sha256": "cd34…", "file": "cd/34/cd34….png", "duration": 10}
     ]}
  ],
  "fallback": ["…"],
  "tv_power": {"on": "06:45", "off": "18:15"}
}
```

## Dystrybucja plików

Pi nigdy nie odtwarza plików prosto z sieci. Agent kopiuje je do lokalnego cache, sprawdza sha256 i dopiero wtedy przechodzi na nową playlistę. Chwilowa przerwa w sieci nie daje więc czarnego ekranu, a znikają obejścia buforem mpv „na lagi sieci”.

**Źródła plików** (kolejność z manifestu, ustawiana per urządzenie lub grupa):

- **NFS** (główne): `/srv/ekranis/media` eksportowany z opcjami `ro,root_squash`, tylko dla IP zaakceptowanych urządzeń. Serwer sam utrzymuje listę eksportów.
- **HTTPS** (zapasowe): `GET /media/{sha256}` z tokenem urządzenia. Django sprawdza uprawnienia i odpowiada nagłówkiem `X-Accel-Redirect`, a plik wysyła nginx, ze wznawianiem przerwanego pobierania. Przydaje się, gdy montowanie NFS się zawiesi.

**Zasady synchronizacji**

```mermaid
flowchart TD
    start["Plik z manifestu<br/>brak w lokalnym cache"] --> nfs["Pobierz z NFS"]
    nfs --> chkA{"sha256 OK?"}
    chkA -- tak --> save["Zapisz w cache<br/>.part → docelowa nazwa"]
    chkA -- nie --> https
    nfs -- "błąd NFS" --> https["Pobierz po HTTPS"]
    https --> chkB{"sha256 OK?"}
    chkB -- tak --> save
    chkB -- nie --> err["Błąd w raporcie<br/>ponowienie później"]
    save --> switch["Przełącz playlistę<br/>gdy wszystkie pliki są w cache"]
```

Pobieranie idzie do pliku `.part` ze wznawianiem, więc przerwany transfer nie zostawia w cache uszkodzonego pliku. W heartbeacie agent zgłasza, którego źródła użył, np. „NFS nie działa, urządzenie używa HTTPS”. Pliki, których nie ma w żadnym aktualnym manifeście, usuwa po kilku dniach. Przed pobieraniem agent odczekuje losowo 0–60 s, żeby wszystkie Pi nie zaczynały w tej samej sekundzie.

Układ magazynu na serwerze: `/srv/ekranis/media/ab/12/ab12….mp4` (dwa pierwsze znaki sumy jako katalogi). Nazwa pliku to jego sha256, więc jest unikalna i niezmienna.

## Agent na Raspberry Pi

Agent zastępuje obecny `prezentacja.py`. Steruje mpv przez gniazdo IPC zamiast go zabijać, więc zmiana playlisty nie powoduje przerwy ani 5-sekundowego czarnego ekranu.

| Moduł | Zadanie |
| --- | --- |
| Enrollment | Pierwsza rejestracja z pliku `ekranis-enroll.json`, zapis tożsamości urządzenia |
| Heartbeat | Raport co 60 s, odbiór poleceń |
| Sync | Pobieranie manifestu i plików (wymienne źródła: `nfs`, `https`), kontrola sha256, sprzątanie cache |
| Scheduler | Lokalny harmonogram; przełącza playlisty o właściwej godzinie także bez sieci |
| Player | Steruje mpv przez `--input-ipc-server=/run/ekranis/mpv.sock` (`loadfile`, `playlist-*`), czyta stan odtwarzania |
| Display | Stan HDMI, sterowanie TV przez CEC (`cec-ctl`), zrzuty ekranu |
| Monitor | Zbiera metryki systemu i usług |
| Auth | Wymienne uwierzytelnianie: `token` (domyślne) lub `mtls` |

**Usługi systemd:** `ekranis-agent` i `ekranis-player` (mpv), oba z `Restart=always`.

**Samonaprawa**

- systemd restartuje odtwarzacz i agenta, gdy padną.
- Agent restartuje odtwarzacz, gdy obraz jest zamrożony (czas odtwarzania się nie przesuwa).
- Sprzętowy watchdog Pi (`RuntimeWatchdogSec` w systemd) restartuje urządzenie, gdy system się zawiesi.
- Każde takie zdarzenie trafia do dziennika na serwerze.

**Aktualizacje agenta:** paczka `.deb` z repozytorium na serwerze, instalowana poleceniem z panelu albo automatycznie dla wybranej grupy.

**Czas:** harmonogramy wymagają poprawnego zegara, a Pi nie ma baterii RTC. Pi synchronizuje czas z lokalnym serwerem NTP, a agent zgłasza różnicę czasu w heartbeacie.

**Nośnik:** przy kilkudziesięciu ekranach awarie kart SD będą się zdarzać. Zalecane karty typu „high endurance” albo dysk NVMe/USB dla Pi 5.

## Media i konwersje

Każdy wgrany plik to źródło, z którego worker robi wersje wyjściowe (`Rendition`) pod profile urządzeń. Na Pi trafia zawsze wersja wyjściowa: ekran pionowy dostaje plik już obrócony, w kodeku, który Pi dekoduje sprzętowo.

To ważne na Pi 5: ma sprzętowy dekoder tylko dla HEVC, a H.264 dekoduje procesorem. Panel ostrzeże przy wgrywaniu np. przed 4K 60 fps.

| Wejście | Konwerter | Wyjście |
| --- | --- | --- |
| Wideo (mp4, mov, mkv, avi, webm) | ffprobe, potem ffmpeg do profilu | MP4 |
| Obraz (jpg, png, gif) | Skalowanie i dopasowanie do ekranu | PNG/JPG + czas wyświetlania |
| Prezentacja (pptx, ppt, odp) | LibreOffice → PDF → PNG na slajd → ffmpeg | MP4 albo zestaw obrazów |
| PDF | PNG na stronę → ffmpeg | MP4 albo zestaw obrazów |
| Kompozycja (później) | Headless Chromium → ffmpeg | MP4 |

Konwertery są klasami w jednym rejestrze. Nowy typ pliku oznacza nową klasę, a reszta systemu się nie zmienia.

**Prezentacja do MP4**

1. `soffice --headless --convert-to pdf prezentacja.pptx`
2. PDF na PNG w rozdzielczości profilu (PyMuPDF).
3. ffmpeg skleja slajdy z ustawionym czasem i opcjonalnym przejściem `xfade`, potem koduje do profilu.
4. Wynik trafia do magazynu pod swoją sumą sha256.

Przy wgrywaniu ustawia się czas slajdu, przejście i format wyjścia. Zmiana ustawień lub podmiana pliku uruchamia render ponownie. Playlisty wskazują źródło, więc same przechodzą na nową wersję.

**Ograniczenia**

- LibreOffice nie przenosi animacji, przejść ani filmów osadzonych w PPTX; slajdy są statyczne.
- Na serwerze muszą być czcionki używane w firmie (także fonty Microsoft), inaczej układ slajdów się rozjedzie.
- Gdy animacje są potrzebne, użytkownik eksportuje film w PowerPoincie (Plik → Eksportuj → Utwórz wideo) i wgrywa gotowe MP4.
- Render prezentacji jest ciężki, więc ma osobną kolejkę z limitem 1–2 równoległych zadań.

**Kompozytor (później):** edytor w przeglądarce tworzy szablon, a worker renderuje go do MP4 lub PNG. Końcówki dalej grają tylko w mpv. Treści na żywo (zegar, RSS, strefy) wymagałyby odtwarzacza HTML; to opcja w ostatniej sekcji.

## Monitoring i alerty

Serwer zbiera dwa niezależne sygnały: raport od agenta i własny ping. Pozwala to odróżnić padnięty program od wyłączonego urządzenia. Monitoring nie działa w czasie rzeczywistym, tylko w ustawionych odstępach.

| Sygnał | Częstotliwość |
| --- | --- |
| Raport agenta (heartbeat), ok. 1 KB | co 60 s |
| Ping z serwera | co 60 s |
| Zrzut ekranu i cięższe sprawdzenia | co 10–15 min |
| „Sprawdź teraz”, „Zrób zrzut” | na żądanie z panelu |

| Ping | Raport | Znaczenie |
| --- | --- | --- |
| OK | OK | Urządzenie działa |
| OK | brak | Pi działa, agent padł: alert „usługa”, IT wchodzi przez SSH |
| brak | brak | Urządzenie wyłączone lub odcięte od sieci: alert „sprzęt / sieć” |

**Co raportuje agent**

| Obszar | Co sprawdzamy | Źródło na Pi |
| --- | --- | --- |
| Życie | uptime, IP, opóźnienie do serwera, różnica czasu | agent |
| Obciążenie | CPU (load), RAM, temperatura, wolne miejsce | `/proc`, `/sys/class/thermal` |
| Zasilanie | niedobór napięcia i throttling | `vcgencmd get_throttled` |
| Usługi | stan odtwarzacza i agenta, liczba restartów, ostatni błąd | systemd, journal |
| Odtwarzanie | co gra, czy czas się przesuwa, zgodność z manifestem | mpv IPC |
| Synchronizacja | czy wszystkie pliki są pobrane, użyte źródło, błędy | agent |
| HDMI | czy kabel jest podłączony, model TV (EDID) | `/sys/class/drm/*HDMI*/status` |
| TV | czy włączony i na naszym wejściu | CEC (`cec-ctl`) |
| Obraz | miniatura, wykrycie czarnego ekranu i zamrożonej klatki | zrzut przez mpv |

**Czego nie da się sprawdzić na 100%:** jeśli TV nie obsługuje CEC, nie wiemy, czy ktoś go wyłączył pilotem albo zmienił wejście. Panel pokazuje przy każdym urządzeniu, czy CEC działa.

**Alerty** (e-mail lub webhook do Teams/Slacka; każdy wysyłany raz, z powiadomieniem o powrocie do normy):

- offline dłużej niż 5 min;
- odtwarzacz nie działa albo obraz zamrożony lub czarny dłużej niż 2 min;
- temperatura powyżej 80 °C, niedobór napięcia, mniej niż 10% wolnego miejsca;
- HDMI odłączone albo TV wyłączony w godzinach emisji;
- playlista niezsynchronizowana dłużej niż ustalony czas;
- różnica czasu większa niż kilka sekund.

Alerty znają harmonogram: TV wyłączony zgodnie z planem w nocy nie wywoła alertu.

**Panel:** siatka kafelków z kolorem stanu i miniaturą, filtr po grupach i lokalizacjach, licznik „X/Y ekranów OK”. Strona urządzenia ma wykresy 24 h i 7 dni, dziennik zdarzeń i przyciski poleceń.

**Historia:** przy 20–30 urządzeniach pełne metryki można trzymać 30 dni, uśrednione do godziny przez 90 dni; sprząta zadanie w workerze.

## Bezpieczeństwo

W zamkniętej podsieci IT wystarcza poziom podstawowy. Poziom wzmocniony włącza się w ustawieniach, globalnie lub dla grupy, bez przebudowy systemu.

| | Podstawowy (domyślny) | Wzmocniony (opcjonalny) |
| --- | --- | --- |
| API | HTTPS z wewnętrznym certyfikatem + token urządzenia | HTTPS + mTLS (certyfikat klienta dla każdego urządzenia) |
| Pliki | NFS (ro, według IP) + zapasowo HTTPS | tylko HTTPS z mTLS, NFS wyłączony |
| SSH do Pi | z sieci IT | tylko kluczem, tylko z serwera lub hosta pośredniego IT |
| Firewall na Pi | brak | nftables: ruch tylko z serwera i z IT |

**Zasady wspólne dla obu poziomów**

- Tokeny w bazie tylko jako hash; token urządzenia można w każdej chwili cofnąć.
- Klucze generuje Pi. Do serwera trafia tylko prośba o certyfikat (CSR), a klucz prywatny nie opuszcza urządzenia.
- Zmiana poziomu na działającym urządzeniu jest bezpieczna. Agent zestawia nowy kanał, sprawdza go i dopiero wtedy wyłącza stary. Jeśli nowy nie ruszy w ciągu kilku minut, wraca do poprzedniego i zgłasza błąd.

**Dodatki włączane osobno**

- Podpisany manifest (Ed25519): agent odrzuca playlistę, której nie podpisał serwer.
- Ręczna akceptacja nowych urządzeń.
- Okresowa wymiana tokenów i certyfikatów.
- System na Pi tylko do odczytu (overlayfs): odporny na uszkodzenie karty SD przy nagłym odcięciu prądu.
- Utwardzenie Pi: wyłączony Bluetooth i Wi-Fi przy kablu, automatyczne aktualizacje bezpieczeństwa.
- 2FA (TOTP) do panelu i dziennik audytu.

Konta w panelu są lokalne, z rolami administrator i operator treści. Logowania przez AD/LDAP nie przewidujemy.

## Skala i wymiarowanie

Na start 20–30 urządzeń; architektura bez zmian obsłuży kilkaset.

| Obszar | Przy 20–30 urządzeniach |
| --- | --- |
| Ruch API | ok. 0,5 zapytania/s (heartbeat co 60 s) |
| Metryki | ok. 43 tys. wierszy dziennie w PostgreSQL |
| Serwer (szacunek) | VM 4–8 vCPU, 8 GB RAM; procesor zużywają głównie konwersje wideo i LibreOffice |
| Dysk serwera (szacunek) | ok. 2× rozmiar biblioteki mediów (źródła + wersje wyjściowe), na start 200–500 GB |
| Sieć | nowy plik 500 MB na 30 ekranów = 15 GB, ok. 2 min przy łączu 1 Gbit/s serwera |

Szacunki serwera i dysku do weryfikacji, gdy będzie znana wielkość biblioteki mediów.

## Plan wdrożenia

Prace dzielą się na trzy etapy. MVP ma zastąpić obecne rozwiązanie na wszystkich ekranach, a kolejne etapy dokładają funkcje bez zmian w tym, co już działa. Czas trwania etapów oszacujemy po ustaleniu, kto i w jakim wymiarze nad tym pracuje.

```mermaid
flowchart LR
    e0["Etap 0: Specyfikacja<br/>model bazy i API<br/>profile wyświetlania"]
    g1{{"Bramka: specyfikacja<br/>zatwierdzona przez IT"}}
    e1["Etap 1: MVP<br/>urządzenia i grupy<br/>dodawanie, akceptacja<br/>media i playlisty<br/>manifest, NFS + HTTPS<br/>agent: cache, mpv IPC<br/>online/offline, ping<br/>pilotaż na 2–3 TV"]
    g2{{"Bramka: pilotaż<br/>tydzień bez interwencji"}}
    e2["Etap 2: Pełne zarządzanie<br/>harmonogramy, CEC<br/>PPTX/PDF do MP4<br/>metryki, zrzuty<br/>alerty i dashboard<br/>polecenia zdalne<br/>role i audyt"]
    g3{{"Bramka: wszystkie<br/>ekrany w nowym systemie"}}
    e3["Etap 3: Kompozytor<br/>edytor szablonów<br/>render do MP4/PNG<br/>opcja: player HTML"]
    e0 --> g1 --> e1 --> g2 --> e2 --> g3 --> e3
```

Etap 2 kończy się wyłączeniem starych paneli Flask na Pi. Etap 3 może ruszyć dopiero wtedy, gdy wszystkie ekrany działają w nowym systemie.

**Migracja z obecnego rozwiązania:** po pilotażu na 2–3 ekranach pozostałe urządzenia przechodzą w 2–3 partiach po ok. 10 sztuk. Na każdym Pi instalujemy agenta, wyłączamy `prezentacja.service` i panel Flask, a obecne pliki z `/home/admin/mp4/` wgrywamy do biblioteki jako pierwszą playlistę danego ekranu. W razie problemu dany Pi łatwo wraca do starego rozwiązania.

## Opcje

Poniższe rozszerzenia nie są potrzebne w zamkniętej podsieci, ale architektura je przewiduje. Każde włącza się osobno, a nic w wersji bazowej od nich nie zależy.

| Opcja | Co daje | Wymagania i koszt | Rekomendacja |
| --- | --- | --- | --- |
| mTLS (poziom wzmocniony) | Wzajemne uwierzytelnienie serwera i Pi, szyfrowanie bez VPN | Wewnętrzne CA na serwerze, certyfikat dla każdego Pi | Gdy wymaga tego audyt lub urządzenie trafi do mniej zaufanej sieci |
| WireGuard | Tunel do serwera; adres IP w tunelu jest powiązany z kluczem, więc filtr NFS po IP zaczyna naprawdę chronić | Zgoda IT na VPN, jeden port UDP, klucz dla każdego Pi | Domyślnie wyłączony; tylko jeśli IT się zgodzi |
| NFS z Kerberosem (`sec=krb5p`) | Szyfrowany i uwierzytelniony NFS bez VPN | Pi w domenie, obsługa biletów Kerberos | Niezalecane; HTTPS z mTLS daje to samo prościej |
| Integracja z Zabbix lub Prometheus/Grafana | Alerty ekranów w narzędziu, którego IT już używa | zabbix-agent lub node_exporter na Pi, eksport stanu z serwera | Jeśli IT ma już takie narzędzie |
| Odtwarzacz HTML (Chromium kiosk) | Treści na żywo: zegar, RSS, strefy | Większe obciążenie Pi, drugi tor odtwarzania | Dopiero po kompozytorze, jeśli będzie potrzeba |
| Kod parowania na ekranie | Jeden wspólny obraz systemu dla wszystkich Pi | Ekran startowy agenta z kodem | Gdy ekranów będzie dużo |
| System Pi tylko do odczytu | Odporność na uszkodzenie karty SD | Zmiana sposobu aktualizacji systemu | Warto włączyć po ustabilizowaniu agenta |

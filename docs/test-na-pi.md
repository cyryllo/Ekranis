# Test agenta na Raspberry Pi (Armbian)

Cel: sprawdzić na prawdziwym sprzęcie, czy agent rejestruje się, pobiera treści (NFS i zapasowo HTTPS), steruje mpv
i radzi sobie z awariami. Wyniki zdecydują o ustawieniach odtwarzacza i profilach plików (np. czy filmy konwertować
do HEVC).

Czas: ok. 1–2 godziny testów plus 24 godziny obserwacji.

Oznaczenia: `<IP_SERWERA>` to adres serwera Ekranis (instalacja w Dockerze, `docs/serwer-instalacja.md`),
`<PANEL>` to adres panelu, np. `https://<IP_SERWERA>/panel/` albo `https://<IP_SERWERA>:8443/panel/`, gdy porty 80/443
zajmuje Apache na hoście. `<IP_PI>` to adres Raspberry Pi. Polecenia `pc$` wpisujesz na swoim komputerze
(PowerShell albo Git Bash), `pi$` na Pi przez SSH, `srv$` na serwerze.

## 1. Co przygotować

- Raspberry Pi 4 albo 5, system na karcie SD albo dysku NVMe, oficjalny zasilacz (Pi 5: 5 V 5 A), chłodzenie
  (najlepiej aktywne: test 24-godzinny to ciągłe odtwarzanie), telewizor albo monitor po HDMI (Pi 4/5: port HDMI0,
  bliżej zasilania), sieć przewodowa.
- Pi i serwer w jednej sieci: Pi musi się łączyć z `<IP_SERWERA>` po HTTPS (port panelu) i NFS (TCP 2049).
- 2–3 pliki testowe: obraz JPG/PNG oraz film 1080p, najlepiej ten sam film w H.264 i w HEVC (H.265).
- Jeśli testujesz na jednym z obecnych ekranów ze starym skryptem: najpierw skopiuj jego pliki, żeby wgrać je do
  biblioteki:

```
pc$ scp -r admin@<IP_PI>:/home/admin/mp4 ./stare-mp4-<nazwa-ekranu>
```

## 2. Armbian na Raspberry Pi

Zalecanym systemem ekranu jest **Armbian** (Minimal, na Debianie): na nim Ekranis jest testowany i rozwijany.
Inny komputer z Debianem też zadziała, ale bez gwarancji.

1. Z [armbian.com](https://www.armbian.com/) pobierz obraz dla swojego modelu, wersję **Minimal / IOT** (bez
   pulpitu), najlepiej na Debianie.
2. Zapisz obraz na kartę SD (balenaEtcher, Raspberry Pi Imager → „Use custom”).
   **Dysk NVMe (Pi 5):** zapisz obraz na dysk przez przejściówkę USB–NVMe albo uruchom Armbiana z karty SD i zapisz
   obraz na dysk z niego, potem wyjmij kartę:

   ```
   pi$ xzcat Armbian_*.img.xz | sudo dd of=/dev/nvme0n1 bs=4M status=progress conv=fsync
   ```

   Jeśli Pi 5 nie startuje z NVMe, zaktualizuj bootloader: Raspberry Pi Imager → *Misc utility images →
   Bootloader (Pi 5) → NVMe/USB Boot* na zwykłej karcie SD, uruchom z niej raz, wyjmij kartę. Gdy `lsblk` nie pokazuje
   `nvme0n1`, dysk może być niezgodny z Pi 5.
3. Pierwsze uruchomienie (monitor i klawiatura): hasło roota, **użytkownik `admin`** (na tym koncie działa agent),
   strefa czasowa **Europe/Warsaw**. Jeśli kreator połączy Pi z Wi-Fi, skrypt instalacyjny (`--no-wifi`) to
   połączenie usunie.
4. Stały adres IP (`armbian-config` albo rezerwacja w DHCP): serwer udostępnia NFS dla konkretnego adresu ekranu.
5. Aktualizacja i sprawdzenie łączności:

```
pi$ sudo apt update && sudo apt full-upgrade && sudo reboot
pi$ curl -k -s -o /dev/null -w "%{http_code}\n" <PANEL>logowanie/    # oczekiwane: 200
pi$ timedatectl                                                       # System clock synchronized: yes
```

## 3. Skrypt instalacyjny (zalecane)

W panelu: **Dodaj urządzenie** → nazwa (np. `Test-Pi`), grupa, obrót → **Pobierz skrypt**. Skrypt ma w sobie plik
rejestracyjny i instaluje agenta z repozytorium serwera:

```
pc$ scp ekranis-install-Test-Pi.sh admin@<IP_PI>:~
pi$ sudo bash ekranis-install-Test-Pi.sh --no-wifi && rm ekranis-install-Test-Pi.sh
```

Dalej punkt 5 (lista kontrolna). Punkty 3a i 4 opisują instalację z gotowej paczki `.deb`, gdy ekran w trakcie
instalacji nie może pobrać agenta z repozytorium serwera.

## 3a. Paczka agenta i plik rejestracyjny

Paczkę bierzesz gotową, w tej samej wersji co serwer:

- z serwera: `https://<IP_SERWERA>/apt/ekranis-agent_<WERSJA>_all.deb` (link jest też w kreatorze **Dodaj urządzenie**,
  krok „Instalacja”),
- albo z [GitHub Releases](https://github.com/cyryllo/Ekranis/releases) (wydanie o numerze serwera; obok paczki
  `SHA256SUMS` do sprawdzenia sumy).

Plik rejestracyjny: w panelu wybierz **Dodaj urządzenie**. Nazwa np. `Test-Pi`, grupa dowolna, obrót taki, jak
fizycznie stoi ekran (obecne ekrany: 90°). Pobierz plik. Oba pliki skopiuj na Pi:

```
pc$ scp ekranis-enroll-Test-Pi.json admin@<IP_PI>:~/ekranis-enroll.json
pc$ scp ekranis-agent_<WERSJA>_all.deb admin@<IP_PI>:~
```

## 4. Instalacja z paczki

```
pi$ sudo install -d -m 700 -o admin -g admin /etc/ekranis
pi$ sudo install -m 600 -o admin -g admin ~/ekranis-enroll.json /etc/ekranis/ekranis-enroll.json
pi$ echo 'EKRANIS_NFS=<IP_SERWERA>:/srv/ekranis/media' | sudo tee /etc/default/ekranis-agent
pi$ sudo apt install ./ekranis-agent_<WERSJA>_all.deb
```

Paczka sama dopisuje repozytorium serwera z pliku rejestracyjnego, więc kolejne wersje przychodzą już przez `apt`
(punkt 6a).

Wi-Fi i stary skrypt prezentacji wyłącza skrypt dołączony do paczki (można go uruchamiać wielokrotnie, bez
`--enroll-file` zostawia obecną rejestrację):

```
pi$ sudo /opt/ekranis-agent/install/install-screen.sh --deb ~/ekranis-agent_<WERSJA>_all.deb --no-wifi
```

- `--no-wifi` odłącza Wi-Fi i usuwa zapisane sieci (pliki trafiają do `/root/ekranis-stare-<data>/`). Ekran ma działać
  po kablu; skrypt odmówi, jeśli łącze kablowe nie ma adresu.
- `--replace-legacy` tylko na ekranie ze starym skryptem: wyłącza `prezentacja.service` i `panel.service`. Bez tej
  opcji, gdy stary skrypt działa, agent się zainstaluje, ale odtwarzacz nie wystartuje.
- `--nfs <IP_SERWERA>:/srv/ekranis/media` zmienia udział z plikami (np. po przeniesieniu serwera).

### Co jest instalowane

Na Armbianie minimal (Debian 13) system ma już `python3` i `sudo`. Dochodzą:

| Pakiet | Po co |
| --- | --- |
| `ekranis-agent` | agent i usługi `ekranis-agent`, `ekranis-player` |
| `mpv` | odtwarzacz (obraz przez DRM, bez pulpitu); ciągnie ok. 190 bibliotek (ffmpeg, Mesa, czcionki), razem ok. 400 MB |
| `nfs-common` | montowanie udziału z plikami; Armbian ma wyłączone pakiety polecane (`APT::Install-Recommends "0"`), dlatego podajemy go wprost (od wersji 0.9.0 paczka agenta wymaga go sama) |
| `v4l-utils` | `cec-ctl`: usypianie i budzenie telewizora przez HDMI-CEC (Armbian minimal go nie ma) |

Niepotrzebne: środowisko graficzne, menedżer logowania, przeglądarka.

Dekodowanie wideo: na Armbianie Pi 5 dekoduje programowo (jądro Armbiana nie ma sterownika dekodera HEVC
z Pi 5, a mpv z Debiana nie obsługuje go). Przy 1080p to ok. 10% procesora i wystarcza; dekoder sprzętowy
byłby potrzebny dopiero przy 4K HEVC (wtedy Raspberry Pi OS Lite).

Za proxy z inspekcją TLS `apt update` może zgłaszać błąd SSL dla repozytorium Armbiana na GitHubie
(`github.armbian.com`); repozytoria Debiana działają, instalacja przechodzi.

NFS zadziała dopiero po akceptacji urządzenia (serwer wtedy dopisuje jego adres do eksportu). Do tego czasu i przy
każdej awarii NFS pliki płyną zapasowo po HTTPS.

## 5. Lista kontrolna

W kolumnie „Wynik” wpisz OK albo opis problemu.

| Nr | Test | Jak | Oczekiwane | Wynik |
| --- | --- | --- | --- | --- |
| T1 | Usługi działają | `pi$ systemctl is-active ekranis-agent ekranis-player` | `active` `active` | |
| T2 | Rejestracja | Panel → Urządzenia | „Test-Pi czeka na akceptację” w ciągu minuty; pliku `/etc/ekranis/ekranis-enroll.json` już nie ma | |
| T3 | Akceptacja | Kliknij **Zaakceptuj** | W ciągu minuty status OK, w logu agenta „Status urządzenia: active” | |
| T4 | Pierwsza treść | Wgraj obraz i film, utwórz playlistę, dodaj wpis w harmonogramie (cały dzień) dla grupy albo urządzenia | Ekran pokazuje treść w ciągu ~2 min | |
| T5 | NFS | `pi$ findmnt /mnt/ekranis/media` po T4; diagnostyka (sekcja „Dysk i NFS”) | Udział zamontowany tylko do odczytu, pliki czytane z NFS | |
| T6 | Czas obrazu | W playliście ustaw obrazowi 5 s, potem 20 s | Obraz trwa tyle, ile ustawiono (stoper) | |
| T7 | Obrót | Szczegóły urządzenia → Ustawienia → zmień obrót | Obraz obraca się w ciągu ~1–2 min bez restartu | |
| T8 | Dekodowanie wideo | Puść film H.264, potem HEVC. Podczas odtwarzania: `pi$ sudo /opt/ekranis-agent/install/diagnose.sh` (sekcja mpv), `top`, temperatura w panelu | Zanotuj `hwdec-current`, % CPU mpv, temperaturę i czy obraz jest płynny. Na Pi 5 z Armbianem `hwdec-current: no` jest oczekiwane (dekodowanie programowe, przy 1080p ok. 10% procesora) | |
| T9 | Zmiana bez czarnego ekranu | Dodaj pozycję do playlisty | Nowa pozycja wchodzi bez restartu mpv (`NRestarts` w diagnostyce bez zmian) | |
| T10 | Harmonogram | Dodaj wpis z priorytetem 50, startem za 5 min i długością 10 min | Ekran przełącza się o czasie i potem wraca | |
| T11 | Godziny pracy | Dodaj urządzeniu okno godzin pracy kończące się za 3 min, potem je usuń | Ekran gaśnie o czasie (monitor bez sygnału / TV w czuwaniu) i wraca po usunięciu okna | |
| T12 | Polecenia z panelu | Przeładuj, Synchronizuj, Restart odtwarzacza, Wygaś/Włącz ekran, Restart urządzenia | W zakładce Zdarzenia polecenia „Wykonane”; Pi faktycznie się restartuje | |
| T13 | Samonaprawa mpv | `pi$ sudo systemctl kill -s KILL ekranis-player` | mpv wraca w ~10 s z tą samą playlistą | |
| T14 | Brak sieci | Odłącz kabel sieciowy na 10 min | Ekran gra dalej; w panelu „Offline” po ~5 min; po podłączeniu „Online” w ciągu minuty | |
| T15 | Serwer wyłączony | `srv$ docker compose stop app nginx` na 10 min, potem `docker compose start app nginx` | Ekran gra dalej; po starcie serwera wszystko wraca | |
| T16 | Restart Pi bez sieci | Odłącz sieć i zrestartuj Pi | Po starcie gra z pamięci; zanotuj czas do pierwszego obrazu | |
| T17 | HDMI | Odłącz HDMI na 2 min | W panelu „HDMI odłączone” (jeśli system pokazuje stan HDMI); po podłączeniu wraca OK | |
| T18 | Odczyty | Szczegóły urządzenia → Przegląd | Temperatura, RAM, dysk, czas pracy mają wartości (zasilanie może być „—” bez `vcgencmd`) | |
| T19 | Zegar | `pi$ timedatectl` | `System clock synchronized: yes`, strefa Europe/Warsaw | |
| T20 | Stabilność | Zostaw na 24 h | Brak restartów odtwarzacza, brak ostrzeżeń w logach, temperatura bez dławienia | |
| T21 | Zrzut ekranu | Szczegóły urządzenia → **Zrób zrzut teraz** (przy obrocie 90° też) | W ciągu minuty w panelu jest zrzut zgodny z tym, co widać na ekranie, obrócony tak jak na ekranie | |
| T22 | Alert e-mail | Ustaw pocztę w panelu, potem odłącz sieć Pi na 10 min | Mail „Offline” po ~5–6 min, mail „Wróciło” po podłączeniu (wymaga danych SMTP) | |

## 6. Co zebrać

1. Wypełnioną tabelę z punktu 5.
2. Diagnostykę po T4 i po T20:

```
pi$ sudo /opt/ekranis-agent/install/diagnose.sh > ~/diagnostyka.txt 2>&1
pc$ scp admin@<IP_PI>:~/diagnostyka.txt .
```

Skrypt nie wypisuje klucza urządzenia ani tokenu.

3. Uwagi o płynności filmów z T8. Jeśli coś wyglądało źle, przyda się zdjęcie ekranu telefonem.

## 6a. Aktualizacja agenta

Instalacja dopisuje repozytorium agenta z serwera (`/etc/apt/sources.list.d/ekranis.sources`, klucz w
`/usr/share/keyrings/`, CA serwera tylko dla jego adresu w `/etc/apt/apt.conf.d/60ekranis`). Po aktualizacji
serwera:

```
pi$ sudo apt update && sudo apt upgrade
```

| Nr | Test | Jak | Oczekiwane | Wynik |
| --- | --- | --- | --- | --- |
| T26 | Instalacja skryptem | Skrypt z kreatora na czystym systemie (albo po wycofaniu) | Agent z repozytorium serwera, rejestracja, po akceptacji gra treść grupy | |
| T27 | Przycisk „Aktualizuj agenta” | Nowsza wersja na serwerze, przycisk na stronie ekranu albo akcja zbiorcza | Lista pokazuje „stara → nowa”, w ~1 min ekran zgłasza nową wersję | |
| T25 | Aktualizacja przez apt | Serwer w nowszej wersji, na Pi `apt update` i `apt upgrade` | `apt` pokazuje nowszą `ekranis-agent` z serwera, po aktualizacji agent startuje w nowej wersji, panel pokazuje ją w Informacjach | |

## 7. Wycofanie ekranu

Z panelu: Urządzenia → ekran → Ustawienia → **Wycofaj ekran** (agent sam się odinstaluje i zniknie z panelu).
Na Pi to samo:

```
pi$ sudo ekranis-uninstall              # zgłasza serwerowi i odinstalowuje
pi$ sudo ekranis-uninstall --offline    # gdy ekran już usunięty w panelu albo serwera nie ma
```

Usuwane są: usługi, kod agenta, klucz i ustawienia, pobrane pliki, wpis NFS z `/etc/fstab`, sudoers. Zostają mpv
i `nfs-common`. Do sprawdzenia w teście:

| Nr | Test | Jak | Oczekiwane | Wynik |
| --- | --- | --- | --- | --- |
| T23 | Wycofanie z panelu | **Wycofaj ekran** | W ciągu ~1–2 min ekran znika z panelu, w Dzienniku zmian „wyrejestrowanie”; na Pi `systemctl status ekranis-agent` → brak usługi, `grep ekranis /etc/fstab` pusty, `/etc/ekranis` i `/var/lib/ekranis` nie istnieją, `findmnt /mnt/ekranis/media` pusty | |
| T24 | Ponowne dodanie | Nowy skrypt instalacyjny z panelu (punkt 3) | Ekran wraca jak nowy | |

Powrót do starego rozwiązania na ekranie, który je miał:

```
pi$ sudo ekranis-uninstall
pi$ sudo systemctl enable --now prezentacja.service panel.service
```

Pliki starego rozwiązania (`/home/admin/mp4`, `/home/admin/prezentacja.py`, `/home/admin/panel`) nie są ruszane przez
instalację.

## 8. Przeniesienie na inny serwer

Gdy ekran ma przejść na inny serwer, dostaje nowy plik rejestracyjny z tamtego panelu:

```
pi$ sudo systemctl stop ekranis-agent
pi$ sudo rm /etc/ekranis/device.json /var/lib/ekranis/manifest_*.json
pi$ sudo install -m 600 -o admin -g admin ~/ekranis-enroll.json /etc/ekranis/ekranis-enroll.json
pi$ sudo sed -i 's#^[^ ]* /mnt/ekranis/media #<NOWY_SERWER>:/srv/ekranis/media /mnt/ekranis/media #' /etc/fstab
pi$ sudo sed -i 's#^EKRANIS_NFS=.*#EKRANIS_NFS=<NOWY_SERWER>:/srv/ekranis/media#' /etc/default/ekranis-agent
pi$ sudo systemctl daemon-reload && sudo systemctl start ekranis-agent
```

Wpis NFS w `/etc/fstab` trzeba zmienić ręcznie (jak wyżej): `setup.sh` dopisuje go tylko wtedy, gdy go jeszcze nie ma.

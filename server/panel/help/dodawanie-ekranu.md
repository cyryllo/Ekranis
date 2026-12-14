---
tytul: Dodawanie ekranu
opis: Rejestracja nowego Raspberry Pi: plik rejestracyjny, instalacja agenta, akceptacja. Także wiele ekranów naraz.
ikona: plus-circle
dla: admin
kolejnosc: 110
---
# Dodawanie ekranu

Nowy ekran (Raspberry Pi z Armbianem i telewizorem) dołącza do systemu przez **plik rejestracyjny**: jednorazowy plik z adresem serwera i tokenem. Po pierwszym połączeniu urządzenie dostaje własny klucz, a token przestaje działać.

## Jeden ekran

### Krok 1. Wpisz dane ekranu

W menu kliknij **Dodaj urządzenie**.

![Dane nowego ekranu](../static/panel/help/dodaj-krok1.png)

1. **Nazwa urządzenia**: tak ekran będzie widoczny w panelu, np. „Recepcja-TV1”.
2. **Grupa**: ekran od razu dostanie treści tej grupy. Można zostawić „(bez grupy)” i przypisać później.
3. **Ważność pliku**: po tym czasie nieużyty plik przestaje działać (domyślnie 7 dni).
4. **Obrót obrazu**: 90° albo 270° dla telewizorów zawieszonych pionowo.

Kliknij **Wygeneruj plik rejestracyjny**.

### Krok 2. Pobierz skrypt instalacyjny

![Pliki instalacyjne gotowe](../static/panel/help/dodaj-krok2.png)

Kliknij **Pobierz skrypt**. Plik `ekranis-install-<nazwa>.sh` zawiera wszystko, czego ekran potrzebuje (adres serwera, jednorazowy token, certyfikat), i działa tylko raz, do daty ważności. **Sam plik rejestracyjny** przydaje się tylko przy instalacji z paczki `.deb`. Następnie kliknij **Dalej: instalacja**.

### Krok 3. Zainstaluj agenta na ekranie

![Polecenia instalacji](../static/panel/help/dodaj-krok3.png)

Skopiuj skrypt na ekran (Raspberry Pi albo inny komputer z Armbianem lub Debianem; zalecany jest Armbian Minimal, konto `admin`, sieć po kablu), np. przez `scp` albo pendrive, i uruchom:

```
sudo bash ekranis-install-<nazwa>.sh --no-wifi
```

Skrypt instaluje agenta, odtwarzacz mpv i usługi systemowe z repozytorium tego serwera. `--no-wifi` odłącza Wi-Fi (bez tej opcji zostaje). Gdy ekran nie widzi serwera w trakcie instalacji, użyj sposobu **Paczka .deb**. Po instalacji usuń skrypt z ekranu (zawiera token).

Instalacja dopisuje na ekranie repozytorium agenta z tego serwera. Nowsze wersje agenta (po aktualizacji serwera)
ekran dostaje zwykłym poleceniem `sudo apt update && sudo apt upgrade`.

> **Uwaga:** Opcja `--replace-legacy` (albo `EKRANIS_REPLACE_LEGACY=yes`) wyłącza dotychczasowy skrypt prezentacji na tym urządzeniu. Bez niej agent działa, ale odtwarzacz nie przejmie ekranu.

Kliknij **Dalej: czekaj na połączenie**.

### Krok 4. Zaakceptuj urządzenie

![Czekamy na urządzenie](../static/panel/help/dodaj-krok4.png)

Gdy agent wystartuje, urządzenie pojawi się na tej stronie (odświeża się sama). Sprawdź nazwę, adres IP i numer seryjny i kliknij **Zaakceptuj**. Od tej chwili ekran pobiera treści i serwer udostępnia mu pliki przez NFS.

> **Wskazówka:** Urządzenia czekające na akceptację widać też w **Urządzeniach** z szarym stanem „Oczekuje”. Nieznane urządzenie można tam **Odrzucić**.

## Wiele ekranów naraz

Na stronie **Dodaj urządzenie** wybierz dodawanie wielu urządzeń.

![Wiele urządzeń z pliku CSV](../static/panel/help/dodaj-wiele.png)

1. Kliknij **Pobierz wzór CSV**: kolumny `nazwa`, `grupa`, `obrót` (separator przecinek albo średnik). Grupę podaj nazwą albo ścieżką, np. `Budynek A / Recepcja`.
2. Wgraj wypełniony plik. Panel pokaże podgląd i sprawdzi każdy wiersz.
3. Kliknij **Wygeneruj paczkę ZIP**: w środku osobny plik rejestracyjny dla każdego ekranu.

## Gdy urządzenie się nie pojawia

| Objaw | Co sprawdzić |
| --- | --- |
| nic na liście po kilku minutach | czy Pi ma sieć i widzi serwer (`curl -k https://<serwer>/`); `journalctl -u ekranis-agent` na Pi |
| „token nieważny” w logu agenta | plik wygasł albo był już użyty: wygeneruj nowy |
| ekran zaakceptowany, ale czarny | czy działa usługa `ekranis-player`; czy grupa ma wpis w harmonogramie |

---
tytul: Kopie zapasowe i NAS
opis: Codzienne kopie, kopia na żądanie, przywracanie bazy, kopia poza serwerem na NAS (SMB albo SSH).
ikona: download
dla: admin
kolejnosc: 150
---
# Kopie zapasowe i NAS

Serwer co noc (ok. 2:30) robi kopię: **bazy** (ekrany, playlisty, harmonogram, użytkownicy, ustawienia), **konfiguracji** (z kluczem certyfikatów), **plików** z biblioteki i **oryginałów prezentacji**. Kopie bazy są trzymane 14 dni; pliki są kopiowane przyrostowo.

Wszystko jest w **Ustawienia → Kopie zapasowe**.

![Kopie zapasowe](../static/panel/help/kopie-stan.png)

1. **Stan**: ostatnia kopia, następna automatyczna, miejsce na dysku. Ostrzeżenie pojawia się, gdy kopia jest starsza niż 36 h albo gdy nie ma kopii poza serwerem.
2. **Zrób kopię teraz**: np. przed większymi zmianami.
3. **Dostępne kopie**: data, rodzaj (automatyczna, ręczna, przed odtworzeniem), kto zlecił, rozmiar.
4. **Historia operacji**: wyniki z dziennikiem; przetrwa przywrócenie kopii.

## Przywracanie bazy

### Krok 1. Wybierz kopię

Na liście **Dostępne kopie** znajdź kopię sprzed problemu.

### Krok 2. Potwierdź

Wpisz słowo **PRZYWRÓĆ** w polu obok kopii i kliknij **Przywróć**.

### Krok 3. Poczekaj

Serwer najpierw robi kopię bieżącej bazy (rodzaj „przed odtworzeniem”), więc przywrócenie da się cofnąć. Potem podmienia bazę. Panel jest niedostępny przez ok. pół minuty, a potem trzeba zalogować się ponownie. Ekrany grają w tym czasie ze swojej pamięci.

> **Uwaga:** Przywrócenie cofa **wszystkie** zmiany w panelu od czasu kopii (playlisty, harmonogram, użytkownicy). Pliki i konfigurację przywraca się na serwerze, według instrukcji serwera.

## Kopia poza serwerem (NAS)

Kopia na tym samym dysku nie chroni przed awarią dysku. Po każdej kopii serwer może wysłać całość na NAS; na NAS nic nie jest kasowane.

![Ustawienia NAS](../static/panel/help/kopie-nas.png)

### Krok 1. Wybierz rodzaj

- **Udział SMB** (Windows, Synology, QNAP, OpenMediaVault): **Udział** w postaci `//serwer/udział`, **Folder w udziale**, **Użytkownik**, **Hasło**, opcjonalnie **Domena**, **Port** (445) i **Wersja SMB**.
- **rsync przez SSH**: **Serwer**, **Port SSH** (22), **Użytkownik** i **Katalog na NAS**.

### Krok 2. Zapisz

Kliknij **Zapisz**. Hasło SMB zapisuje się tylko na serwerze; panel pokazuje jedynie „hasło jest zapisane”. Przy SSH serwer generuje swój klucz i pokazuje jego **część publiczną**: dodaj ją na NAS do `~/.ssh/authorized_keys` użytkownika kopii (w OpenMediaVault: Użytkownicy → klucze publiczne).

### Krok 3. Sprawdź połączenie

Kliknij **Sprawdź połączenie**: serwer zapisze i usunie plik próbny na NAS. Wynik pojawi się w wierszu „Ostatni test połączenia”. Potem **Wyślij teraz** robi nową kopię i wysyła ją na NAS.

| Komunikat | Co zrobić |
| --- | --- |
| nie udało się zamontować … (Permission denied) | sprawdź użytkownika, hasło i domenę; prawo zapisu do udziału |
| could not connect | adres, port, czy NAS jest włączony i dostępny z serwera |
| połączenie SSH nieudane: Permission denied (publickey) | klucz publiczny nie został dodany na NAS |
| brak pakietu cifs-utils | poproś administratora serwera o instalację |

[English](README.md) | **Polski**

<img src="docs/ekranis-logo.svg" alt="Ekranis" height="64">

# Ekranis: ekrany informacyjne pod jedną kontrolą

Ekranis to darmowy system do zarządzania ekranami informacyjnymi (digital signage) w firmie, szkole czy urzędzie. Z jednego panelu w przeglądarce wgrywasz filmy, obrazy i prezentacje, układasz je w playlisty, planujesz, co i kiedy ma grać na których ekranach, i widzisz, czy każdy ekran działa. Ekranami są tanie komputery jednopłytkowe (Raspberry Pi i inne płytki z Armbianem) podłączone do telewizorów albo monitorów.

Całość działa w Twojej sieci, bez chmury, abonamentu i kont w zewnętrznych usługach.

> **Już wkrótce.** Ekranis 0.9.4 przechodzi ostatnie testy na Raspberry Pi 5 z Armbianem i na komputerze z Debianem. Kod trafi tutaj po pozytywnych testach, jako wersja 1.0, na licencji AGPL-3.0.
>
> Potrzebujesz dziś tylko **jednego** ekranu? Zobacz młodszego brata, **[Ekranis Solo](https://github.com/cyryllo/Ekranis-solo)**: kiosk na jeden ekran z panelem WWW na urządzeniu, interfejsy dotykowe w HTML, gotowy pakiet `.deb`.

![Pulpit: stan wszystkich ekranów ze zrzutem tego, co pokazują](docs/zrzuty/pulpit.png)

## Co potrafi

**Treści**
- Biblioteka mediów: wideo (MP4, MOV, MKV, WEBM), obrazy (JPG, PNG, GIF, WEBP), foldery, tagi, daty ważności („ważne do”), miniatury i podgląd w przeglądarce.
- Prezentacje PowerPoint, LibreOffice i PDF zamieniane automatycznie na film MP4 albo osobne slajdy. Czas slajdu i tryb można później zmienić bez ponownego wgrywania.
- Playlisty z kolejnością i czasem wyświetlania każdego obrazu.
- Tygodniowy harmonogram z priorytetami: osobno dla grup ekranów (z dziedziczeniem w podgrupach) albo pojedynczych ekranów, z godzinami, dniami tygodnia i okresem obowiązywania.

**Ekrany**
- Dodawanie ekranu skryptem instalacyjnym z panelu (jednorazowy klucz w środku); nowy ekran czeka na akceptację.
- Aktualizacje agenta z repozytorium APT na serwerze: przyciskiem w panelu albo `apt upgrade`, bez internetu; wycofanie ekranu jednym przyciskiem (ekran sam się odinstalowuje).
- Grupy i podgrupy (np. firma → budynek → recepcja).
- Godziny pracy: poza nimi ekran jest wygaszany (telewizor w stan czuwania przez HDMI-CEC albo monitor bez sygnału).
- Ekran gra z lokalnej kopii plików, więc awaria sieci albo serwera go nie gasi.
- Polecenia zdalne: przeładowanie playlisty, synchronizacja, restart odtwarzacza i urządzenia, wygaszenie.

**Monitoring i administracja**
- Stan każdego ekranu na żywo: online/offline, odłączony kabel HDMI, zawieszony obraz, synchronizacja, zrzut tego, co jest na ekranie.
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
    subgraph pi["Ekran (Raspberry Pi, Armbian)"]
        agent["Agent Ekranis"] --> cache[("Lokalna kopia<br/>plików")] --> mpv["mpv"]
    end
    mpv -- HDMI --> tv["Telewizor<br/>albo monitor"]
```

- **Serwer** wylicza dla każdego ekranu manifest: co ma grać, kiedy i w jakich plikach (sumy sha256).
- **Agent** na ekranie co minutę wysyła raport o stanie, pobiera manifest i polecenia, ściąga brakujące pliki do lokalnej kopii i dopiero gdy ma komplet, przełącza odtwarzacz na nową playlistę.
- Pliki płyną po NFS (tylko do odczytu, osobny dostęp dla każdego adresu IP ekranu), a gdy NFS nie działa, po HTTPS.
- Agent korzysta wyłącznie z biblioteki standardowej Pythona; obraz wyświetla [mpv](https://mpv.io/).

## Wymagania

| | |
| --- | --- |
| **Serwer** | Linux (Debian 12/13 albo Ubuntu 24.04) z Dockerem; na 20–30 ekranów: 4–8 vCPU, 8 GB RAM, dysk ok. 2× rozmiar biblioteki mediów |
| **Ekran** | Raspberry Pi z [Armbianem](https://www.armbian.com/) (albo inny komputer z Debianem), telewizor lub monitor, sieć przewodowa |
| **Sieć** | serwer i ekrany w jednej sieci wewnętrznej; serwer NTP (ekrany i serwer muszą mieć ten sam czas) |

## Licencja

Copyright (C) 2026 Cyryl Sochacki. Ekranis będzie wolnym oprogramowaniem na licencji [GNU Affero General Public License](https://www.gnu.org/licenses/agpl-3.0.html) w wersji 3 (AGPL-3.0-only).

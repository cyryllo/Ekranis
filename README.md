**Polski** | [English](README.en.md) | [Strona i instrukcja](https://cyryllo.github.io/Ekranis/)

<img src="server/panel/static/panel/brand/ekranis-logo.svg" alt="Ekranis" height="64">

# Ekranis: ekrany informacyjne pod jedną kontrolą

Ekranis to darmowy system do zarządzania ekranami informacyjnymi (digital signage) w firmie, szkole czy urzędzie.
Z jednego panelu w przeglądarce wgrywasz filmy, obrazy i prezentacje, układasz je w playlisty, planujesz, co
i kiedy ma grać na których ekranach, i widzisz, czy każdy ekran działa. Ekranami są tanie komputery Raspberry Pi
z Armbianem podłączone do telewizorów albo monitorów.

Całość działa w Twojej sieci, bez chmury, abonamentu i kont w zewnętrznych usługach.

![Pulpit: stan wszystkich ekranów ze zrzutem tego, co pokazują](docs/zrzuty/pulpit.png)

> **Stan projektu:** wersja 0.9.6, przed wydaniem 1.0 (testy na Raspberry Pi w toku). Panel, pomoc i dokumentacja
> po polsku i po angielsku. Zmiany: [CHANGELOG.md](CHANGELOG.md).
>
> Potrzebujesz tylko **jednego** ekranu? Zobacz **[Ekranis Solo](https://github.com/cyryllo/Ekranis-solo)**:
> kiosk na jeden ekran z panelem WWW na urządzeniu.

## Co potrafi

- **Treści:** filmy, obrazy oraz prezentacje PowerPoint i PDF (zamieniane automatycznie na film albo slajdy),
  foldery, tagi i daty ważności.
- **Playlisty i harmonogram:** kolejność i czas wyświetlania, tygodniowy plan z priorytetami dla grup ekranów
  albo pojedynczych ekranów.
- **Ekrany:** instalacja jednym skryptem z panelu, grupy i podgrupy, godziny pracy (usypianie telewizora przez
  HDMI-CEC), polecenia zdalne, aktualizacje z serwera. Ekran gra z lokalnej kopii, więc awaria sieci go nie gasi.
- **Monitoring:** stan każdego ekranu na żywo ze zrzutem obrazu, alerty e-mail (np. ekran offline, odłączony HDMI).
- **Administracja:** role i ograniczenie operatorów do grup ekranów, dziennik zmian, kopie zapasowe z panelu
  (także na NAS), pomoc krok po kroku w panelu.

<table>
<tr>
<td width="50%"><img src="docs/zrzuty/biblioteka.png" alt="Biblioteka mediów"><br><sub>Biblioteka mediów</sub></td>
<td width="50%"><img src="docs/zrzuty/harmonogram.png" alt="Harmonogram tygodnia"><br><sub>Harmonogram tygodnia</sub></td>
</tr>
</table>

## Jak to działa

![Schemat: przeglądarka, serwer, ekran z agentem i mpv, telewizor](docs/zrzuty/schemat.svg)

Serwer wylicza dla każdego ekranu, co i kiedy ma grać. Agent na ekranie co minutę zgłasza stan, ściąga brakujące
pliki do lokalnej kopii (po NFS tylko do odczytu, zapasowo po HTTPS) i dopiero z kompletem przełącza odtwarzacz
[mpv](https://mpv.io/) na nową playlistę. Szczegóły: [docs/koncepcja-ekranis.md](docs/koncepcja-ekranis.md).

## Wymagania

| | |
| --- | --- |
| **Serwer** | Linux (Debian 12/13 albo Ubuntu 24.04) z Dockerem; na 20–30 ekranów: 4–8 vCPU, 8 GB RAM |
| **Ekran** | Raspberry Pi z [Armbianem](https://www.armbian.com/) (zalecany Armbian Minimal), telewizor lub monitor, sieć po kablu |
| **Sieć** | serwer i ekrany w jednej sieci wewnętrznej, wspólny serwer czasu (NTP) |

## Jak zacząć

Serwer działa w Dockerze z gotowego obrazu `ghcr.io/cyryllo/ekranis-server`. Na czystym Debianie:

```bash
sudo git clone https://github.com/cyryllo/Ekranis.git /opt/ekranis
sudo bash /opt/ekranis/deploy/host/install-dev-host.sh --no-web-stack --ip <IP_SERWERA>
sudo docker compose -f /opt/ekranis/deploy/docker-compose.yml exec app python manage.py createsuperuser
```

Potem w panelu `https://<IP_SERWERA>/panel/`: **Dodaj urządzenie**, pobierz skrypt i uruchom go na Raspberry Pi.

| | |
| --- | --- |
| Instrukcja użytkownika | [cyryllo.github.io/Ekranis/instrukcja](https://cyryllo.github.io/Ekranis/instrukcja/) (ta sama co **Pomoc** w panelu) |
| Instalacja serwera (certyfikat, NFS, kopie, aktualizacje) | [docs/serwer-instalacja.md](docs/serwer-instalacja.md) |
| Instalacja ekranu | [docs/test-na-pi.md](docs/test-na-pi.md) |
| Dla programistów (panel na własnym komputerze, testy, budowa obrazu) | [docs/rozwoj.md](docs/rozwoj.md) |

Zgłoszenia błędów i propozycje zmian są mile widziane.

## Licencja

Copyright (C) 2026 Cyryl Sochacki. Ekranis jest wolnym oprogramowaniem na licencji
[GNU Affero General Public License](LICENSE) w wersji 3 (AGPL-3.0-only), bez jakiejkolwiek gwarancji. Kto udostępnia
zmodyfikowaną wersję panelu innym przez sieć, musi im udostępnić jej kod źródłowy. Licencje zależności, czcionek
i HTMX: [docs/licencje.md](docs/licencje.md).

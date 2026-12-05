<img src="https://raw.githubusercontent.com/cyryllo/Ekranis-solo/main/panel/static/marka/ekranis-logo.svg" alt="Ekranis" height="64">

**English** | [Polski](#polski)

# Ekranis: many information screens under one control

> **Coming soon.** Ekranis is finishing its final tests (version 0.9.4, tested on a Raspberry Pi 5 with Armbian and on a Debian computer). The code will be published here after positive tests, as version 1.0, under the AGPL-3.0 license.
>
> Need just **one** screen today? See its little brother **[Ekranis Solo](https://github.com/cyryllo/Ekranis-solo)**: a one-screen kiosk with a web panel on the device.

Ekranis is a free digital signage system for a company, school or office. From one web panel you upload videos, pictures and presentations, arrange them in playlists, plan what plays on which screens and when, and see whether every screen works. The screens are cheap single-board computers (Raspberry Pi and others with Armbian) connected to TVs or monitors.

Everything runs in your own network: no cloud, no subscription, no accounts in external services.

## What it will do

- **Content**: media library (videos, pictures, folders, tags, expiry dates), PowerPoint, LibreOffice and PDF presentations converted automatically to a video or slides, playlists with order and picture time
- **Schedule**: a weekly plan with priorities for groups of screens (with sub-groups) or single screens
- **Screens**: added with an install script from the panel, updated from the server's own APT repository, grouped (company → building → reception), working hours with the TV switched off over HDMI-CEC, playing from a local copy, so a network or server failure does not blank them
- **Monitoring**: live status (online, HDMI cable unplugged, frozen picture, sync), a screenshot of what each screen shows, e-mail alerts
- **Administration**: roles (administrator, content operator limited to chosen groups), change log, backups to a NAS, help with step-by-step screenshots

The server runs in Docker (Django, PostgreSQL, Celery, nginx); the screens run Armbian with a small agent and mpv.

---

<a id="polski"></a>

[English](#ekranis-many-information-screens-under-one-control) | **Polski**

# Ekranis: wiele ekranów informacyjnych pod jedną kontrolą

> **Już wkrótce.** Ekranis przechodzi ostatnie testy (wersja 0.9.4, testy na Raspberry Pi 5 z Armbianem i na komputerze z Debianem). Kod trafi tutaj po pozytywnych testach, jako wersja 1.0, na licencji AGPL-3.0.
>
> Potrzebujesz dziś tylko **jednego** ekranu? Zobacz młodszego brata, **[Ekranis Solo](https://github.com/cyryllo/Ekranis-solo)**: kiosk na jeden ekran z panelem WWW na urządzeniu.

Ekranis to darmowy system do zarządzania ekranami informacyjnymi (digital signage) w firmie, szkole czy urzędzie. Z jednego panelu w przeglądarce wgrywasz filmy, obrazy i prezentacje, układasz je w playlisty, planujesz, co i kiedy ma grać na których ekranach, i widzisz, czy każdy ekran działa. Ekranami są tanie komputery jednopłytkowe (Raspberry Pi i inne z Armbianem) podłączone do telewizorów albo monitorów.

Wszystko działa w Twojej sieci: bez chmury, abonamentu i kont w zewnętrznych usługach.

## Co będzie potrafił

- **Treści**: biblioteka mediów (filmy, obrazy, foldery, tagi, daty ważności), prezentacje PowerPoint, LibreOffice i PDF zamieniane automatycznie na film albo slajdy, playlisty z kolejnością i czasem wyświetlania
- **Harmonogram**: tygodniowy plan z priorytetami dla grup ekranów (z podgrupami) albo pojedynczych ekranów
- **Ekrany**: dodawane skryptem instalacyjnym z panelu, aktualizowane z repozytorium APT na serwerze, grupy (firma → budynek → recepcja), godziny pracy z wyłączaniem telewizora przez HDMI-CEC, odtwarzanie z lokalnej kopii, więc awaria sieci albo serwera ich nie gasi
- **Monitoring**: stan na żywo (online, odłączony kabel HDMI, zawieszony obraz, synchronizacja), zrzut tego, co jest na ekranie, powiadomienia e-mail
- **Administracja**: role (administrator, operator treści ograniczony do wybranych grup), dziennik zmian, kopie zapasowe na NAS, pomoc ze zrzutami ekranu krok po kroku

Serwer działa w Dockerze (Django, PostgreSQL, Celery, nginx); ekrany to Armbian z małym agentem i mpv.

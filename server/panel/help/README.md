# Pomoc Ekranis (instrukcja użytkownika)

Te same pliki wyświetla panel pod „Pomoc” (lewy dolny róg): kafle tematów, wyszukiwarka, kroki ze zrzutami.
Zrzuty ekranu odświeża `tools/make_help_screenshots.py` (opis w pliku).

| Temat | Dla kogo | Opis |
| --- | --- | --- |
| [Pierwsze kroki](pierwsze-kroki.md) | wszyscy | Logowanie, menu i pulpit. Od czego zacząć, gdy otwierasz panel pierwszy raz. |
| [Biblioteka mediów](biblioteka.md) | wszyscy | Wgrywanie filmów i obrazów, foldery, podgląd, daty ważności i usuwanie materiałów. |
| [Prezentacje PowerPoint i PDF](prezentacje.md) | wszyscy | Wgrywanie PPTX i PDF, zamiana na film albo osobne slajdy, czas slajdu, błędy konwersji. |
| [Playlisty](playlisty.md) | wszyscy | Tworzenie playlist, kolejność, czas wyświetlania obrazów i sprawdzanie, gdzie playlista gra. |
| [Harmonogram i priorytety](harmonogram.md) | wszyscy | Która playlista gra na których ekranach, w jakie dni i godziny. Jak działają priorytety i grupy. |
| [Najczęstsze pytania](pytania.md) | wszyscy | Krótkie odpowiedzi na typowe sytuacje: brak zmian na ekranie, czarny ekran, zacinający się film. |
| [Dodawanie ekranu](dodawanie-ekranu.md) | administratorzy | Rejestracja nowego Raspberry Pi: plik rejestracyjny, instalacja agenta, akceptacja. Także wiele ekranów naraz. |
| [Urządzenia](urzadzenia.md) | administratorzy | Stan ekranów, zrzuty, zdalne polecenia (przeładowanie, restart), ustawienia, blokowanie. |
| [Grupy ekranów](grupy.md) | administratorzy | Porządkowanie ekranów w drzewo grup (budynki, piętra, miejsca) i przypisywanie treści całym grupom. |
| [Alerty i powiadomienia e-mail](alerty.md) | administratorzy | Kiedy ekran trafia na listę problemów, kiedy idzie e-mail, cisza nocna i konfiguracja poczty. |
| [Kopie zapasowe i NAS](kopie-zapasowe.md) | administratorzy | Codzienne kopie, kopia na żądanie, przywracanie bazy, kopia poza serwerem na NAS (SMB albo SSH). |
| [Użytkownicy, role i dziennik zmian](uzytkownicy.md) | administratorzy | Zakładanie kont, role administratora i operatora, wyłączanie dostępu oraz dziennik zmian. |

Nowy temat: plik `<nazwa>.md` z nagłówkiem (`tytul`, `opis`, `ikona`, `dla: wszyscy|admin`, `kolejnosc`).
Kroki: `### Krok 1. …`; ramki: `> **Wskazówka:** …` albo `> **Uwaga:** …`; zrzuty: `![Podpis](../static/panel/help/plik.png)`.

Podpowiedzi „?” w panelu: `{% help_link "harmonogram" "priorytety" %}` w szablonie prowadzi do rozdziału (kotwica
polskiego nagłówka). Wersja angielska (`en/`) musi mieć te same nagłówki w tej samej kolejności: link trafia w nagłówek
o tym samym numerze. Pilnuje tego test `panel.test_help.HelpLinkTests`; po zmianie nagłówka popraw też szablony.

---
tytul: Urządzenia
opis: Stan ekranów, zrzuty, zdalne polecenia (przeładowanie, restart), ustawienia, blokowanie.
ikona: monitor
dla: admin
kolejnosc: 120
---
# Urządzenia

Lista **Urządzenia** pokazuje wszystkie ekrany: stan, grupę, adres IP, aktualną playlistę i ostatni kontakt z serwerem.

## Lista urządzeń

![Lista urządzeń](../static/panel/help/urzadzenia-lista.png)

1. **Filtry**: wyszukiwanie, grupa i stan.
2. **Stan** każdego ekranu. Najważniejsze stany opisuje tabela niżej.
3. **Akcje zbiorcze**: zaznacz ekrany i wybierz **Zaakceptuj**, **Odrzuć**, **Przeładuj playlistę**, **Synchronizuj**, **Restart odtwarzacza** albo **Aktualizuj agenta**.

| Stan | Znaczenie | Co zrobić |
| --- | --- | --- |
| OK | ekran działa i gra | — |
| Offline | brak raportu od ponad 5 minut | sprawdź zasilanie i sieć |
| Odtwarzacz nie działa | agent działa, mpv nie odpowiada | **Restart odtwarzacza** |
| Obraz zamrożony | film stoi w miejscu | **Restart odtwarzacza** |
| Czarny obraz | zrzut ekranu jest prawie czarny | sprawdź treść i telewizor |
| HDMI odłączone | brak telewizora na wyjściu | kabel, zasilanie telewizora |
| Niedobór napięcia / Wysoka temperatura | problem zasilacza albo chłodzenia Pi | wymień zasilacz, popraw wentylację |
| Mało miejsca | dysk Pi prawie pełny | sprawdź kartę pamięci |
| Synchronizacja | ekran pobiera nowe pliki | poczekaj |
| Wygaszony | poza godzinami pracy albo wygaszony ręcznie; to nie awaria | **Włącz ekran**, jeśli ma grać teraz |
| Oczekuje / Zablokowane | czeka na akceptację / zablokowany | **Zaakceptuj** albo zostaw |

> **Wskazówka:** Lista i strona ekranu odświeżają się same co minutę (napis w prawym dolnym rogu, tam też **wyłącz**). Czekają, gdy coś wpisujesz albo zaznaczasz, i gdy karta przeglądarki jest w tle.

## Szczegóły urządzenia

Kliknij nazwę ekranu.

![Szczegóły urządzenia](../static/panel/help/urzadzenie-szczegoly.png)

1. **Polecenia** w nagłówku strony:
   - **Przeładuj playlistę**: ekran od nowa wczytuje treść,
   - **Synchronizuj**: natychmiast sprawdza i pobiera pliki,
   - **Restart odtwarzacza**: uruchamia ponownie mpv (pomaga na zamrożony obraz),
   - **Restart urządzenia**: ponowne uruchomienie Raspberry Pi,
   - **Wygaś ekran** / **Włącz ekran**: ręcznie, do najbliższej zmiany według godzin pracy (np. „Włącz ekran” wieczorem działa do rana),
   - **Aktualizuj agenta do X** (widoczny, gdy serwer ma nowszą wersję): ekran sam pobiera i instaluje nowego agenta, w ciągu ok. minuty.
2. **Zakładki**: Przegląd, Harmonogram, Zdarzenia, Ustawienia.
3. **Na ekranie teraz**: ostatni zrzut ekranu i grana pozycja. **Zrób zrzut teraz** odświeża zrzut w ciągu minuty.
4. **Stan urządzenia**: temperatura, obciążenie, pamięć, wolne miejsce, HDMI, zasilanie i czas działania.

Na zakładce **Przegląd** są też **Synchronizacja** (wersja treści i źródło plików: NFS albo HTTPS) oraz **Informacje** (model, system, wersja agenta, numer seryjny, adres IP).

## Aktualizacja agenta

Po aktualizacji serwera ekrany ze starszym agentem są wyróżnione na liście w kolumnie **Agent** (np. „0.9.2 → 0.9.3”), a filtr **Starszy agent** pokazuje tylko je. Zaznacz je i wybierz **Aktualizuj agenta** (albo użyj przycisku na stronie ekranu). Ekran pobiera nową wersję z repozytorium serwera, bez dostępu do internetu, i po chwili zgłasza się już z nowym numerem. Ręcznie na ekranie: `sudo apt update && sudo apt upgrade`.

| Zakładka | Co zawiera |
| --- | --- |
| Harmonogram | **Co obowiązuje na tym ekranie** (wpisy z grup i samego urządzenia, link **Otwórz harmonogram**) oraz **Godziny pracy ekranu**: skąd pochodzą i własne okna tego ekranu (dodawanie, **Edytuj**, **Usuń**), patrz [Grupy](grupy.md#godziny-pracy-ekranow) |
| Zdarzenia | **Zdarzenia** zgłaszane przez ekran i **Ostatnie polecenia** z wynikiem |
| Ustawienia | **Ustawienia urządzenia**, **Wycofaj ekran** i **Zablokuj urządzenie** |

## Ustawienia urządzenia

Na zakładce **Ustawienia** zmienisz **Nazwę**, **Grupy** (ekran może należeć do kilku), **Obrót obrazu** i **Profil wyświetlania**. Kliknij **Zapisz zmiany**; ekran dostanie je przy najbliższym raporcie.

![Ustawienia urządzenia](../static/panel/help/urzadzenie-ustawienia.png)

## Profile wyświetlania

Profil to największa rozdzielczość filmu, jaką dostaje ekran. Domyślny profil **1080p** (1920×1080, H.264)
pasuje do Raspberry Pi 5, które dekoduje filmy programowo: film 4K grałby nierówno. Filmy większe od profilu
serwer zmniejsza w tle zaraz po wgraniu (materiał ma wtedy stan **W przygotowaniu**), a mniejsze ekran dostaje
w oryginale. Orientacja nie ma znaczenia: profil 1920×1080 obejmuje też film pionowy 1080×1920.

W **Ustawienia → Profile wyświetlania** możesz dodać własny profil, np. **4K** 3840×2160 dla ekranu, który
płynnie odtwarza większe filmy, i wybrać go w ustawieniach tego ekranu. Po dodaniu profilu serwer przygotowuje
w tle wersje filmów z biblioteki; do tego czasu ekran gra oryginały. Ekrany bez wybranego profilu używają
domyślnego, a **Ustaw jako domyślny** zmienia go dla nich wszystkich naraz. Gdy przygotowanie filmu się nie
uda, ekran gra oryginał, a przy profilu widać liczbę błędów i przycisk **Ponów**. Na stronie materiału
w bibliotece widać, jakie wersje przygotowano.

## Wyciszanie alertów

Przy planowanych pracach (np. wymiana telewizora) wybierz w nagłówku strony urządzenia **Wycisz 1 h / 8 h / 24 h**. Panel nadal pokazuje stan, ale nie wysyła e-maili. **Wyłącz wyciszenie** przywraca powiadomienia.

## Wycofanie ekranu

Ekran, który przestaje być używany (demontaż, wymiana Pi), wycofujesz z zakładki **Ustawienia**.

- **Wycofaj ekran**: przy najbliższym raporcie (do minuty) ekran sam odinstaluje agenta (klucz, pobrane pliki, wpis NFS w `/etc/fstab`) i zniknie z panelu razem ze swoimi wpisami harmonogramu i godzinami pracy. Odtwarzacz mpv zostaje na Pi. Do czasu wykonania karta pokazuje „Wycofanie czeka na ekran”.
- **Usuń z panelu bez czekania**: gdy Pi jest wyłączone, zepsute albo już go nie ma. Ekran znika z panelu od razu; jeśli Pi jeszcze kiedyś się włączy, będzie grało starą treść, dopóki nie odinstalujesz na nim agenta.
- Na samym Pi to samo robi polecenie `sudo ekranis-uninstall` (zgłasza serwerowi i odinstalowuje). Gdy ekran jest już usunięty w panelu albo serwera nie ma: `sudo ekranis-uninstall --offline`.

Ślad zostaje w **Dzienniku zmian**. Ponowne użycie tego samego Pi to zwykłe dodanie ekranu z nowym plikiem rejestracyjnym.

## Blokowanie

Na zakładce **Ustawienia** przycisk **Zablokuj urządzenie** odcina ekran od serwera, np. gdy Pi zostało skradzione: nie dostaje treści ani dostępu do plików, ale gra to, co ma w pamięci. Ponowne użycie wymaga nowej rejestracji. Ekran, który po prostu przestaje być używany, lepiej **wycofać**.

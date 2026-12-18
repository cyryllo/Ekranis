---
tytul: Pierwsze kroki
opis: Logowanie, menu i pulpit. Od czego zacząć, gdy otwierasz panel pierwszy raz.
ikona: home
dla: wszyscy
kolejnosc: 10
---
# Pierwsze kroki

Panel służy do zarządzania treściami na ekranach informacyjnych: wgrywasz filmy, obrazy i prezentacje, układasz je w playlisty, a harmonogram decyduje, która playlista gra na którym ekranie i kiedy. Ekrany same pobierają zmiany w ciągu kilku minut.

Adres panelu: **[ADRES PANELU]**. Konto zakłada administrator.

## Logowanie

### Krok 1. Otwórz panel w przeglądarce

Wpisz adres panelu w przeglądarce (Edge, Chrome, Firefox). Pojawi się strona logowania.

![Strona logowania](../static/panel/help/logowanie.png)

### Krok 2. Wpisz login i hasło

Wpisz login i hasło otrzymane od administratora i kliknij **Zaloguj**. Hasło zmienisz po zalogowaniu: kliknij swój login w lewym dolnym rogu (strona **Moje konto**).

> **Wskazówka:** Jeśli przeglądarka ostrzega o certyfikacie, poproś dział IT o dodanie certyfikatu firmowego urzędu certyfikacji (plik `ca.crt`) do zaufanych. Ostrzeżenie nie oznacza zagrożenia, tylko to, że przeglądarka nie zna jeszcze wewnętrznego certyfikatu.

## Pulpit

Po zalogowaniu widzisz **Pulpit**: podgląd wszystkich ekranów z miniaturą tego, co aktualnie pokazują, oraz ich stanem.

![Pulpit z ekranami](../static/panel/help/pulpit.png)

1. **Menu** po lewej: wszystkie części panelu. Co widzisz w menu, zależy od Twojej roli (patrz niżej).
2. **Kafle ekranów**: miniatura to zrzut ekranu robiony co ok. 15 minut, pod nią nazwa, grupa i aktualna playlista. Kolor kropki to stan ekranu.
3. **Pomoc**, czyli ta instrukcja, jest zawsze w lewym dolnym rogu.

| Stan | Znaczenie |
| --- | --- |
| zielony, „OK” | ekran działa i gra |
| żółty | ekran działa, ale coś wymaga uwagi (np. odłączony kabel HDMI, wysoka temperatura) |
| czerwony | ekran nie odpowiada albo odtwarzacz nie działa |
| szary | ekran czeka na akceptację administratora |

## Role w panelu

| Rola | Co może |
| --- | --- |
| **Operator treści** | pulpit, biblioteka mediów, playlisty i harmonogram |
| **Administrator** | wszystko, co operator, oraz urządzenia, grupy, alerty, ustawienia, kopie zapasowe, użytkownicy i dziennik zmian |

## Jak to działa w skrócie

1. Wgrywasz materiały do [Biblioteki mediów](biblioteka.md).
2. Układasz je w [Playlistę](playlisty.md).
3. W [Harmonogramie](harmonogram.md) wskazujesz, na których ekranach i kiedy playlista ma grać.
4. Ekrany co minutę pytają serwer o zmiany, pobierają nowe pliki i same zaczynają je odtwarzać. Zwykle zajmuje to 1–3 minuty.

## Pomoc

**Pomoc** w lewym dolnym rogu otwiera tematy w kafelkach.

![Pomoc: kafle tematów](../static/panel/help/pomoc-kafle.png)

1. **Kafle**: kliknij temat; każdy prowadzi krok po kroku, ze zrzutami ekranu.
2. **Wyszukiwarka** przeszukuje wszystkie tematy i prowadzi prosto do właściwego rozdziału.

> **Wskazówka:** Każda zmiana zapisuje się w dzienniku zmian (kto, co, kiedy), więc nie trzeba bać się eksperymentować. Nic nie dzieje się „na ślepo”.

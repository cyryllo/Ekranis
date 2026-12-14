---
tytul: Grupy ekranów
opis: Porządkowanie ekranów w drzewo grup (budynki, piętra, miejsca) i przypisywanie treści całym grupom.
ikona: layers
dla: admin
kolejnosc: 130
---
# Grupy ekranów

Grupy porządkują ekrany, np. „Cała firma → Budynek A → Recepcja”. Treść zaplanowana dla grupy gra na wszystkich jej ekranach **i w podgrupach**, więc wystarczy jeden wpis w harmonogramie zamiast kilkunastu.

![Grupy ekranów](../static/panel/help/grupy.png)

1. **Struktura**: drzewo grup z liczbą ekranów. Kliknij grupę, aby zobaczyć szczegóły.
2. **Treści przypisane do grupy**: wpisy harmonogramu tej grupy i odziedziczone z grup nadrzędnych (kolumna „Skąd”); **Dodaj wpis** tworzy nowy.
3. **Przypisz ekrany do grupy**: zaznacz ekrany (Ctrl albo Cmd + klik zaznacza kilka) i kliknij **Przypisz**. Lista **Ekrany bezpośrednio w grupie** ma przy każdym ekranie przycisk **Odepnij**.

## Nowa grupa

### Krok 1. Utwórz grupę

W sekcji **Nowa grupa** wpisz **Nazwę**, w polu **W grupie** wybierz grupę nadrzędną (albo „(najwyższy poziom)”) i kliknij **Utwórz grupę**.

### Krok 2. Przypisz ekrany

Na stronie grupy w **Przypisz ekrany do grupy** zaznacz ekrany i kliknij **Przypisz**.

### Krok 3. Zaplanuj treść

Kliknij **Dodaj wpis**: otworzy się formularz harmonogramu z wybraną grupą. Szczegóły w [Harmonogramie](harmonogram.md).

## Godziny pracy ekranów

Poza godzinami pracy ekrany są wygaszone: telewizor przechodzi w stan czuwania (HDMI-CEC), a monitor dostaje sygnał uśpienia. Oszczędza to prąd i ekrany. Rano ekran sam się włącza i gra dalej.

![Godziny pracy ekranów w grupie](../static/panel/help/godziny-pracy.png)

1. **Okna** godzin pracy tej grupy. Kilka okien się sumuje, np. pn–pt 7:00–19:00 i sb 9:00–14:00.
2. **Dni**: zaznacz dni tygodnia.
3. **Włącz o / Wygaś o**: wybierz godzinę z listy (co 15 minut) albo wpisz ją, np. `730` albo `7.30` (zamieni się na 07:30). Okno może przechodzić przez północ, np. 22:00–06:00.
4. **Dodaj okno**. Ekrany dostaną zmianę w ciągu minuty.

### Krok 1. Ustaw godziny dla grupy

Na stronie grupy, w karcie **Godziny pracy ekranów**, zaznacz dni, wpisz **Włącz o** i **Wygaś o** i kliknij **Dodaj okno**. Najwygodniej ustawić je raz dla najwyższej grupy, np. „Cała firma”.

Żeby zmienić istniejące okno, kliknij **Edytuj** w jego wierszu: formularz wypełni się jego dniami i godzinami. Popraw je i kliknij **Zapisz zmiany** (albo **Anuluj**). **Usuń** kasuje okno.

### Krok 2. Wyjątki dla podgrup i pojedynczych ekranów

Podgrupa bez własnych okien dziedziczy je z najbliższej grupy wyżej (karta pokazuje, skąd). Własne okna podgrupy zastępują odziedziczone, np. stołówka 6:00–16:00. Pojedynczy ekran może mieć własne okna na stronie urządzenia, zakładka **Harmonogram**.

> **Wskazówka:** Grupa bez godzin pracy (i bez nich w grupach wyżej) oznacza ekrany działające całą dobę. Ekran w kilku grupach z godzinami pracy jest włączony, gdy którakolwiek z nich go włącza.

> **Uwaga:** Ekran wygasza się sam, według swojego zegara, także gdy serwer jest niedostępny. Wygaszony ekran nie wysyła zrzutów ani alertów o odtwarzaczu.

## Dobre praktyki

- Układaj grupy według miejsc (budynek, piętro, pomieszczenie), nie według treści: treść zmienia się częściej niż miejsce ekranu.
- Ekran może należeć do kilku grup, np. „Recepcja” i „Ekrany pionowe”.
- **Zmień nazwę** (pole i przycisk u góry strony grupy) nie wpływa na harmonogram. **Usuń** jest możliwe dopiero, gdy grupa nie ma podgrup; ekrany z usuwanej grupy zostają, tylko bez przypisania do niej.

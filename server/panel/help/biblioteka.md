---
tytul: Biblioteka mediów
opis: Wgrywanie filmów i obrazów, foldery, podgląd, daty ważności i usuwanie materiałów.
ikona: image
dla: wszyscy
kolejnosc: 20
---
# Biblioteka mediów

Biblioteka to wszystkie pliki, które mogą trafić na ekrany. Każdy plik wgrywasz raz, a potem używasz w dowolnej liczbie playlist.

## Jakie pliki można wgrać

| Rodzaj | Formaty | Zalecenia |
| --- | --- | --- |
| Obrazy | JPG, PNG, GIF, WEBP | 1920×1080 dla ekranów poziomych, 1080×1920 dla pionowych |
| Filmy | MP4, MOV, MKV, WEBM | Full HD (1080p); filmy 4K mogą się zacinać; dźwięk nie jest odtwarzany |
| Prezentacje | PPTX, PPT, PPS, ODP, PDF | zamieniane na film albo osobne slajdy, patrz [Prezentacje](prezentacje.md) |

## Wgrywanie plików

### Krok 1. Otwórz Bibliotekę mediów

W menu po lewej kliknij **Biblioteka mediów**.

### Krok 2. Ustaw folder i (opcjonalnie) playlistę

![Pole wgrywania plików](../static/panel/help/biblioteka-wgrywanie.png)

1. **Folder** porządkuje bibliotekę, np. „Kantyna”, „Komunikaty HR”. Pole można zostawić puste.
2. **Utwórz playlistę**: jeśli wpiszesz nazwę, z wgranych plików od razu powstanie playlista w kolejności nazw plików. Wygodne, gdy wgrywasz cały zestaw naraz.
3. Kliknij **Wybierz pliki** albo przeciągnij pliki z komputera na przerywane pole. Możesz wybrać wiele plików jednocześnie.

### Krok 3. Poczekaj na „Gotowe”

Po wgraniu materiał ma przez chwilę stan **Przetwarzanie**: serwer odczytuje czas trwania, rozdzielczość i robi miniaturę. Film większy niż profil ekranów (domyślnie 1920×1080, np. film 4K) jest dodatkowo zmniejszany, co przy długim filmie trwa kilka minut, patrz [Urządzenia](urzadzenia.md#profile-wyswietlania). Strona odświeża się sama, a stan zmienia się na **Gotowe**. Do playlisty można dodać tylko gotowe materiały.

> **Wskazówka:** Ten sam plik wgrany drugi raz nie zrobi kopii. Panel go rozpozna i pokaże, pod jaką nazwą już jest w bibliotece.

## Przeglądanie i podgląd

![Biblioteka z folderami i miniaturami](../static/panel/help/biblioteka-siatka.png)

1. **Foldery** po lewej filtrują bibliotekę. Liczba obok to liczba materiałów w folderze.
2. **Wszystko / Wideo / Obrazy** zawęża widok do rodzaju plików. Wyszukiwarka u góry szuka po nazwie i tagach.
3. **Kliknij miniaturę**, aby zobaczyć materiał w dużym oknie: film odtwarza się z możliwością przewijania, obraz pokazuje się w pełnym rozmiarze. Okno zamyka klawisz Esc, przycisk × albo kliknięcie obok.

![Podgląd filmu w oknie](../static/panel/help/biblioteka-podglad.png)

Kliknięcie **nazwy** materiału otwiera jego stronę: duży podgląd, opis i informację, w których playlistach jest używany.

## Daty ważności i opis

### Krok 1. Otwórz stronę materiału

Kliknij nazwę materiału w bibliotece albo **Edytuj** w oknie podglądu.

### Krok 2. Ustaw daty i zapisz

![Strona materiału z datami ważności](../static/panel/help/material-edycja.png)

1. **Nazwa**, **Folder** i **Tagi** pomagają znaleźć materiał później.
2. **Ważne od** i **Ważne do**: poza tym okresem materiał nie gra, nawet jeśli jest w playliście. Przydaje się przy kampaniach i ogłoszeniach z terminem, bo nie trzeba pamiętać o ich zdjęciu.
3. Kliknij **Zapisz**.

## Usuwanie materiału

Na stronie materiału kliknij **Usuń materiał**. Przycisk jest nieaktywny, dopóki materiał jest w jakiejś playliście. Sekcja **Gdzie jest używany** pokazuje te playlisty, a pod każdą jej wpisy w harmonogramie (ekran albo grupa, dni i godziny); kliknięcie prowadzi do playlisty albo wpisu.

Najpierw usuń materiał z tych playlist (na stronie playlisty). Samo usunięcie wpisu w harmonogramie nie wystarczy: materiał zostaje w playliście, a playlistę można zaplanować ponownie.

Plik usuniętego materiału serwer kasuje z dysku sam po dwóch dniach, gdy ekrany na pewno już go nie potrzebują.

> **Uwaga:** Usunięcie z biblioteki nie usuwa pliku z kopii zapasowych, więc pomyłkę da się odwrócić z pomocą administratora.

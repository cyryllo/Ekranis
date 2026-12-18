---
tytul: Użytkownicy, role i dziennik zmian
opis: Zakładanie kont, hasła, role, ograniczenie operatora do wybranych grup ekranów, blokowanie dostępu i dziennik zmian.
ikona: sliders
dla: admin
kolejnosc: 160
---
# Użytkownicy, role i dziennik zmian

## Nowe konto

### Krok 1. Otwórz listę użytkowników

**Ustawienia → Użytkownicy i role**.

![Użytkownicy i role](../static/panel/help/uzytkownicy.png)

### Krok 2. Załóż konto

W sekcji **Nowy użytkownik** wpisz **Login**, **Hasło** (co najmniej 10 znaków), wybierz **Rolę** i kliknij **Dodaj użytkownika**:

- **Operator treści**: biblioteka, playlisty, harmonogram i pulpit, bez dostępu do urządzeń i ustawień;
- **Administrator**: wszystko.

Jeśli operator ma zajmować się tylko częścią ekranów (np. jednym budynkiem), zaznacz od razu **Ogranicz do grup** i wybierz jego grupy, patrz [niżej](#ograniczenie-do-grup).

Przekaż login i hasło osobie, najlepiej osobnym kanałem.

### Krok 3. Zmiana roli i blokowanie

Na liście **Użytkownicy** (login, rola, stan, ostatnie logowanie) przyciski **Zmień na operatora** / **Zmień na administratora** zmieniają rolę, a **Zablokuj** odcina dostęp (np. gdy ktoś odchodzi). Zablokowane konto nie może się zalogować, a jego wpisy w dzienniku zostają; **Odblokuj** przywraca dostęp.

## Hasła

- **Własne hasło** zmienia każdy (administrator i operator): kliknij swój login w lewym dolnym rogu, na stronie **Moje konto** wpisz **Obecne hasło**, dwa razy **Nowe hasło** i kliknij **Zmień hasło**. Sesja trwa dalej, nie trzeba logować się od nowa.
- **Cudze hasło** (np. gdy ktoś zapomniał swojego) ustawia administrator: na liście **Użytkownicy** kliknij **Ustaw hasło** przy koncie, wpisz dwa razy nowe hasło i kliknij **Zapisz hasło**. Przekaż je osobie; zmieni je sama na stronie **Moje konto**.

Hasło ma co najmniej 10 znaków i nie może być zbyt proste ani podobne do loginu. Każda zmiana hasła trafia do dziennika zmian (bez samego hasła).

> **Wskazówka:** Hasło konta założonego przy instalacji serwera (`createsuperuser`) zmienisz tylko na stronie **Moje konto**, po zalogowaniu na to konto.

## Ograniczenie do grup

Bez ograniczenia operator treści widzi i zmienia wszystkie ekrany. Z opcją **Ogranicz do grup** pracuje tylko na ekranach wybranych grup (razem z ich podgrupami):

| Część panelu | Co może operator ograniczony do grup |
| --- | --- |
| Pulpit | widzi tylko swoje ekrany i ich zdarzenia |
| Harmonogram | wybiera tylko swoje grupy i ekrany; dodaje, zmienia i usuwa wpisy dla nich; wpisy z grup nadrzędnych (np. „Cała firma”) widzi, ale nie zmienia |
| Playlisty | tworzy nowe i planuje dowolne na swoich ekranach; zmienia tylko te, które grają wyłącznie na jego ekranach (albo nigdzie), pozostałe ogląda |
| Biblioteka | widzi całą i wgrywa pliki; opis i daty zmienia tylko w materiałach, które nie grają na cudzych ekranach |

### Krok 1. Włącz ograniczenie

Na liście **Użytkownicy** w kolumnie **Ekrany** kliknij **Zmień** przy koncie operatora, zaznacz **Ogranicz do grup** i jego grupy, potem **Zapisz**. Przy nowym koncie te same pola są w sekcji **Nowy użytkownik**.

### Krok 2. Sprawdź

W kolumnie **Ekrany** widać wybrane grupy, a operator po zalogowaniu widzi je pod swoim loginiem w menu. Zmiana działa od razu i trafia do dziennika zmian.

> **Uwaga:** Administrator zawsze widzi wszystko, więc ograniczenie dotyczy tylko operatorów (przy zmianie roli na administratora jest zdejmowane). Jeśli usuniesz grupę, do której operator był ograniczony, a nie miał innych, nie zobaczy żadnych ekranów, dopóki nie wybierzesz mu nowej grupy.

## Dziennik zmian

**Dziennik zmian** (menu → System) pokazuje każdą zmianę w panelu: kto, co i kiedy, z filtrami po osobie i rodzaju obiektu oraz wyszukiwaniem. Raporty ekranów do dziennika nie trafiają, tylko działania ludzi.

![Dziennik zmian](../static/panel/help/dziennik.png)

> **Wskazówka:** Przy pytaniu „kto zdjął ten komunikat?” filtruj dziennik po rodzaju **Playlista** albo **Harmonogram** i wpisz nazwę playlisty w wyszukiwarce.

---
tytul: Alerty i powiadomienia e-mail
opis: Kiedy ekran trafia na listę problemów, kiedy idzie e-mail, cisza nocna i konfiguracja poczty.
ikona: bell
dla: admin
kolejnosc: 140
---
# Alerty i powiadomienia e-mail

Serwer co minutę ocenia stan każdego ekranu. Problem trwający dłużej niż próg trafia do **Alertów** i (jeśli poczta jest ustawiona) wysyła jeden e-mail. Gdy problem minie, przychodzi e-mail „Wróciło”.

## Lista alertów

W menu kliknij **Alerty**. Licznik przy pozycji menu pokazuje liczbę ekranów z problemem.

![Alerty](../static/panel/help/alerty.png)

1. **Aktywne**: bieżące problemy z przyciskami **Restart odtwarzacza** i **Synchronizuj**.
2. **Historia alertów**: rozwiązane problemy i czas ich trwania.
3. **Zdarzenia**: wszystko, co ekrany zgłaszały (akceptacje, restarty, samonaprawy).

## Kiedy idzie e-mail

| Problem | E-mail po |
| --- | --- |
| Offline (brak raportu) | 5 min bez raportu |
| Odtwarzacz nie działa, obraz zamrożony, HDMI odłączone | 2 min |
| Niedobór napięcia, wysoka temperatura | 5 min |
| Czarny obraz, mało miejsca | od razu |
| Synchronizacja niepełna | 30 min |

**Cisza nocna** (domyślnie 22:00–6:00): w nocy wysyłane są tylko problemy krytyczne (czerwone). Pozostałe czekają do rana. Wyciszony ekran (patrz [Urządzenia](urzadzenia.md#wyciszanie-alertow)) nie wysyła e-maili wcale.

## Ustawienia poczty

### Krok 1. Otwórz ustawienia

**Ustawienia → Powiadomienia e-mail** (albo **Ustawienia poczty** na stronie alertów).

![Ustawienia poczty](../static/panel/help/poczta.png)

### Krok 2. Wpisz serwer SMTP

**Host SMTP**, **Port** (zwykle 587 ze STARTTLS albo 465 z SSL), **Szyfrowanie**, **Użytkownik SMTP** i **Hasło SMTP** (puste hasło oznacza „bez zmian”), **Adres nadawcy** i **Nazwa nadawcy**.

### Krok 3. Odbiorcy i cisza nocna

**Odbiorcy alertów**: jeden adres w wierszu. Zaznacz **Cisza nocna** i ustaw **Cisza od** / **Cisza do**.

### Krok 4. Zapisz i wyślij test

Kliknij **Zapisz**, a potem w sekcji testu **Wyślij test** na swój adres (test używa zapisanych ustawień). Ostatnią wysyłkę i ewentualny błąd serwera pocztowego widać na tej stronie.

> **Wskazówka:** Puste pole „Host SMTP” wyłącza wysyłkę. Alerty i tak są widoczne w panelu.

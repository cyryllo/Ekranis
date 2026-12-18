# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Komunikaty kopii zapasowych z hosta w języku osoby, która czyta panel.

Wykonawca na hoście (deploy/host/backup_control.py, backup.sh, restore-db.sh) zapisuje wyniki, stan wysyłki na NAS
i dziennik po polsku, jak teksty źródłowe w katalogach tłumaczeń. Panel tłumaczy je dopiero przy wyświetlaniu, więc
działa to także dla starych wpisów w historii. Nieznany tekst (np. komunikat błędu programu) zostaje bez zmian.
Nowy komunikat na hoście: dopisz go tutaj, inaczej zostanie po polsku.
"""

import re

from django.utils.translation import gettext, gettext_noop

# Komunikaty bez wstawek.
EXACT = frozenset([
    # backup_control.py: wyniki operacji
    gettext_noop("nieznana akcja"),
    gettext_noop("połączenie OK"),
    gettext_noop("test nieudany"),
    gettext_noop("kopia nieudana"),
    gettext_noop("nieprawidłowa nazwa kopii"),
    gettext_noop("to jedyna kopia; nie usuwam"),
    gettext_noop("nie udała się kopia bezpieczeństwa; nie odtwarzam"),
    gettext_noop("kopia poza serwerem wyłączona"),
    gettext_noop("port musi być liczbą"),
    gettext_noop("port poza zakresem 1–65535"),
    gettext_noop("nie udało się wygenerować klucza SSH"),
    gettext_noop("brak konfiguracji"),
    gettext_noop("nieznany rodzaj kopii poza serwerem"),
    gettext_noop("nieprawidłowe hasło"),
    gettext_noop("podaj hasło do udziału"),
    gettext_noop("UWAGA: kopia lokalna jest, wysyłka poza serwer nieudana"),
    # backup.sh: stan wysyłki, test połączenia, dziennik
    gettext_noop("kopia poza serwerem jest wyłączona"),
    gettext_noop("połączenie OK, zapis działa"),
    gettext_noop("wysłano"),
    gettext_noop("wyłączona"),
    gettext_noop("brak pliku z danymi logowania do udziału"),
    gettext_noop("brak pakietu cifs-utils na serwerze"),
    gettext_noop("brak prawa zapisu w udziale"),
    gettext_noop("zapis pliku próbnego nieudany (prawa do katalogu?)"),
    gettext_noop("zapis pliku próbnego nieudany (prawa do udziału?)"),
    gettext_noop("== Konfiguracja (.env, certyfikaty, CA, klucz repozytorium APT)"),
    gettext_noop("== Media"),
    gettext_noop("== Oryginały prezentacji"),
    gettext_noop("UWAGA: kopia lokalna jest, ale wysyłka poza serwer się nie udała."),
    # restore-db.sh
    gettext_noop("Obecna zawartość bazy zostanie zastąpiona."),
    gettext_noop("== Zatrzymuję aplikację"),
    gettext_noop("== Odtwarzam"),
    gettext_noop("== Uruchamiam aplikację (migracje wykonają się przy starcie)"),
    gettext_noop("== Gotowe. Sprawdź panel i: docker compose logs --tail 50 app"),
])

# Komunikaty ze wstawkami: (wzorzec, szablon, wstawki tłumaczone dalej jako osobne komunikaty).
PATTERNS = [(re.compile(pattern), template, nested) for pattern, template, nested in [
    (r"^utworzono (?P<name>.+)$", gettext_noop("utworzono %(name)s"), ()),
    (r"^brak kopii (?P<name>.+)$", gettext_noop("brak kopii %(name)s"), ()),
    (r"^usunięto (?P<name>.+)$", gettext_noop("usunięto %(name)s"), ()),
    (r"^odtworzenie (?P<name>\S+) nieudane \(kopia bezpieczeństwa: (?P<safety>\S+)\)$",
     gettext_noop("odtworzenie %(name)s nieudane (kopia bezpieczeństwa: %(safety)s)"), ()),
    (r"^odtworzono (?P<name>\S+) \(kopia bezpieczeństwa: (?P<safety>\S+)\)$",
     gettext_noop("odtworzono %(name)s (kopia bezpieczeństwa: %(safety)s)"), ()),
    (r"^błąd: (?P<error>.+)$", gettext_noop("błąd: %(error)s"), ("error",)),
    (r"^BŁĄD: (?P<error>.+)$", gettext_noop("BŁĄD: %(error)s"), ("error",)),
    (r"^zapisano udział (?P<share>.+)$", gettext_noop("zapisano udział %(share)s"), ()),
    (r"^zapisano (?P<target>\S+@\S+)$", gettext_noop("zapisano %(target)s"), ()),
    (r"^nieprawidłowa wartość pola (?P<field>.+)$", gettext_noop("nieprawidłowa wartość pola %(field)s"), ()),
    (r"^wygenerowano klucz (?P<key>.+)$", gettext_noop("wygenerowano klucz %(key)s"), ()),
    (r"^nie udało się zamontować (?P<share>\S+): (?P<error>.*)$",
     gettext_noop("nie udało się zamontować %(share)s: %(error)s"), ()),
    (r"^brak klucza SSH (?P<key>.+)$", gettext_noop("brak klucza SSH %(key)s"), ()),
    (r"^połączenie SSH z (?P<target>\S+) nieudane: (?P<error>.*)$",
     gettext_noop("połączenie SSH z %(target)s nieudane: %(error)s"), ()),
    (r"^zasób (?P<path>\S+) nie jest zamontowany \(NAS odłączony\?\)$",
     gettext_noop("zasób %(path)s nie jest zamontowany (NAS odłączony?)"), ()),
    (r"^nieznany tryb (?P<mode>.+)$", gettext_noop("nieznany tryb %(mode)s"), ()),
    (r"^rsync zakończył się błędem \(kod (?P<code>\d+)\)$", gettext_noop("rsync zakończył się błędem (kod %(code)s)"), ()),
    (r"^== Baza danych \((?P<db>.+)\)$", gettext_noop("== Baza danych (%(db)s)"), ()),
    (r"^(?P<count>\d+) plików, (?P<size>\S+)$", gettext_noop("%(count)s plików, %(size)s"), ()),
    (r"^brak katalogu (?P<dir>\S+) \(nie wgrywano prezentacji\)$",
     gettext_noop("brak katalogu %(dir)s (nie wgrywano prezentacji)"), ()),
    (r"^== Sprzątanie starszych niż (?P<days>\d+) dni$", gettext_noop("== Sprzątanie starszych niż %(days)s dni"), ()),
    (r"^== Kopia poza serwerem \((?P<mode>.+)\)$", gettext_noop("== Kopia poza serwerem (%(mode)s)"), ()),
    (r"^== Kopia zakończona: (?P<stamp>.+)$", gettext_noop("== Kopia zakończona: %(stamp)s"), ()),
    (r"^Odtworzę bazę '(?P<db>[^']+)' z pliku: (?P<file>.+)$", gettext_noop("Odtworzę bazę '%(db)s' z pliku: %(file)s"), ()),
]]

_INDENT = re.compile(r"(\s*)(.*?)(\s*)$", re.S)


def translate(text):
    """Komunikat z hosta w bieżącym języku; wcięcie z dziennika zostaje."""
    if not isinstance(text, str) or not text.strip():
        return text
    indent, body, tail = _INDENT.match(text).groups()
    if body in EXACT:
        return indent + gettext(body) + tail
    for pattern, template, nested in PATTERNS:
        match = pattern.match(body)
        if match:
            values = match.groupdict()
            for key in nested:
                values[key] = translate(values[key])
            return indent + gettext(template) % values + tail
    return text

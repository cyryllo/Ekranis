# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Zapis do dziennika zmian. Wywoływany jawnie w widokach panelu (a nie sygnałami),
żeby w dzienniku były tylko zmiany ludzi, bez tysięcy zapisów z raportów ekranów."""

import re

from django.utils.translation import gettext, gettext_lazy, gettext_noop

from .models import AuditLog

# Nazwy rodzajów obiektów pokazywane w dzienniku i w filtrze.
TYPES = {
    "device": gettext_lazy("Urządzenie"),
    "group": gettext_lazy("Grupa"),
    "enroll": gettext_lazy("Plik rejestracyjny"),
    "media": gettext_lazy("Materiał"),
    "document": gettext_lazy("Prezentacja"),
    "playlist": gettext_lazy("Playlista"),
    "schedule": gettext_lazy("Harmonogram"),
    "user": gettext_lazy("Użytkownik"),
    "profile": gettext_lazy("Profil wyświetlania"),
    "settings": gettext_lazy("Ustawienia"),
}

# Akcje zapisywane w bazie po polsku (pole AuditLog.action, wywołania audit() w widokach).
# Tłumaczymy je dopiero przy wyświetlaniu, więc dziennik pokazuje się w języku osoby, która go czyta.
# Nowa akcja w audit(): dopisz ją tutaj, inaczej w dzienniku zostanie bez tłumaczenia.
ACTIONS = frozenset([
    gettext_noop("akceptacja"),
    gettext_noop("blokada"),
    gettext_noop("blokada konta"),
    gettext_noop("czas wyświetlania"),
    gettext_noop("dodanie godzin pracy"),
    gettext_noop("dodanie pozycji"),
    gettext_noop("dodanie wpisu"),
    gettext_noop("odblokowanie konta"),
    gettext_noop("odpięcie ekranu"),
    gettext_noop("ponowna konwersja"),
    gettext_noop("przypisanie ekranów"),
    gettext_noop("ustawienie domyślnego"),
    gettext_noop("usunięcie"),
    gettext_noop("usunięcie godzin pracy"),
    gettext_noop("usunięcie pozycji"),
    gettext_noop("usunięcie prezentacji"),
    gettext_noop("usunięcie wpisu"),
    gettext_noop("utworzenie"),
    gettext_noop("utworzenie konta"),
    gettext_noop("utworzenie pliku rejestracyjnego"),
    gettext_noop("utworzenie plików rejestracyjnych (CSV)"),
    gettext_noop("utworzenie z wgranych plików"),
    gettext_noop("wgranie"),
    gettext_noop("wgranie prezentacji"),
    gettext_noop("wycofanie (zlecone)"),
    gettext_noop("wyrejestrowanie"),
    gettext_noop("zdjęcie wyciszenia"),
    gettext_noop("zlecenie kopii zapasowej"),
    gettext_noop("zlecenie przywrócenia kopii"),
    gettext_noop("zlecenie usunięcia kopii"),
    gettext_noop("zmiana"),
    gettext_noop("zmiana godzin pracy"),
    gettext_noop("zmiana hasła"),
    gettext_noop("zmiana własnego hasła"),
    gettext_noop("zmiana kolejności"),
    gettext_noop("zmiana kopii poza serwerem"),
    gettext_noop("zmiana roli"),
    gettext_noop("zmiana ustawień"),
    gettext_noop("zmiana ustawień poczty"),
    gettext_noop("zmiana wpisu"),
    gettext_noop("zmiana zakresu ekranów"),
])

# Akcje ze wstawką (np. „polecenie: Restart odtwarzacza”). Wstawka też przechodzi przez gettext,
# bo nazwy poleceń są w katalogu tłumaczeń (etykiety Command.Kind).
ACTION_PATTERNS = [
    (re.compile(r"^wyciszenie alertów: (?P<hours>\d+) h$"), gettext_noop("wyciszenie alertów: %(hours)s h")),
    (re.compile(r"^polecenie: (?P<command>.+)$"), gettext_noop("polecenie: %(command)s")),
]


def action_label(action):
    """Akcja z dziennika w bieżącym języku; nieznana zostaje bez zmian."""
    if action in ACTIONS:
        return gettext(action)
    for pattern, template in ACTION_PATTERNS:
        match = pattern.match(action)
        if match:
            return gettext(template) % {key: gettext(value) for key, value in match.groupdict().items()}
    return action


def matching_actions(text):
    """Znane akcje, których tłumaczenie zawiera `text` (wyszukiwanie w dzienniku w języku czytającego)."""
    needle = text.lower()
    return [action for action in ACTIONS if needle in gettext(action).lower()]


def changes(form):
    """Opis zmienionych pól formularza: „Nazwa, Obrót obrazu”."""
    labels = [str(form.fields[name].label or name) for name in form.changed_data if name in form.fields]
    return gettext("zmienione: %(fields)s") % {"fields": ", ".join(labels)} if labels else ""


def audit(request, action, object_type, obj=None, *, object_id="", object_repr="", details=""):
    user = getattr(request, "user", None)
    if obj is not None:
        object_id = object_id or str(obj.pk)
        object_repr = object_repr or str(obj)
    AuditLog.objects.create(
        user=user if user is not None and user.is_authenticated else None,
        username=user.get_username() if user is not None and user.is_authenticated else "system",
        action=action[:40],
        object_type=object_type,
        object_id=str(object_id)[:64],
        object_repr=str(object_repr)[:200],
        details=details,
    )

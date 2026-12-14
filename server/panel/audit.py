# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Zapis do dziennika zmian. Wywoływany jawnie w widokach panelu (a nie sygnałami),
żeby w dzienniku były tylko zmiany ludzi, bez tysięcy zapisów z raportów ekranów."""

from .models import AuditLog

# Nazwy rodzajów obiektów pokazywane w dzienniku i w filtrze.
TYPES = {
    "device": "Urządzenie",
    "group": "Grupa",
    "enroll": "Plik rejestracyjny",
    "media": "Materiał",
    "document": "Prezentacja",
    "playlist": "Playlista",
    "schedule": "Harmonogram",
    "user": "Użytkownik",
    "profile": "Profil wyświetlania",
    "settings": "Ustawienia",
}


def changes(form):
    """Opis zmienionych pól formularza: „Nazwa, Obrót obrazu”."""
    labels = [str(form.fields[name].label or name) for name in form.changed_data if name in form.fields]
    return "zmienione: " + ", ".join(labels) if labels else ""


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

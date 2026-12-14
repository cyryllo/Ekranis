# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.utils.translation import gettext as _

from .models import Group


def find_group(text):
    """Grupa po nazwie albo ścieżce „Budynek A / Recepcja”. Zwraca (grupa|None, błąd|None)."""
    text = (text or "").strip()
    if not text:
        return None, None
    parts = [p.strip() for p in text.split("/") if p.strip()]
    if len(parts) > 1:
        parent = None
        for part in parts:
            parent = Group.objects.filter(name=part, parent=parent).first()
            if parent is None:
                return None, _("Nie ma takiej grupy")
        return parent, None
    matches = list(Group.objects.filter(name=parts[0]))
    if len(matches) == 1:
        return matches[0], None
    if not matches:
        return None, _("Nie ma takiej grupy")
    return None, _("Nazwa grupy niejednoznaczna; podaj ścieżkę, np. Budynek A / Recepcja")

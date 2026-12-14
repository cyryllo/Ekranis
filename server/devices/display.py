# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Godziny pracy ekranu: które okna obowiązują dane urządzenie.

Reguła: okna samego urządzenia; gdy ich nie ma, z najbliższej grupy w górę drzewa, która ma okna.
Ekran w kilku grupach: suma okien z każdej gałęzi (obraz włączony, gdy którakolwiek go włącza).
Brak okien nigdzie = ekran działa całą dobę (jak przed wprowadzeniem godzin pracy).

Okna trafiają do manifestu, a o wygaszaniu decyduje agent na ekranie (działa też bez sieci).
"""

from dataclasses import dataclass

from django.utils.translation import gettext as _, gettext_lazy

from .models import DisplayHours

DAY_NAMES = [gettext_lazy("pn"), gettext_lazy("wt"), gettext_lazy("śr"), gettext_lazy("czw"), gettext_lazy("pt"),
             gettext_lazy("sb"), gettext_lazy("nd")]


@dataclass
class Effective:
    windows: list          # [DisplayHours]
    source: str            # „urządzenie”, nazwy grup albo „” (całą dobę)

    @property
    def always_on(self):
        return not self.windows


def days_label(days):
    days = "".join(sorted(set(days)))
    if days == "0123456":
        return _("codziennie")
    if days == "01234":
        return _("pn–pt")
    if days == "56":
        return _("sb–nd")
    return ", ".join(str(DAY_NAMES[int(d)]) for d in days)


def window_label(window):
    return f"{days_label(window.days)} {window.start_time:%H:%M}–{window.end_time:%H:%M}"


def nearest_group_windows(group):
    """(grupa, okna) najbliższej grupy w górę drzewa, która ma okna; (None, []) gdy żadna."""
    for node in group.lineage():
        windows = list(DisplayHours.objects.filter(group=node))
        if windows:
            return node, windows
    return None, []


def effective_for_device(device):
    own = list(DisplayHours.objects.filter(device=device))
    if own:
        return Effective(own, "urządzenie")
    windows, sources, seen = [], [], set()
    for group in device.groups.select_related("parent"):
        owner, group_windows = nearest_group_windows(group)
        if owner is not None and owner.pk not in seen:
            seen.add(owner.pk)
            windows += group_windows
            sources.append(str(owner))
    return Effective(windows, ", ".join(sources))


def manifest_section(device):
    """Fragment manifestu albo None (ekran działa całą dobę)."""
    effective = effective_for_device(device)
    if effective.always_on:
        return None
    return {
        "source": effective.source,
        "windows": [{"days": w.days, "from": f"{w.start_time:%H:%M}", "to": f"{w.end_time:%H:%M}"}
                    for w in sorted(effective.windows, key=lambda w: (w.days, w.start_time, w.end_time))],
    }

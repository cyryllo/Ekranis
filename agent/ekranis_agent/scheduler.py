# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Wybór playlisty z manifestu na dany moment (lokalnie, także bez sieci).

Wpis obowiązuje, gdy pasuje dzień tygodnia (0=pon), zakres dat i godzin.
Wpis nocny (np. 22:00–06:00) po północy liczy się do dnia, w którym się
zaczął. Z pasujących wygrywa najwyższy priorytet.
"""

from datetime import date, datetime, time, timedelta


def _t(value):
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def _d(value):
    return date.fromisoformat(value) if value else None


def _day_ok(entry, day):
    if str(day.weekday()) not in (entry.get("days") or "0123456"):
        return False
    start, end = _d(entry.get("date_from")), _d(entry.get("date_to"))
    return (start is None or day >= start) and (end is None or day <= end)


def entry_active(entry, now: datetime) -> bool:
    start, end = entry.get("from"), entry.get("to")
    if not start or not end:
        return _day_ok(entry, now.date())
    t_start, t_end, t_now = _t(start), _t(end), now.time()
    if t_start <= t_end:
        return _day_ok(entry, now.date()) and t_start <= t_now < t_end
    # Wpis przez północ.
    if t_now >= t_start:
        return _day_ok(entry, now.date())
    if t_now < t_end:
        return _day_ok(entry, now.date() - timedelta(days=1))
    return False


def item_valid(item, today: date) -> bool:
    start, end = _d(item.get("valid_from")), _d(item.get("valid_to"))
    return (start is None or today >= start) and (end is None or today <= end)


def select(manifest, now: datetime):
    """Zwraca (wpis, pozycje) albo (None, []), gdy nic nie powinno grać."""
    if not manifest:
        return None, []
    entries = sorted(manifest.get("schedule", []), key=lambda e: -int(e.get("priority", 0)))
    for entry in entries:
        if entry_active(entry, now):
            items = [i for i in entry.get("items", []) if item_valid(i, now.date())]
            if items:
                return entry, items
    return None, []

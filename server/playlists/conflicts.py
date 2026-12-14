# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Wpisy harmonogramu z tym samym priorytetem, które mogą obowiązywać naraz na tych samych ekranach.

Przy remisie priorytetu gra wpis dodany wcześniej (niższe id; tak samo liczy agent), a drugi w tym czasie
nie gra wcale. Panel ostrzega o tym przy zapisie wpisu i przy wybranym wpisie w kalendarzu.
"""

from devices.models import Device

from .models import Schedule

DAY = 24 * 60


def week_intervals(schedule):
    """Minuty tygodnia [od, do), w których wpis może obowiązywać (pon 0:00 = 0; wpis nocny przechodzi na kolejny dzień)."""
    out = []
    days = sorted({int(d) for d in (schedule.days or "0123456") if d.isdigit()})
    start, end = schedule.start_time, schedule.end_time
    for day in days:
        base = day * DAY
        if not start or not end:
            out.append((base, base + DAY))
            continue
        a, b = start.hour * 60 + start.minute, end.hour * 60 + end.minute
        if a < b:
            out.append((base + a, base + b))
        elif a > b:                          # przez północ: do końca dnia i rano następnego (nd → pn)
            out.append((base + a, base + DAY))
            nxt = ((day + 1) % 7) * DAY
            out.append((nxt, nxt + b))
    return out


def times_overlap(a, b):
    if a.date_to and b.date_from and a.date_to < b.date_from:
        return False
    if b.date_to and a.date_from and b.date_to < a.date_from:
        return False
    return any(x1 < y2 and y1 < x2 for x1, x2 in week_intervals(a) for y1, y2 in week_intervals(b))


def covered_devices(schedule, devices):
    """Ekrany (spośród podanych), których dotyczy wpis: bezpośrednio albo przez grupę lub grupę nadrzędną."""
    if schedule.device_id:
        return {d.pk for d in devices if d.pk == schedule.device_id}
    return {d.pk for d in devices if schedule.group_id in d.cached_group_ids}


def groups_related(a, b):
    """Grupy pokrywają się w drzewie (ta sama albo jedna jest przodkiem drugiej), nawet bez ekranów w środku."""
    if not (a.group_id and b.group_id):
        return False
    return a.group_id in {g.pk for g in b.group.lineage()} or b.group_id in {g.pk for g in a.group.lineage()}


def same_priority_conflicts(schedule):
    """Inne aktywne wpisy z tym samym priorytetem, które nakładają się czasem i ekranami. Lista posortowana po id."""
    if not schedule.enabled:
        return []
    others = list(Schedule.objects.filter(enabled=True, priority=schedule.priority).exclude(pk=schedule.pk)
                  .select_related("playlist", "group", "device"))
    others = [o for o in others if times_overlap(schedule, o)]
    if not others:
        return []
    devices = list(Device.objects.exclude(status=Device.Status.BLOCKED).prefetch_related("groups__parent"))
    for device in devices:
        device.cached_group_ids = device.group_ids()
    mine = covered_devices(schedule, devices)
    return sorted((o for o in others if mine & covered_devices(o, devices) or groups_related(schedule, o)),
                  key=lambda o: o.pk)


def target_label(schedule):
    return str(schedule.group) if schedule.group_id else (schedule.device.name if schedule.device_id else "—")

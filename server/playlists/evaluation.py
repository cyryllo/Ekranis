# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Które wpisy harmonogramu obowiązują w danej chwili (po stronie serwera).

Ta sama logika co w agencie (agent/ekranis_agent/scheduler.py): dni 0=pon,
zakres dat, godziny z końcem wyłącznym, wpis nocny liczony do dnia startu.
"""

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import Schedule


def day_ok(schedule, day):
    if str(day.weekday()) not in (schedule.days or "0123456"):
        return False
    if schedule.date_from and day < schedule.date_from:
        return False
    return not (schedule.date_to and day > schedule.date_to)


def is_active(schedule, when=None):
    when = timezone.localtime(when) if when else timezone.localtime()
    if not schedule.enabled:
        return False
    start, end = schedule.start_time, schedule.end_time
    if not start or not end:
        return day_ok(schedule, when.date())
    now = when.time()
    if start <= end:
        return day_ok(schedule, when.date()) and start <= now < end
    if now >= start:
        return day_ok(schedule, when.date())
    if now < end:
        return day_ok(schedule, when.date() - timedelta(days=1))
    return False


def schedules_for_device(device):
    return (
        Schedule.objects.filter(Q(device=device) | Q(group_id__in=device.group_ids()))
        .select_related("playlist", "group", "device")
        .order_by("-priority", "id")
    )


def schedules_for_group(group):
    ids = [g.pk for g in group.lineage()]
    return Schedule.objects.filter(group_id__in=ids).select_related("playlist", "group").order_by("-priority", "id")


def winning_schedule(schedules, when=None):
    """Najwyższy priorytet spośród obowiązujących (z niepustą playlistą)."""
    for schedule in sorted(schedules, key=lambda s: (-s.priority, s.pk)):
        if is_active(schedule, when) and schedule.playlist.items.exists():
            return schedule
    return None

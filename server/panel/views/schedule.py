# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from devices.models import Device, Group
from playlists.conflicts import same_priority_conflicts, target_label
from playlists.evaluation import day_ok, is_active, schedules_for_device, schedules_for_group
from playlists.models import Schedule

from ..access import panel_view
from ..audit import audit
from ..forms import ScheduleForm
from ..scope import request_scope
from ..templatetags.panel_tags import days_label, hours_label

# Pełna doba, żeby było widać też wpisy nocne (np. 22:00–06:00).
HOUR_START, HOUR_END, PX_PER_HOUR = 0, 24, 24
COLORS = ["#C9D3E6", "#F3D9C4", "#D6E6DA", "#E6E0F2", "#F6E3A8", "#D4E4EE"]
DAY_NAMES = [gettext_lazy("pn"), gettext_lazy("wt"), gettext_lazy("śr"), gettext_lazy("czw"), gettext_lazy("pt"),
             gettext_lazy("sb"), gettext_lazy("nd")]
# Nazwy miesięcy w dopełniaczu (jak w dacie „14 grudnia”).
MONTHS = [gettext_lazy("stycznia"), gettext_lazy("lutego"), gettext_lazy("marca"), gettext_lazy("kwietnia"),
          gettext_lazy("maja"), gettext_lazy("czerwca"), gettext_lazy("lipca"), gettext_lazy("sierpnia"),
          gettext_lazy("września"), gettext_lazy("października"), gettext_lazy("listopada"), gettext_lazy("grudnia")]


def color_for(playlist):
    return COLORS[playlist.pk % len(COLORS)]


def parse_target(raw, scope):
    """Cel kalendarza z parametru „cel” (g<id> albo d<uuid>); poza zakresem użytkownika: pierwszy dozwolony."""
    raw = raw or ""
    groups = scope.groups()
    devices = scope.devices(Device.objects.exclude(status=Device.Status.BLOCKED))
    if raw.startswith("g") and raw[1:].isdigit():
        group = groups.filter(pk=int(raw[1:])).first()
        if group:
            return "group", group
    if raw.startswith("d"):
        device = devices.filter(pk=raw[1:]).first() if len(raw) > 30 else None
        if device:
            return "device", device
    if scope.restricted:
        group = next(iter(scope.roots), None)
    else:
        group = groups.filter(parent=None).order_by("name").first()
    if group:
        return "group", group
    device = devices.order_by("name").first()
    return ("device", device) if device else (None, None)


def target_key(kind, obj):
    if obj is None:
        return ""
    return f"g{obj.pk}" if kind == "group" else f"d{obj.pk}"


def week_label(monday):
    sunday = monday + timedelta(days=6)
    values = {"day1": monday.day, "day2": sunday.day, "month1": MONTHS[monday.month - 1],
              "month2": MONTHS[sunday.month - 1], "year": sunday.year}
    if monday.month == sunday.month:
        return _("%(day1)s–%(day2)s %(month2)s %(year)s") % values
    return _("%(day1)s %(month1)s – %(day2)s %(month2)s %(year)s") % values


def segments(schedule, day):
    """Odcinki godzinowe [od, do) wpisu w danym dniu (wpis nocny daje dwa odcinki na dwa dni)."""
    start, end = schedule.start_time, schedule.end_time
    if not start or not end:
        return [(0.0, 24.0)] if day_ok(schedule, day) else []
    a = start.hour + start.minute / 60
    b = end.hour + end.minute / 60
    if a <= b:
        return [(a, b)] if day_ok(schedule, day) else []
    out = []
    if day_ok(schedule, day):
        out.append((a, 24.0))
    if day_ok(schedule, day - timedelta(days=1)):
        out.append((0.0, b))
    return out


def build_week(schedules, monday, selected_id):
    today = timezone.localdate()
    ordered = sorted([s for s in schedules if s.enabled], key=lambda s: (s.priority, s.pk))
    days = []
    for offset in range(7):
        day = monday + timedelta(days=offset)
        blocks = []
        for schedule in ordered:
            for a, b in segments(schedule, day):
                a, b = max(a, HOUR_START), min(b, HOUR_END)
                if b <= a:
                    continue
                overlap = sum(1 for blk in blocks if blk["a"] < b and a < blk["b"])
                blocks.append({
                    "s": schedule, "a": a, "b": b,
                    "top": round((a - HOUR_START) * PX_PER_HOUR),
                    "height": max(round((b - a) * PX_PER_HOUR) - 2, 18),
                    "left": 4 + overlap * 10,
                    "color": color_for(schedule.playlist),
                    "sel": schedule.pk == selected_id,
                })
        days.append({"date": day, "name": DAY_NAMES[offset], "today": day == today, "blocks": blocks})
    return days


@panel_view()
def schedule(request):
    scope = request_scope(request)
    kind, target = parse_target(request.GET.get("cel"), scope)
    if kind == "group":
        schedules = list(schedules_for_group(target))
    elif kind == "device":
        schedules = list(schedules_for_device(target))
    else:
        schedules = []

    try:
        anchor = date.fromisoformat(request.GET.get("tydzien", ""))
    except ValueError:
        anchor = timezone.localdate()
    monday = anchor - timedelta(days=anchor.weekday())
    selected_id = int(request.GET["wpis"]) if request.GET.get("wpis", "").isdigit() else None
    selected = next((s for s in schedules if s.pk == selected_id), None)
    if selected is None and schedules:
        selected = schedules[0]
        selected_id = selected.pk

    now = timezone.localtime()
    now_top = None
    if monday <= now.date() < monday + timedelta(days=7) and HOUR_START <= now.hour < HOUR_END:
        now_top = round((now.hour + now.minute / 60 - HOUR_START) * PX_PER_HOUR)

    legend, seen = [], set()
    for s in sorted(schedules, key=lambda s: -s.priority):
        if s.playlist_id not in seen:
            seen.add(s.playlist_id)
            legend.append({"name": s.playlist.name, "color": color_for(s.playlist)})

    key = target_key(kind, target)
    context = {
        "kind": kind,
        "target": target,
        "target_key": key,
        "groups": scope.groups(),
        "devices": scope.devices(Device.objects.exclude(status=Device.Status.BLOCKED)).order_by("name"),
        "days": build_week(schedules, monday, selected_id),
        "hours": [{"label": f"{h}:00", "top": (h - HOUR_START) * PX_PER_HOUR} for h in range(HOUR_START, HOUR_END, 3)],
        "grid_height": (HOUR_END - HOUR_START) * PX_PER_HOUR,
        "week_label": week_label(monday),
        "prev_week": (monday - timedelta(days=7)).isoformat(),
        "next_week": (monday + timedelta(days=7)).isoformat(),
        "this_week": monday.isoformat(),
        "now_top": now_top,
        "now_day": now.date(),
        "selected": selected,
        "selected_active": is_active(selected) if selected else False,
        "selected_inherited": bool(selected and kind == "group" and selected.group_id != target.pk),
        "selected_editable": bool(selected and scope.schedule_ok(selected)),
        "selected_conflicts": conflict_notes(selected) if selected else None,
        "can_add": target is not None,
        "legend": legend,
        "schedules": schedules,
        "hour_start": HOUR_START,
        "hour_end": HOUR_END,
    }
    return render(request, "panel/schedule.html", context)


def short(schedule):
    return _("„%(playlist)s” (%(target)s, %(days)s %(hours)s)") % {
        "playlist": schedule.playlist.name, "target": target_label(schedule),
        "days": days_label(schedule.days), "hours": hours_label(schedule)}


def conflict_notes(schedule):
    """Wpisy z tym samym priorytetem nakładające się z tym: które go przykrywają, a które on przykrywa."""
    conflicts = same_priority_conflicts(schedule)
    if not conflicts:
        return None
    return {"hidden_by": [c for c in conflicts if c.pk < schedule.pk],
            "hides": [c for c in conflicts if c.pk > schedule.pk]}


def warn_conflicts(request, schedule):
    notes = conflict_notes(schedule)
    if not notes:
        return
    p = schedule.priority
    if notes["hidden_by"]:
        others = ", ".join(short(c) for c in notes["hidden_by"])
        messages.warning(request, _(
            "Ten wpis może nie grać: w części tych godzin na tych samych ekranach obowiązuje %(others)s "
            "z tym samym priorytetem %(priority)s, dodany wcześniej, i to on wygrywa. "
            "Ustaw wyższy priorytet, jeśli ten wpis ma być widoczny.") % {"others": others, "priority": p})
    if notes["hides"]:
        others = ", ".join(short(c) for c in notes["hides"])
        messages.warning(request, _(
            "Ten wpis przykrywa %(others)s: ten sam priorytet %(priority)s, a przy remisie wygrywa wpis "
            "dodany wcześniej. Zmień priorytet któregoś z nich, jeśli ma grać tamten.")
            % {"others": others, "priority": p})


def describe(schedule):
    hours = (f"{schedule.start_time:%H:%M}–{schedule.end_time:%H:%M}"
             if schedule.start_time and schedule.end_time else "cały dzień")
    target = schedule.group or schedule.device
    return (f"{schedule.playlist.name} → {target}; dni {schedule.days}; {hours}; "
            f"priorytet {schedule.priority}; {'aktywny' if schedule.enabled else 'wyłączony'}")


def _back_to_calendar(schedule, fallback_key=""):
    key = f"g{schedule.group_id}" if schedule.group_id else (f"d{schedule.device_id}" if schedule.device_id else fallback_key)
    return redirect(f"{reverse('panel:schedule')}?cel={key}&wpis={schedule.pk}")


def _out_of_scope(request):
    messages.error(request, _("Ten wpis dotyczy ekranów spoza Twoich grup. Zmienić go może administrator."))
    return redirect("panel:schedule")


@panel_view()
def schedule_new(request):
    scope = request_scope(request)
    kind, target = parse_target(request.GET.get("cel"), scope)
    initial = {"priority": 10, "enabled": True}
    if kind == "group":
        initial.update(target_type="group", group=target)
    elif kind == "device":
        initial.update(target_type="device", device=target)
    if request.GET.get("playlista", "").isdigit():
        initial["playlist"] = int(request.GET["playlista"])
    form = ScheduleForm(request.POST or None, initial=initial, scope=scope)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        audit(request, "dodanie wpisu", "schedule", obj, details=describe(obj))
        messages.success(request, _("Dodano wpis do harmonogramu. Ekrany dostaną zmianę przy najbliższym raporcie."))
        warn_conflicts(request, obj)
        return _back_to_calendar(obj)
    return render(request, "panel/schedule_form.html", {"form": form, "obj": None, "back": target_key(kind, target)})


@panel_view()
def schedule_edit(request, pk):
    obj = get_object_or_404(Schedule, pk=pk)
    scope = request_scope(request)
    if not scope.schedule_ok(obj):
        return _out_of_scope(request)
    form = ScheduleForm(request.POST or None, instance=obj, scope=scope)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        audit(request, "zmiana wpisu", "schedule", obj, details=describe(obj))
        messages.success(request, _("Zapisano wpis harmonogramu."))
        warn_conflicts(request, obj)
        return _back_to_calendar(obj)
    key = f"g{obj.group_id}" if obj.group_id else f"d{obj.device_id}"
    return render(request, "panel/schedule_form.html", {"form": form, "obj": obj, "back": key})


@panel_view()
@require_POST
def schedule_delete(request, pk):
    obj = get_object_or_404(Schedule, pk=pk)
    if not request_scope(request).schedule_ok(obj):
        return _out_of_scope(request)
    key = f"g{obj.group_id}" if obj.group_id else f"d{obj.device_id}"
    details, name = describe(obj), str(obj)
    obj.delete()
    audit(request, "usunięcie wpisu", "schedule", object_id=pk, object_repr=name, details=details)
    messages.success(request, _("Usunięto wpis z harmonogramu."))
    return redirect(f"{reverse('panel:schedule')}?cel={key}")

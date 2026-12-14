# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.shortcuts import render

from devices.models import Device, Event
from playlists.models import Schedule

from ..access import panel_view
from ..health import device_health, media_names, now_playing
from ..scope import request_scope

TILE_COLORS = ["#C9D3E6", "#F3D9C4", "#D6E6DA", "#E6E0F2"]
LEVEL_ORDER = {"bad": 0, "warn": 1, "info": 2, "off": 3, "ok": 4}


@panel_view()
def dashboard(request):
    scope = request_scope(request)
    devices = list(scope.devices(Device.objects.exclude(status=Device.Status.BLOCKED)).prefetch_related("groups"))
    names = media_names()
    rows = []
    for index, device in enumerate(devices):
        health = device_health(device)
        rows.append({
            "device": device,
            "health": health,
            "playing": now_playing(device, names),
            "group": ", ".join(str(g) for g in device.groups.all()),
            "color": TILE_COLORS[index % len(TILE_COLORS)],
        })
    rows.sort(key=lambda r: (LEVEL_ORDER.get(r["health"].level, 9), r["device"].name.lower()))

    active = [r for r in rows if r["device"].status == Device.Status.ACTIVE]
    enabled = scope.schedule_filter(Schedule.objects.filter(enabled=True))
    context = {
        "total": len(rows),
        "online": sum(1 for r in active if r["device"].is_online),
        "offline": sum(1 for r in active if not r["device"].is_online),
        "attention": [r for r in active if r["health"].is_problem],
        "pending": [r["device"] for r in rows if r["device"].status == Device.Status.PENDING],
        "active_playlists": enabled.values("playlist").distinct().count(),
        "scheduled_groups": enabled.exclude(group=None).values("group").distinct().count(),
        "tiles": rows[:12],
        "events": Event.objects.filter(device__in=scope.devices()).select_related("device")[:6]
        if scope.restricted else Event.objects.select_related("device")[:6],
    }
    return render(request, "panel/dashboard.html", context)

# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from devices.models import Device, Event
from notifications.models import ALERT_DELAYS, DeviceAlert, MailSettings

from ..access import panel_view
from ..audit import audit
from ..health import device_health
from .common import redirect_next

RULES = [
    ("Urządzenie offline", "brak raportu dłużej niż 5 min", "krytyczny", ALERT_DELAYS["offline"]),
    ("Odtwarzacz nie działa", "mpv nie odpowiada", "krytyczny", ALERT_DELAYS["player"]),
    ("Obraz zamrożony", "czas odtwarzania stoi", "krytyczny", ALERT_DELAYS["frozen"]),
    ("Czarny obraz", "zrzut ekranu prawie czarny, choć odtwarzacz gra", "ostrzeżenie", ALERT_DELAYS["black"]),
    ("HDMI odłączone", "agent nie widzi podłączonego telewizora", "ostrzeżenie", ALERT_DELAYS["hdmi"]),
    ("Niedobór napięcia", "zgłoszony przez Raspberry Pi; zwykle słaby zasilacz", "ostrzeżenie", ALERT_DELAYS["power"]),
    ("Wysoka temperatura", "80 °C i więcej", "ostrzeżenie", ALERT_DELAYS["temp"]),
    ("Mało miejsca", "mniej niż 10% wolnego miejsca na Pi", "ostrzeżenie", ALERT_DELAYS["disk"]),
    ("Niepełna synchronizacja", "brakuje plików nowej playlisty", "informacja", ALERT_DELAYS["sync"]),
]
MUTE_CHOICES = {"1": timedelta(hours=1), "8": timedelta(hours=8), "24": timedelta(hours=24)}


@panel_view(admin=True)
def alerts(request):
    tab = request.GET.get("tab", "aktywne")
    open_alerts = {(a.device_id, a.kind): a for a in DeviceAlert.objects.filter(resolved_at=None)}
    problems = []
    for device in Device.objects.filter(status=Device.Status.ACTIVE).prefetch_related("groups").order_by("name"):
        health = device_health(device)
        if health.level in ("bad", "warn", "info"):
            problems.append({"device": device, "health": health, "alert": open_alerts.get((device.pk, health.kind))})
    problems.sort(key=lambda p: {"bad": 0, "warn": 1, "info": 2}[p["health"].level])

    context = {
        "tab": tab,
        "problems": problems,
        "rules": RULES,
        "mail": MailSettings.load(),
        "critical": sum(1 for p in problems if p["health"].level == "bad"),
        "warnings": sum(1 for p in problems if p["health"].level == "warn"),
        "resolved_today": DeviceAlert.objects.filter(resolved_at__gte=timezone.now() - timedelta(days=1)).count(),
        "muted": Device.objects.filter(alerts_muted_until__gt=timezone.now()).order_by("name"),
        "now": timezone.now(),
    }
    device_id = request.GET.get("urzadzenie", "")
    if tab == "historia":
        history = DeviceAlert.objects.select_related("device").exclude(resolved_at=None)
        if device_id:
            history = history.filter(device_id=device_id)
        context.update({"page": Paginator(history, 40).get_page(request.GET.get("strona")),
                        "devices": Device.objects.order_by("name"), "device_id": device_id})
    elif tab == "zdarzenia":
        events = Event.objects.select_related("device")
        if device_id:
            events = events.filter(device_id=device_id)
        context.update({"page": Paginator(events, 40).get_page(request.GET.get("strona")),
                        "devices": Device.objects.order_by("name"), "device_id": device_id})
    return render(request, "panel/alerts.html", context)


@panel_view(admin=True)
@require_POST
def device_mute(request, pk):
    device = get_object_or_404(Device, pk=pk)
    hours = request.POST.get("hours", "")
    if hours in MUTE_CHOICES:
        device.alerts_muted_until = timezone.now() + MUTE_CHOICES[hours]
        messages.success(request, f"Alerty e-mail dla „{device.name}” wyciszone na {hours} h.")
    else:
        device.alerts_muted_until = None
        messages.success(request, f"Wyciszenie „{device.name}” zdjęte.")
    device.save(update_fields=["alerts_muted_until"])
    audit(request, f"wyciszenie alertów: {hours} h" if hours in MUTE_CHOICES else "zdjęcie wyciszenia", "device", device)
    Event.objects.create(device=device, kind="alerts_muted",
                         message=f"Wyciszenie alertów: {hours or 'zdjęte'} h ({request.user.get_username()})")
    return redirect_next(request, "panel:alerts")

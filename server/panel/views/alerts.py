# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.translation import gettext, gettext_lazy
from django.views.decorators.http import require_POST

from devices.models import Device, Event
from devices.services import log_event
from notifications.models import ALERT_DELAYS, DeviceAlert, MailSettings

from ..access import panel_view
from ..audit import audit
from ..health import device_health
from .common import redirect_next

_CRITICAL = gettext_lazy("krytyczny")
_WARNING = gettext_lazy("ostrzeżenie")
_INFO = gettext_lazy("informacja")
RULES = [
    (gettext_lazy("Urządzenie offline"), gettext_lazy("brak raportu dłużej niż 5 min"), _CRITICAL,
     ALERT_DELAYS["offline"]),
    (gettext_lazy("Odtwarzacz nie działa"), gettext_lazy("mpv nie odpowiada"), _CRITICAL, ALERT_DELAYS["player"]),
    (gettext_lazy("Obraz zamrożony"), gettext_lazy("czas odtwarzania stoi"), _CRITICAL, ALERT_DELAYS["frozen"]),
    (gettext_lazy("Czarny obraz"), gettext_lazy("zrzut ekranu prawie czarny, choć odtwarzacz gra"), _WARNING,
     ALERT_DELAYS["black"]),
    (gettext_lazy("HDMI odłączone"), gettext_lazy("agent nie widzi podłączonego telewizora"), _WARNING,
     ALERT_DELAYS["hdmi"]),
    (gettext_lazy("Niedobór napięcia"), gettext_lazy("zgłoszony przez Raspberry Pi; zwykle słaby zasilacz"), _WARNING,
     ALERT_DELAYS["power"]),
    (gettext_lazy("Wysoka temperatura"), gettext_lazy("80 °C i więcej"), _WARNING, ALERT_DELAYS["temp"]),
    (gettext_lazy("Mało miejsca"), gettext_lazy("mniej niż 10% wolnego miejsca na Pi"), _WARNING, ALERT_DELAYS["disk"]),
    (gettext_lazy("Niepełna synchronizacja"), gettext_lazy("brakuje plików nowej playlisty"), _INFO,
     ALERT_DELAYS["sync"]),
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
        messages.success(request, gettext("Alerty e-mail dla „%(name)s” wyciszone na %(hours)s h.")
                         % {"name": device.name, "hours": hours})
    else:
        device.alerts_muted_until = None
        messages.success(request, gettext("Wyciszenie „%(name)s” zdjęte.") % {"name": device.name})
    device.save(update_fields=["alerts_muted_until"])
    audit(request, f"wyciszenie alertów: {hours} h" if hours in MUTE_CHOICES else "zdjęcie wyciszenia", "device", device)
    if hours:
        log_event(device, "alerts_muted", gettext_lazy("Wyciszenie alertów: %(hours)s h (%(user)s)"), hours=hours,
                  user=request.user.get_username())
    else:
        log_event(device, "alerts_muted", gettext_lazy("Wyciszenie alertów zdjęte (%(user)s)"),
                  user=request.user.get_username())
    return redirect_next(request, "panel:alerts")

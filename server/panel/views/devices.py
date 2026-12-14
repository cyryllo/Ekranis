# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_lazy, ngettext
from django.views.decorators.http import require_POST

from devices.apt_repo import available_version, is_older
from devices.display import effective_for_device
from devices.models import Command, Device, Group
from devices.screenshots import path_for as screenshot_path
from devices.services import (approve_devices, block_devices, log_event, queue_command, remove_devices,
                              retire_pending)
from playlists.evaluation import is_active, schedules_for_device
from playlists.manifest import build_manifest

from ..scope import request_scope
from ..access import panel_view
from ..forms import DeviceSettingsForm
from ..health import device_health, media_names, now_playing
from ..audit import audit, changes
from .common import redirect_next
from .display_hours import hours_form_context

FILTERS = {
    "ok": gettext_lazy("Online"),
    "uwaga": gettext_lazy("Uwaga"),
    "offline": gettext_lazy("Offline"),
    "oczekuja": gettext_lazy("Oczekują"),
    "agent": gettext_lazy("Starszy agent"),
}
COMMAND_LABELS = dict(Command.Kind.choices)


def _matches(filter_key, device, health, available=None):
    if filter_key == "agent":
        return device.status == Device.Status.ACTIVE and is_older(device.agent_version, available)
    if filter_key == "ok":
        return device.status == Device.Status.ACTIVE and health.level in ("ok", "info")
    if filter_key == "uwaga":
        return device.status == Device.Status.ACTIVE and health.level == "warn"
    if filter_key == "offline":
        return device.status == Device.Status.ACTIVE and health.level == "bad"
    if filter_key == "oczekuja":
        return device.status == Device.Status.PENDING
    return True


@panel_view(admin=True)
def device_list(request):
    q = request.GET.get("q", "").strip()
    group_id = request.GET.get("grupa", "")
    state = request.GET.get("stan", "")

    qs = Device.objects.exclude(status=Device.Status.BLOCKED).prefetch_related("groups").order_by("name")
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(hostname__icontains=q) | Q(last_ip__icontains=q)
                       | Q(mac__icontains=q) | Q(serial__icontains=q))
    if group_id.isdigit():
        group = Group.objects.filter(pk=group_id).first()
        if group:
            ids = {group.pk}
            frontier = [group.pk]
            while frontier:
                children = list(Group.objects.filter(parent_id__in=frontier).values_list("pk", flat=True))
                frontier = [c for c in children if c not in ids]
                ids.update(frontier)
            qs = qs.filter(groups__in=ids).distinct()

    names = media_names()
    available = available_version()
    rows = [{"device": d, "health": device_health(d), "playing": now_playing(d, names),
             "outdated": d.status == Device.Status.ACTIVE and is_older(d.agent_version, available)} for d in qs]
    counts = {key: sum(1 for r in rows if _matches(key, r["device"], r["health"], available)) for key in FILTERS}
    total = len(rows)
    if state in FILTERS:
        rows = [r for r in rows if _matches(state, r["device"], r["health"], available)]

    page = Paginator(rows, 25).get_page(request.GET.get("strona"))
    pending = Device.objects.filter(status=Device.Status.PENDING).order_by("-created_at")
    context = {
        "page": page,
        "filters": [(key, label, counts[key]) for key, label in FILTERS.items() if key != "agent" or counts[key]],
        "agent_available": available,
        "state": state,
        "total": total,
        "q": q,
        "group_id": group_id,
        "groups": Group.objects.all(),
        "pending": pending,
    }
    return render(request, "panel/devices.html", context)


@panel_view(admin=True)
@require_POST
def device_bulk(request):
    ids = request.POST.getlist("ids")
    action = request.POST.get("action")
    devices = list(Device.objects.filter(pk__in=ids))
    if not devices:
        messages.warning(request, _("Nie zaznaczono żadnego urządzenia."))
    elif action in (Command.Kind.RELOAD, Command.Kind.SYNC, Command.Kind.RESTART_PLAYER, Command.Kind.UPDATE_AGENT):
        n = queue_command(devices, action, user=request.user)
        audit(request, f"polecenie: {COMMAND_LABELS[action]}", "device",
              object_repr=", ".join(d.name for d in devices), details=f"{n} urządzeń")
        messages.success(request, ngettext("Polecenie „%(command)s” wysłane do %(n)s urządzenia.",
                                           "Polecenie „%(command)s” wysłane do %(n)s urządzeń.", n)
                         % {"command": COMMAND_LABELS[action], "n": n})
    elif action == "approve":
        n = approve_devices(devices)
        audit(request, "akceptacja", "device", object_repr=", ".join(d.name for d in devices))
        messages.success(request, _("Zaakceptowano urządzenia: %(n)s.") % {"n": n})
    else:
        messages.error(request, _("Nieznana akcja."))
    return redirect_next(request, "panel:devices")


@panel_view(admin=True)
@require_POST
def device_approve(request, pk):
    device = get_object_or_404(Device, pk=pk)
    approve_devices([device])
    audit(request, "akceptacja", "device", device)
    messages.success(request, _("Zaakceptowano „%(name)s”. Ekran pobierze treści przy najbliższym raporcie.")
                     % {"name": device.name})
    return redirect_next(request, "panel:device-detail", pk=device.pk)


@panel_view(admin=True)
@require_POST
def device_block(request, pk):
    device = get_object_or_404(Device, pk=pk)
    block_devices([device])
    audit(request, "blokada", "device", device)
    messages.warning(request, _("Zablokowano „%(name)s”. Urządzenie straciło dostęp do serwera.") % {"name": device.name})
    return redirect_next(request, "panel:devices")


@panel_view(admin=True)
@require_POST
def device_retire(request, pk):
    """Wycofanie ekranu: urządzenie samo odinstaluje agenta i wyrejestruje się (usunięcie z panelu)."""
    device = get_object_or_404(Device, pk=pk)
    if device.status != Device.Status.ACTIVE:
        messages.error(request, _("Wycofać można tylko aktywny ekran. Ten usuń przyciskiem „Usuń z panelu”."))
    elif retire_pending(device):
        messages.info(request, _("Wycofanie już czeka na ekran."))
    else:
        queue_command([device], Command.Kind.RETIRE, user=request.user)
        audit(request, "wycofanie (zlecone)", "device", device)
        messages.success(request, _("„%(name)s”: ekran odinstaluje agenta przy najbliższym raporcie (do minuty) "
                                    "i sam zniknie z panelu.") % {"name": device.name})
    return redirect(reverse("panel:device-detail", args=[device.pk]) + "?tab=ustawienia")


@panel_view(admin=True)
@require_POST
def device_remove(request, pk):
    """Usunięcie z panelu bez udziału ekranu (Pi wyłączone, zepsute albo już odinstalowane)."""
    device = get_object_or_404(Device, pk=pk)
    audit(request, "usunięcie", "device", device)
    remove_devices([device])
    messages.warning(request, _("Usunięto „%(name)s” z panelu. Jeśli Pi jeszcze działa, odinstaluj na nim agenta: "
                                "sudo ekranis-uninstall --offline") % {"name": device.name})
    return redirect("panel:devices")


@panel_view(admin=True)
@require_POST
def device_command(request, pk):
    device = get_object_or_404(Device, pk=pk)
    kind = request.POST.get("kind")
    if kind not in COMMAND_LABELS or kind == Command.Kind.RETIRE:  # wycofanie ma własny widok
        messages.error(request, _("Nieznane polecenie."))
    else:
        queue_command([device], kind, user=request.user)
        audit(request, f"polecenie: {COMMAND_LABELS[kind]}", "device", device)
        messages.success(request, _("„%(command)s”: urządzenie wykona polecenie przy najbliższym raporcie (do minuty).")
                         % {"command": COMMAND_LABELS[kind]})
    return redirect("panel:device-detail", pk=device.pk)


@panel_view()
def device_screenshot(request, pk):
    """Ostatni zrzut ekranu (pulpit pokazuje go także operatorom, ograniczonym tylko z ich grup)."""
    device = get_object_or_404(request_scope(request).devices(), pk=pk)
    path = screenshot_path(device)
    if not path.exists():
        raise Http404
    response = FileResponse(open(path, "rb"), content_type="image/jpeg")
    response["Cache-Control"] = "private, max-age=60"
    return response


@panel_view(admin=True)
def device_detail(request, pk):
    device = get_object_or_404(Device.objects.prefetch_related("groups"), pk=pk)
    tab = request.GET.get("tab", "przeglad")
    form = None
    if tab == "ustawienia":
        if request.method == "POST":
            form = DeviceSettingsForm(request.POST, instance=device)
            if form.is_valid():
                form.save()
                log_event(device, "settings", gettext_lazy("Zmieniono ustawienia (%(user)s)"), user=request.user.get_username())
                audit(request, "zmiana ustawień", "device", device, details=changes(form))
                messages.success(request, _("Zapisano ustawienia urządzenia."))
                return redirect(f"{request.path}?tab=ustawienia")
        else:
            form = DeviceSettingsForm(instance=device)

    status = device.last_status or {}
    schedules = list(schedules_for_device(device))
    current = None
    for schedule in schedules:
        if is_active(schedule) and current is None and schedule.playlist.items.exists():
            current = schedule
    sync_ok = None
    if device.status == Device.Status.ACTIVE and device.manifest_version_reported:
        sync_ok = device.manifest_version_reported == build_manifest(device)["version"]

    context = {
        "device": device,
        "tab": tab,
        "form": form,
        "health": device_health(device),
        "playing": now_playing(device, media_names()),
        "status": status,
        "system": status.get("system") or {},
        "playback": status.get("playback") or {},
        "sync": status.get("sync") or {},
        "schedules": [{"s": s, "active": is_active(s), "current": s == current} for s in schedules],
        "current": current,
        "sync_ok": sync_ok,
        "events": device.events.all()[:30],
        "commands": device.commands.all()[:10],
        "retire_command": retire_pending(device),
        "agent_available": available_version(),
        "agent_outdated": is_older(device.agent_version, available_version()),
        "display": status.get("display") or {},
        "display_hours": effective_for_device(device),
    }
    own_hours = list(device.display_hours.all())
    context.update(own_hours=own_hours, **hours_form_context(request, own_hours))
    return render(request, "panel/device_detail.html", context)

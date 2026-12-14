# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Godziny pracy ekranów: dodawanie, zmiana i usuwanie okien dla grupy albo urządzenia."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from devices.display import window_label
from devices.models import Device, DisplayHours, Group

from ..access import panel_view
from ..audit import audit
from ..forms import DisplayHoursForm


def _add(request, target, field, back):
    form = DisplayHoursForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            messages.error(request, " ".join(errors))
        return redirect(back)
    window = DisplayHours.objects.create(**{field: target}, days=form.days,
                                         start_time=form.cleaned_data["start_time"],
                                         end_time=form.cleaned_data["end_time"])
    audit(request, "dodanie godzin pracy", "device" if field == "device" else "group", target,
          details=window_label(window))
    messages.success(request, _("Dodano godziny pracy: %(window)s. Ekrany dostaną zmianę w ciągu minuty.")
                     % {"window": window_label(window)})
    return redirect(back)


def hours_form_context(request, windows):
    """Formularz godzin pracy: pusty (dodawanie) albo wypełniony oknem z ``?godziny=<id>`` (edycja)."""
    raw = request.GET.get("godziny", "")
    editing = next((w for w in windows if str(w.pk) == raw), None)
    if editing is None:
        return {"hours_form": DisplayHoursForm(), "editing_hours": None}
    form = DisplayHoursForm(initial={"days_list": list(editing.days), "start_time": editing.start_time,
                                     "end_time": editing.end_time})
    return {"hours_form": form, "editing_hours": editing}


def _edit(request, target, field, hid, back, retry):
    window = get_object_or_404(DisplayHours, pk=hid, **{field: target})
    form = DisplayHoursForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            messages.error(request, " ".join(errors))
        return redirect(retry)
    before = window_label(window)
    window.days = form.days
    window.start_time = form.cleaned_data["start_time"]
    window.end_time = form.cleaned_data["end_time"]
    window.save()
    after = window_label(window)
    audit(request, "zmiana godzin pracy", "device" if field == "device" else "group", target,
          details=f"{before} → {after}")
    messages.success(request, _("Zmieniono godziny pracy: %(window)s. Ekrany dostaną zmianę w ciągu minuty.")
                     % {"window": after})
    return redirect(back)


def _delete(request, target, field, hid, back):
    window = get_object_or_404(DisplayHours, pk=hid, **{field: target})
    label = window_label(window)
    window.delete()
    audit(request, "usunięcie godzin pracy", "device" if field == "device" else "group", target, details=label)
    messages.success(request, _("Usunięto godziny pracy: %(window)s.") % {"window": label})
    return redirect(back)


@panel_view(admin=True)
@require_POST
def group_display_add(request, pk):
    group = get_object_or_404(Group, pk=pk)
    return _add(request, group, "group", reverse("panel:group-detail", args=[pk]) + "#godziny-h")


@panel_view(admin=True)
@require_POST
def group_display_edit(request, pk, hid):
    group = get_object_or_404(Group, pk=pk)
    back = reverse("panel:group-detail", args=[pk])
    return _edit(request, group, "group", hid, back + "#godziny-h", f"{back}?godziny={hid}#godziny-h")


@panel_view(admin=True)
@require_POST
def group_display_delete(request, pk, hid):
    group = get_object_or_404(Group, pk=pk)
    return _delete(request, group, "group", hid, reverse("panel:group-detail", args=[pk]) + "#godziny-h")


@panel_view(admin=True)
@require_POST
def device_display_add(request, pk):
    device = get_object_or_404(Device, pk=pk)
    return _add(request, device, "device", reverse("panel:device-detail", args=[pk]) + "?tab=harmonogram")


@panel_view(admin=True)
@require_POST
def device_display_edit(request, pk, hid):
    device = get_object_or_404(Device, pk=pk)
    back = reverse("panel:device-detail", args=[pk]) + "?tab=harmonogram"
    return _edit(request, device, "device", hid, back + "#godz-h", f"{back}&godziny={hid}#godz-h")


@panel_view(admin=True)
@require_POST
def device_display_delete(request, pk, hid):
    device = get_object_or_404(Device, pk=pk)
    return _delete(request, device, "device", hid, reverse("panel:device-detail", args=[pk]) + "?tab=harmonogram")

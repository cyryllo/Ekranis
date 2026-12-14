# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from devices.display import nearest_group_windows
from devices.models import Device, Group
from playlists.evaluation import schedules_for_group

from ..access import panel_view
from ..audit import audit
from ..forms import AssignDevicesForm, GroupForm
from ..health import device_health, media_names, now_playing
from .display_hours import hours_form_context


def group_tree():
    """Płaska lista (grupa, głębokość, liczba ekranów w poddrzewie) w kolejności drzewa."""
    groups = list(Group.objects.prefetch_related("devices"))
    children = {}
    for group in groups:
        children.setdefault(group.parent_id, []).append(group)
    for siblings in children.values():
        siblings.sort(key=lambda g: g.name.lower())

    def subtree_devices(group):
        ids = {d.pk for d in group.devices.all() if d.status != Device.Status.BLOCKED}
        for child in children.get(group.pk, []):
            ids |= subtree_devices(child)
        return ids

    out = []

    def walk(parent_id, depth):
        for group in children.get(parent_id, []):
            out.append({"group": group, "depth": depth, "count": len(subtree_devices(group)),
                        "indent": 12 + depth * 24})
            walk(group.pk, depth + 1)

    walk(None, 0)
    return out


@panel_view(admin=True)
def group_list(request):
    first = Group.objects.filter(parent=None).order_by("name").first()
    if first:
        return redirect("panel:group-detail", pk=first.pk)
    return render(request, "panel/groups.html", {"tree": [], "group": None, "create_form": GroupForm()})


@panel_view(admin=True)
def group_detail(request, pk):
    group = get_object_or_404(Group, pk=pk)
    tree = group_tree()
    subtree_count = next((row["count"] for row in tree if row["group"].pk == group.pk), 0)
    names = media_names()
    direct = [{"device": d, "health": device_health(d), "playing": now_playing(d, names)}
              for d in group.devices.exclude(status=Device.Status.BLOCKED).order_by("name")]
    schedules = list(schedules_for_group(group))
    context = {
        "tree": tree,
        "group": group,
        "lineage": list(reversed(group.lineage()))[:-1],
        "subtree_count": subtree_count,
        "online": sum(1 for r in direct if r["device"].is_online),
        "direct": direct,
        "schedules": [{"s": s, "own": s.group_id == group.pk} for s in schedules],
        "create_form": GroupForm(initial={"parent": group}),
        "rename_form": GroupForm(instance=group),
        "assign_form": AssignDevicesForm(group=group),
        "inherited_hours": nearest_group_windows(group.parent) if group.parent_id else (None, []),
    }
    own_hours = list(group.display_hours.all())
    context.update(own_hours=own_hours, **hours_form_context(request, own_hours))
    return render(request, "panel/groups.html", context)


@panel_view(admin=True)
@require_POST
def group_create(request):
    form = GroupForm(request.POST)
    if form.is_valid():
        group = form.save()
        audit(request, "utworzenie", "group", group)
        messages.success(request, _("Utworzono grupę „%(name)s”.") % {"name": group})
        return redirect("panel:group-detail", pk=group.pk)
    messages.error(request, _("Nie udało się utworzyć grupy: %(errors)s")
                   % {"errors": "; ".join(e for errs in form.errors.values() for e in errs)})
    return redirect("panel:groups")


@panel_view(admin=True)
@require_POST
def group_edit(request, pk):
    group = get_object_or_404(Group, pk=pk)
    old_name = str(group)
    form = GroupForm(request.POST, instance=group)
    if form.is_valid():
        form.save()
        audit(request, "zmiana", "group", group, details=f"było: {old_name}")
        messages.success(request, _("Zapisano grupę."))
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("panel:group-detail", pk=group.pk)


@panel_view(admin=True)
@require_POST
def group_delete(request, pk):
    group = get_object_or_404(Group, pk=pk)
    parent_id = group.parent_id
    name = str(group)
    try:
        group.delete()
    except ProtectedError:
        messages.error(request, _("Grupa ma podgrupy. Najpierw usuń albo przenieś podgrupy."))
        return redirect("panel:group-detail", pk=pk)
    audit(request, "usunięcie", "group", object_id=pk, object_repr=name)
    messages.success(request, _("Usunięto grupę. Ekrany z tej grupy zostały, tylko bez przypisania do niej."))
    return redirect("panel:group-detail", pk=parent_id) if parent_id else redirect("panel:groups")


@panel_view(admin=True)
@require_POST
def group_assign(request, pk):
    group = get_object_or_404(Group, pk=pk)
    form = AssignDevicesForm(request.POST, group=group)
    if form.is_valid():
        for device in form.cleaned_data["devices"]:
            device.groups.add(group)
        audit(request, "przypisanie ekranów", "group", group,
              details=", ".join(d.name for d in form.cleaned_data["devices"]))
        messages.success(request, _("Przypisano ekrany: %(n)s.") % {"n": len(form.cleaned_data["devices"])})
    return redirect("panel:group-detail", pk=group.pk)


@panel_view(admin=True)
@require_POST
def group_unassign(request, pk, device_id):
    group = get_object_or_404(Group, pk=pk)
    device = get_object_or_404(Device, pk=device_id)
    device.groups.remove(group)
    audit(request, "odpięcie ekranu", "group", group, details=device.name)
    messages.success(request, _("„%(device)s” nie należy już do grupy „%(group)s”.")
                     % {"device": device.name, "group": group.name})
    return redirect("panel:group-detail", pk=group.pk)

# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.contrib import messages
from django.db.models import Max, Q
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from devices.models import Device
from library.models import Media
from playlists.models import Playlist, PlaylistItem

from ..access import panel_view
from ..audit import audit, changes
from ..forms import PlaylistForm
from ..scope import request_scope
from .media import decorate


def is_htmx(request):
    return request.headers.get("HX-Request") == "true"


def item_seconds(item):
    if item.media.kind == Media.Kind.IMAGE:
        return item.duration or settings.EKRANIS_DEFAULT_IMAGE_DURATION
    return int(round(item.media.duration or 0))


def normalize_positions(playlist):
    for index, item in enumerate(playlist.items.order_by("position", "id"), start=1):
        if item.position != index:
            item.position = index
            item.save(update_fields=["position"])


def playlist_summary(playlist):
    items = list(playlist.items.select_related("media"))
    return len(items), sum(item_seconds(i) for i in items)


def editor_context(playlist, editable=True):
    items = []
    for item in playlist.items.select_related("media").order_by("position", "id"):
        card = decorate(item.media)
        card.update({"item": item, "seconds": item_seconds(item)})
        items.append(card)
    count = len(items)
    total = sum(i["seconds"] for i in items)
    schedules = playlist.schedules.select_related("group", "device").order_by("-priority")
    return {"playlist": playlist, "items": items, "count": count, "total": total, "schedules": schedules,
            "default_image": settings.EKRANIS_DEFAULT_IMAGE_DURATION, "editable": editable}


def editable_playlist(request, pk):
    """Playlista do zmiany; poza zakresem użytkownika (gra też na cudzych ekranach): odmowa."""
    playlist = get_object_or_404(Playlist, pk=pk)
    if not request_scope(request).playlist_ok(playlist):
        raise PermissionDenied(
            _("Ta playlista gra też na ekranach spoza Twoich grup. Zmienić ją może administrator."))
    return playlist


def screens_reached(schedules):
    """Ile aktywnych ekranów obejmują wpisy harmonogramu tej playlisty (grupy z podgrupami)."""
    schedules = [s for s in schedules if s.enabled]
    if not schedules:
        return 0
    count = 0
    for device in Device.objects.filter(status=Device.Status.ACTIVE).prefetch_related("groups__parent"):
        group_ids = device.group_ids()
        if any(s.device_id == device.pk or s.group_id in group_ids for s in schedules):
            count += 1
    return count


def library_items(q=""):
    qs = Media.objects.filter(status=Media.Status.READY)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(tags__icontains=q))
    return [decorate(m) for m in qs.order_by("-created_at")[:30]]


def all_playlists():
    rows = []
    for playlist in Playlist.objects.order_by("name"):
        count, total = playlist_summary(playlist)
        rows.append({"p": playlist, "count": count, "total": total, "schedules": playlist.schedules.count()})
    return rows


@panel_view()
def playlist_list(request):
    first = Playlist.objects.order_by("name").first()
    if first:
        return redirect("panel:playlist-detail", pk=first.pk)
    return render(request, "panel/playlists.html", {"playlists": [], "create_form": PlaylistForm()})


@panel_view()
def playlist_detail(request, pk):
    playlist = get_object_or_404(Playlist, pk=pk)
    context = editor_context(playlist, request_scope(request).playlist_ok(playlist))
    context.update({
        "playlists": all_playlists(),
        "library": library_items(),
        "create_form": PlaylistForm(),
        "edit_form": PlaylistForm(instance=playlist),
        "screens": screens_reached(context["schedules"]),
    })
    return render(request, "panel/playlists.html", context)


def _editor_response(request, playlist):
    if is_htmx(request):
        return render(request, "panel/_playlist_editor.html", editor_context(playlist, True))
    return redirect("panel:playlist-detail", pk=playlist.pk)


@panel_view()
@require_POST
def playlist_create(request):
    form = PlaylistForm(request.POST)
    if form.is_valid():
        playlist = form.save()
        audit(request, "utworzenie", "playlist", playlist)
        messages.success(request, _("Utworzono playlistę „%(name)s”. Dodaj do niej materiały z biblioteki.")
                         % {"name": playlist.name})
        return redirect("panel:playlist-detail", pk=playlist.pk)
    messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("panel:playlists")


@panel_view()
@require_POST
def playlist_edit(request, pk):
    playlist = editable_playlist(request, pk)
    form = PlaylistForm(request.POST, instance=playlist)
    if form.is_valid():
        form.save()
        audit(request, "zmiana", "playlist", playlist, details=changes(form))
        messages.success(request, _("Zapisano playlistę."))
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("panel:playlist-detail", pk=pk)


@panel_view()
@require_POST
def playlist_delete(request, pk):
    playlist = editable_playlist(request, pk)
    name = playlist.name
    schedules = playlist.schedules.count()
    playlist.delete()
    audit(request, "usunięcie", "playlist", object_id=pk, object_repr=name,
          details=f"usunięte wpisy harmonogramu: {schedules}")
    messages.success(request,
                     _("Usunięto playlistę „%(name)s” razem z jej wpisami w harmonogramie.") % {"name": name})
    return redirect("panel:playlists")


@panel_view()
@require_POST
def playlist_add(request, pk, media_id):
    playlist = editable_playlist(request, pk)
    media = get_object_or_404(Media, pk=media_id)
    last = playlist.items.aggregate(m=Max("position"))["m"] or 0
    PlaylistItem.objects.create(playlist=playlist, media=media, position=last + 1)
    playlist.save(update_fields=["updated_at"])
    audit(request, "dodanie pozycji", "playlist", playlist, details=media.name)
    return _editor_response(request, playlist)


@panel_view()
@require_POST
def playlist_item_move(request, pk, item_id, direction):
    playlist = editable_playlist(request, pk)
    normalize_positions(playlist)
    items = list(playlist.items.order_by("position", "id"))
    index = next((i for i, it in enumerate(items) if it.pk == item_id), None)
    if index is not None:
        target = index - 1 if direction == "gora" else index + 1
        if 0 <= target < len(items):
            a, b = items[index], items[target]
            a.position, b.position = b.position, a.position
            a.save(update_fields=["position"])
            b.save(update_fields=["position"])
            playlist.save(update_fields=["updated_at"])
            audit(request, "zmiana kolejności", "playlist", playlist,
                  details=f"{a.media.name}: pozycja {b.position} → {a.position}")
    return _editor_response(request, playlist)


@panel_view()
@require_POST
def playlist_item_remove(request, pk, item_id):
    playlist = editable_playlist(request, pk)
    item = playlist.items.select_related("media").filter(pk=item_id).first()
    if item:
        item.delete()
        audit(request, "usunięcie pozycji", "playlist", playlist, details=item.media.name)
    normalize_positions(playlist)
    playlist.save(update_fields=["updated_at"])
    return _editor_response(request, playlist)


@panel_view()
@require_POST
def playlist_item_duration(request, pk, item_id):
    playlist = editable_playlist(request, pk)
    item = get_object_or_404(PlaylistItem, pk=item_id, playlist=playlist)
    raw = request.POST.get("duration", "").strip()
    if raw == "":
        item.duration = None
    elif raw.isdigit() and 1 <= int(raw) <= 3600:
        item.duration = int(raw)
    else:
        if not is_htmx(request):
            messages.error(request, _("Czas musi być liczbą sekund od 1 do 3600."))
        return _editor_response(request, playlist)
    item.save(update_fields=["duration"])
    playlist.save(update_fields=["updated_at"])
    audit(request, "czas wyświetlania", "playlist", playlist,
          details=f"{item.media.name}: {item.duration or 'domyślny'} s")
    return _editor_response(request, playlist)


@panel_view()
def playlist_library(request, pk):
    playlist = get_object_or_404(Playlist, pk=pk)
    return render(request, "panel/_playlist_library.html",
                  {"playlist": playlist, "library": library_items(request.GET.get("q", "").strip())})

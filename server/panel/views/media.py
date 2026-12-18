# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import mimetypes
import shutil
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Prefetch, ProtectedError, Q, Sum
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import translation
from django.utils.translation import gettext, gettext_lazy
from django.views.decorators.http import require_POST

from library.documents import DOCUMENT_EXTENSIONS, delete_source, store_source
from library.importer import ImportResult, ingest_file, natural_key, playlist_from_media
from library.models import Document, Media
from library.storage import IMAGE_EXTENSIONS, VIDEO_EXTENSIONS, abs_path
from library.tasks import convert_document
from library.thumbnails import has_thumb, thumb_path
from playlists.models import Playlist, Schedule

from ..access import panel_view
from ..audit import audit, changes
from ..forms import MediaEditForm
from ..scope import request_scope
from .common import redirect_next

THUMB_COLORS = ["#C9D3E6", "#D6E6DA", "#F3D9C4", "#E6E0F2"]
KINDS = [("", gettext_lazy("Wszystko")), ("video", gettext_lazy("Wideo")), ("image", gettext_lazy("Obrazy"))]
ACCEPT = ",".join(sorted(IMAGE_EXTENSIONS | VIDEO_EXTENSIONS | DOCUMENT_EXTENSIONS))
SLIDE_SECONDS_MIN, SLIDE_SECONDS_MAX = 2, 600


def decorate(media):
    """Dane do karty materiału: kolor zastępczej miniatury i rozszerzenie."""
    ext = Path(media.rel_path).suffix.lstrip(".").upper()
    return {"m": media, "ext": ext, "color": THUMB_COLORS[media.pk % len(THUMB_COLORS)],
            "is_image": media.kind == Media.Kind.IMAGE, "is_video": media.kind == Media.Kind.VIDEO,
            "has_thumb": media.status == Media.Status.READY and has_thumb(media)}


@panel_view()
def media_list(request):
    folder = request.GET.get("folder")
    kind = request.GET.get("rodzaj", "")
    q = request.GET.get("q", "").strip()

    qs = Media.objects.all()
    if folder is not None:
        qs = qs.filter(folder=folder)
    if kind in ("video", "image"):
        qs = qs.filter(kind=kind)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(tags__icontains=q) | Q(original_name__icontains=q))
    folders = Media.objects.values("folder").annotate(n=Count("id")).order_by("folder")

    disk = None
    store = Path(settings.EKRANIS_MEDIA_STORE)
    if store.exists():
        usage = shutil.disk_usage(store)
        disk = {"used": usage.used, "total": usage.total, "pct": round(100 * usage.used / usage.total, 1)}
    items = [decorate(m) for m in qs.order_by("-created_at")[:200]]
    # Prezentacje w konwersji i nieudane (gotowe widać już jako zwykłe materiały).
    documents = list(Document.objects.exclude(status=Document.Status.READY).order_by("-created_at")[:50])
    converting = (Document.Status.PENDING, Document.Status.CONVERTING)
    context = {
        "items": items,
        "documents": documents,
        # Siatka odświeża się sama, dopóki coś jest w przetwarzaniu albo w konwersji.
        "processing": any(card["m"].status == Media.Status.PROCESSING for card in items)
        or any(d.status in converting for d in documents),
        "doc_modes": Document.Mode.choices,
        "folders": folders,
        "folder": folder,
        "kind": kind,
        "kinds": KINDS,
        "q": q,
        "all_count": Media.objects.count(),
        "library_bytes": Media.objects.aggregate(s=Sum("size"))["s"] or 0,
        "disk": disk,
        "accept": ACCEPT,
    }
    return render(request, "panel/media.html", context)


@panel_view()
@require_POST
def media_upload(request):
    files = sorted(request.FILES.getlist("files"), key=lambda f: natural_key(f.name))
    folder = request.POST.get("folder", "").strip()[:100]
    playlist_name = request.POST.get("playlist", "").strip()
    documents = [f for f in files if Path(f.name).suffix.lower() in DOCUMENT_EXTENSIONS]
    files = [f for f in files if f not in documents]
    for upload in documents:
        start_conversion(request, upload, folder=folder, playlist_name=playlist_name)
    if documents and not files:
        return redirect("panel:media")
    result = ImportResult()
    for upload in files:
        before = result.created
        ingest_file(upload, upload.name, folder=folder, user=request.user, result=result)
        if result.created > before:
            media = result.media[-1][1]
            audit(request, "wgranie", "media", media, details=f"{upload.name}, {media.size} B, folder: {folder or '—'}")
        elif result.media and result.media[-1][0] == upload.name:
            messages.info(request, gettext("„%(file)s” już jest w bibliotece jako „%(name)s”.")
                          % {"file": upload.name, "name": result.media[-1][1].name})

    if not files and not documents:
        messages.warning(request, gettext("Nie wybrano plików."))
    if result.created:
        messages.success(request, gettext("Wgrano plików: %(count)s. Przygotowanie pod ekrany trwa chwilę.")
                         % {"count": result.created})
    for name, reason in result.skipped:
        messages.warning(request, gettext("Pominięto %(name)s: %(reason)s.") % {"name": name, "reason": reason})
    if playlist_name and result.media:
        playlist = playlist_from_media(playlist_name, [m for _, m in result.media])
        audit(request, "utworzenie z wgranych plików", "playlist", playlist, details=f"pozycji: {len(result.media)}")
        messages.success(request, gettext("Utworzono playlistę „%(name)s” (pozycji: %(count)s).")
                         % {"name": playlist.name, "count": len(result.media)})
        return redirect("panel:playlist-detail", pk=playlist.pk)
    return redirect("panel:media")


def mode_for_audit(mode):
    """Tryb konwersji do dziennika zmian: dziennik zostaje po polsku, niezależnie od języka panelu."""
    with translation.override("pl"):
        return str(Document.Mode(mode).label).lower()


def conversion_options(request, default_mode=Document.Mode.VIDEO, default_seconds=10):
    """Tryb (film/slajdy) i czas slajdu z formularza, z bezpiecznymi wartościami domyślnymi."""
    mode = request.POST.get("doc_mode", default_mode)
    if mode not in Document.Mode.values:
        mode = default_mode
    try:
        seconds = int(request.POST.get("slide_seconds") or default_seconds)
    except ValueError:
        seconds = default_seconds
    return mode, max(SLIDE_SECONDS_MIN, min(SLIDE_SECONDS_MAX, seconds))


def default_folder():
    """Folder prezentacji w języku serwera (wspólny dla wszystkich, niezależnie od języka wgrywającego)."""
    with translation.override(settings.LANGUAGE_CODE):
        return gettext("Prezentacje")


def start_conversion(request, upload, *, folder="", playlist_name=""):
    """Zapisuje prezentację i zleca konwersję workerowi (film MP4 albo osobne slajdy)."""
    mode, seconds = conversion_options(request)
    path, size = store_source(upload, Path(upload.name).suffix.lower())
    doc = Document.objects.create(
        name=Path(upload.name).stem[:200], original_name=upload.name[:255], source_path=str(path), size=size,
        mode=mode, slide_seconds=seconds, folder=folder or default_folder(), playlist_name=playlist_name[:90],
        created_by=request.user,
    )
    transaction.on_commit(lambda: convert_document.delay(doc.pk))
    audit(request, "wgranie prezentacji", "document", doc,
          details=f"{upload.name}, {mode_for_audit(mode)}, slajd {seconds} s")
    if mode == Document.Mode.VIDEO:
        text = gettext("Prezentacja „%(name)s” jest zamieniana na film MP4 (slajd %(seconds)s s). "
                       "Wynik pojawi się w bibliotece.")
    else:
        text = gettext("Prezentacja „%(name)s” jest zamieniana na osobne slajdy (slajd %(seconds)s s). "
                       "Wynik pojawi się w bibliotece.")
    messages.success(request, text % {"name": doc.name, "seconds": seconds})
    return doc


@panel_view()
@require_POST
def document_retry(request, pk):
    doc = get_object_or_404(Document, pk=pk, status=Document.Status.FAILED)
    doc.status, doc.error = Document.Status.PENDING, ""
    doc.save(update_fields=["status", "error"])
    transaction.on_commit(lambda: convert_document.delay(doc.pk))
    audit(request, "ponowna konwersja", "document", doc)
    messages.info(request, gettext("Ponawiam konwersję „%(name)s”.") % {"name": doc.name})
    return redirect("panel:media")


@panel_view()
@require_POST
def document_reconvert(request, pk):
    """Ponowna konwersja gotowej prezentacji z innym trybem albo czasem slajdu, bez ponownego wgrywania."""
    doc = get_object_or_404(Document, pk=pk)
    scope = request_scope(request)
    if doc.status in (Document.Status.PENDING, Document.Status.CONVERTING):
        messages.info(request, gettext("„%(name)s” jest właśnie konwertowana.") % {"name": doc.name})
        return redirect_next(request, "panel:media")
    if not Path(doc.source_path).exists():
        messages.error(request, gettext("Brak pliku źródłowego „%(name)s”. Wgraj prezentację ponownie.")
                       % {"name": doc.original_name})
        return redirect_next(request, "panel:media")
    if not all(scope.media_ok(m) for m in doc.result_media.all()):
        raise PermissionDenied(gettext("Ta prezentacja gra też na ekranach spoza Twoich grup. "
                                       "Zmienić ją może administrator."))
    before = f"{mode_for_audit(doc.mode)}, slajd {doc.slide_seconds} s"
    doc.mode, doc.slide_seconds = conversion_options(request, doc.mode, doc.slide_seconds)
    doc.status, doc.error = Document.Status.PENDING, ""
    doc.save(update_fields=["mode", "slide_seconds", "status", "error"])
    transaction.on_commit(lambda: convert_document.delay(doc.pk))
    after = f"{mode_for_audit(doc.mode)}, slajd {doc.slide_seconds} s"
    audit(request, "ponowna konwersja", "document", doc, details=f"{before} → {after}")
    text = gettext("Prezentacja „%(name)s” jest konwertowana ponownie (%(mode)s, slajd %(seconds)s s). "
                   "Do końca konwersji ekrany grają poprzednią wersję, potem nowa zastąpi ją w playlistach.")
    mode = Document.Mode(doc.mode).label.lower()
    messages.success(request, text % {"name": doc.name, "mode": mode, "seconds": doc.slide_seconds})
    return redirect("panel:media")


@panel_view()
@require_POST
def document_delete(request, pk):
    doc = get_object_or_404(Document, pk=pk)
    if request_scope(request).restricted and doc.created_by_id != request.user.pk:
        raise PermissionDenied(gettext("Usunąć możesz tylko prezentacje wgrane przez siebie."))
    if doc.status in (Document.Status.PENDING, Document.Status.CONVERTING):
        messages.error(request, gettext("„%(name)s” jest właśnie konwertowana. Spróbuj za chwilę.")
                       % {"name": doc.name})
        return redirect("panel:media")
    delete_source(doc)
    doc.delete()
    audit(request, "usunięcie prezentacji", "document", object_id=pk, object_repr=doc.name)
    messages.success(request, gettext("Usunięto prezentację „%(name)s” (gotowe materiały zostają w bibliotece).")
                     % {"name": doc.name})
    return redirect("panel:media")


def media_usage(media):
    """Playlisty z materiałem (bez powtórzeń) i ich wpisy w harmonogramie: gdzie i kiedy gra."""
    return (Playlist.objects.filter(items__media=media).distinct().order_by("name")
            .prefetch_related(Prefetch("schedules", queryset=Schedule.objects.select_related("device", "group")
                                       .order_by("-priority", "pk"))))


@panel_view()
def media_edit(request, pk):
    media = get_object_or_404(Media, pk=pk)
    editable = request_scope(request).media_ok(media)
    form = MediaEditForm(request.POST or None, instance=media)
    if request.method == "POST" and not editable:
        raise PermissionDenied(gettext("Ten materiał gra też na ekranach spoza Twoich grup. "
                                       "Zmienić go może administrator."))
    if request.method == "POST" and form.is_valid():
        form.save()
        audit(request, "zmiana", "media", media, details=changes(form))
        messages.success(request, gettext("Zapisano materiał."))
        return redirect("panel:media")
    playlists = media_usage(media)
    document = media.source_documents.first()
    return render(request, "panel/media_edit.html", {
        "form": form, "item": decorate(media), "playlists": playlists, "editable": editable,
        "document": document,
        "document_source_ok": bool(document and Path(document.source_path).exists()),
        "document_busy": bool(document and document.status in (Document.Status.PENDING, Document.Status.CONVERTING)),
        "document_results": document.result_media.count() if document else 0,
        "doc_modes": Document.Mode.choices,
        "renditions": media.renditions.exclude(profile=None).select_related("profile").order_by("profile__name"),
    })


@panel_view()
@require_POST
def media_delete(request, pk):
    media = get_object_or_404(Media, pk=pk)
    if not request_scope(request).media_ok(media):
        raise PermissionDenied(gettext("Ten materiał gra też na ekranach spoza Twoich grup."))
    try:
        media.delete()
    except ProtectedError:
        names = ", ".join(gettext("„%(name)s”") % {"name": p.name} for p in media_usage(media))
        messages.error(request, gettext("Nie można usunąć „%(name)s”: jest w playlistach %(playlists)s. Usuń go najpierw "
                                        "z tych playlist (samo usunięcie wpisu w harmonogramie nie wystarczy).")
                       % {"name": media.name, "playlists": names})
        return redirect("panel:media-edit", pk=pk)
    audit(request, "usunięcie", "media", object_id=pk, object_repr=media.name)
    messages.success(request, gettext("Usunięto „%(name)s”.") % {"name": media.name})
    return redirect("panel:media")


@panel_view()
def media_thumb(request, pk):
    """Miniatura JPEG (nazwa po sha256, więc przeglądarka może ją trzymać dłużej)."""
    media = get_object_or_404(Media, pk=pk)
    path = thumb_path(media)
    if not path.exists():
        raise Http404
    response = FileResponse(open(path, "rb"), content_type="image/jpeg")
    response["Cache-Control"] = "private, max-age=86400"
    return response


@panel_view()
def media_file(request, pk):
    """Podgląd pliku w panelu (miniatury obrazów)."""
    media = get_object_or_404(Media, pk=pk)
    path = abs_path(media.rel_path)
    if not path.exists():
        raise Http404
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if settings.EKRANIS_USE_X_ACCEL:
        response = HttpResponse(content_type=content_type)
        response["X-Accel-Redirect"] = settings.EKRANIS_X_ACCEL_PREFIX + media.rel_path
        return response
    return FileResponse(open(path, "rb"), content_type=content_type)

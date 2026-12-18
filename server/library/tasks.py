# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import logging
import subprocess

from celery import shared_task

from .models import DisplayProfile, Media, Rendition
from .storage import abs_path
from .thumbnails import make_thumbnail
from .transcode import make_rendition, missing_for_profile, probe

log = logging.getLogger(__name__)


@shared_task
def process_media(media_id):
    media = Media.objects.filter(pk=media_id).first()
    if media is None:
        return None
    try:
        info = probe(abs_path(media.rel_path))
    except (subprocess.SubprocessError, ValueError, OSError) as exc:
        log.warning("ffprobe nie odczytał %s: %s", media, exc)
        info = {}

    if media.kind == Media.Kind.IMAGE:
        info.pop("duration", None)  # obraz ma czas z playlisty, nie z pliku
    media.duration = info.get("duration")
    media.width = info.get("width")
    media.height = info.get("height")
    media.save(update_fields=["duration", "width", "height"])

    Rendition.objects.update_or_create(
        media=media,
        profile=None,
        defaults={
            "sha256": media.sha256,
            "rel_path": media.rel_path,
            "size": media.size,
            "duration": media.duration,
            "width": media.width,
            "height": media.height,
            "status": Media.Status.READY,
        },
    )
    # Film większy niż profil gra dopiero po zmniejszeniu (do tego czasu „W przygotowaniu”); błąd wersji nie
    # blokuje materiału, ekran z tym profilem gra wtedy oryginał.
    for profile in DisplayProfile.objects.all():
        make_rendition(media, profile)

    media.status = Media.Status.READY
    media.error = ""
    media.save(update_fields=["status", "error"])
    make_thumbnail(media)  # po zapisie czasu trwania (kadr wideo z ~10% długości); błąd nie blokuje materiału
    return media.pk


@shared_task
def prepare_profile(profile_id):
    """Wersje gotowych filmów pod nowy (albo przywrócony) profil. Do tego czasu ekrany grają oryginały."""
    profile = DisplayProfile.objects.filter(pk=profile_id).first()
    if profile is None:
        return 0
    count = 0
    for media in missing_for_profile(profile):
        if DisplayProfile.objects.filter(pk=profile_id).exists():  # profil mógł zniknąć w trakcie
            make_rendition(media, profile)
            count += 1
    return count


@shared_task
def convert_document(document_id):
    # Import w funkcji: documents → importer → tasks (unikamy cyklu przy ładowaniu modułów).
    from .documents import convert
    from .models import Document

    doc = Document.objects.filter(pk=document_id).first()
    if doc is None:
        return None
    return convert(doc).status


@shared_task
def cleanup_storage():
    """Okresowe sprzątanie plików bez wpisu w bazie (po zapasie czasu, patrz library/cleanup.py)."""
    from .cleanup import cleanup_storage as run

    result = run()
    return {"deleted": len(result.deleted), "bytes": result.deleted_bytes, "orphans": len(result.orphans)}

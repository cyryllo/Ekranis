# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Manifest: co i kiedy ma grać dane urządzenie.

Format jest kontraktem z agentem (agent/ekranis_agent/scheduler.py).
Wersja to skrót treści, więc zmienia się tylko przy faktycznej zmianie.
Daty ważności trafiają do manifestu, a filtruje je agent, dzięki czemu
manifest nie zmienia się codziennie o północy.
"""

import hashlib
import json

from django.conf import settings
from django.db.models import Q

from devices.display import manifest_section
from library.models import DisplayProfile, Media

from .models import Schedule

MANIFEST_FORMAT = 1


def _iso(value):
    return value.isoformat() if value else None


def _later(a, b):
    return max(d for d in (a, b) if d) if (a or b) else None


def _earlier(a, b):
    return min(d for d in (a, b) if d) if (a or b) else None


def device_profile(device):
    """Profil ekranu; bez wybranego obowiązuje domyślny (zwykle 1080p)."""
    return device.profile or DisplayProfile.default()


def pick_rendition(media, profile):
    """Wersja zmniejszona pod profil, a bez niej (film mieści się w profilu, wersja w przygotowaniu albo błąd)
    oryginał."""
    renditions = {r.profile_id: r for r in media.renditions.all() if r.status == Media.Status.READY}
    if profile is not None and profile.pk in renditions:
        return renditions[profile.pk]
    return renditions.get(None)


def playlist_items(playlist, device, profile=None):
    profile = profile or device_profile(device)
    items = []
    for item in playlist.items.select_related("media").prefetch_related("media__renditions"):
        media = item.media
        if media.status != Media.Status.READY:
            continue
        rendition = pick_rendition(media, profile)
        if rendition is None:
            continue
        duration = item.duration
        if duration is None and media.kind == Media.Kind.IMAGE:
            duration = settings.EKRANIS_DEFAULT_IMAGE_DURATION
        items.append({
            "sha256": rendition.sha256,
            "file": rendition.rel_path,
            "size": rendition.size,
            "kind": media.kind,
            "duration": duration,
            "valid_from": _iso(_later(item.valid_from, media.valid_from)),
            "valid_to": _iso(_earlier(item.valid_to, media.valid_to)),
        })
    return items


def sources():
    result = []
    if settings.EKRANIS_NFS_ENABLED:
        result.append({"type": "nfs", "path": settings.EKRANIS_NFS_MOUNT_PATH})
    result.append({"type": "https", "url": f"{settings.EKRANIS_PUBLIC_URL}/media/"})
    return result


def build_manifest(device):
    schedules = (
        Schedule.objects.filter(enabled=True)
        .filter(Q(device=device) | Q(group_id__in=device.group_ids()))
        .select_related("playlist")
        .order_by("-priority", "id")
    )
    profile = device_profile(device)
    entries = []
    for schedule in schedules:
        items = playlist_items(schedule.playlist, device, profile)
        if not items:
            continue
        entries.append({
            "id": schedule.pk,
            "playlist": schedule.playlist.name,
            "priority": schedule.priority,
            "days": schedule.days,
            "from": schedule.start_time.strftime("%H:%M") if schedule.start_time else None,
            "to": schedule.end_time.strftime("%H:%M") if schedule.end_time else None,
            "date_from": _iso(schedule.date_from),
            "date_to": _iso(schedule.date_to),
            "items": items,
        })
    body = {
        "format": MANIFEST_FORMAT,
        "rotation": device.rotation,
        "sources": sources(),
        "schedule": entries,
    }
    display = manifest_section(device)
    if display:  # bez godzin pracy klucza nie ma, więc manifesty ekranów „całą dobę” się nie zmieniają
        body["display"] = display
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
    version = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
    return {"version": version, **body}


def files_for_device(device):
    """sha256 wszystkich plików z manifestu urządzenia (do kontroli pobierania)."""
    manifest = build_manifest(device)
    return {item["sha256"] for entry in manifest["schedule"] for item in entry["items"]}

# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Import plików do biblioteki (migracja ekranów ze starego skryptu, wgrywanie wielu plików).

Kolejność jak w mpv odtwarzającym katalog: naturalne sortowanie po nazwie
(„2.jpg” przed „10.jpg”), więc playlista po imporcie gra w tej samej kolejności co dotąd.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from django.core.files import File
from django.db import transaction
from django.db.models import Max
from django.utils.translation import gettext

from playlists.models import Playlist, PlaylistItem, Schedule

from .models import Media
from .storage import ingest_upload, kind_for_extension
from .tasks import process_media


def natural_key(name):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


@dataclass
class ImportResult:
    media: list = field(default_factory=list)      # (nazwa pliku, Media) w kolejności importu
    created: int = 0
    existing: int = 0
    skipped: list = field(default_factory=list)    # (nazwa pliku, powód)


def ingest_file(fileobj, filename, *, folder="", user=None, result=None):
    """Dodaje jeden plik (otwarty obiekt z .chunks() albo plik dyskowy). Uzupełnia `result`."""
    result = result if result is not None else ImportResult()
    ext = Path(filename).suffix.lower()
    kind = kind_for_extension(ext)
    if kind is None:
        result.skipped.append((filename, gettext("nieobsługiwany typ pliku")))
        return result
    sha, rel, size = ingest_upload(fileobj, ext)
    media = Media.objects.filter(sha256=sha).first()
    if media:
        result.existing += 1
    else:
        media = Media.objects.create(name=Path(filename).stem[:200], kind=kind, sha256=sha, rel_path=rel, size=size,
                                     original_name=filename[:255], folder=folder[:100], created_by=user)
        transaction.on_commit(lambda pk=media.pk: process_media.delay(pk))
        result.created += 1
    result.media.append((filename, media))
    return result


def import_directory(directory, *, folder="", user=None):
    directory = Path(directory)
    result = ImportResult()
    files = [p for p in directory.iterdir() if p.is_file() and not p.name.startswith(".")]
    for path in sorted(files, key=lambda p: natural_key(p.name)):
        with path.open("rb") as fh:
            ingest_file(File(fh, name=path.name), path.name, folder=folder, user=user, result=result)
    return result


def append_to_playlist(playlist, media_list):
    start = playlist.items.aggregate(m=Max("position"))["m"] or 0
    for offset, media in enumerate(media_list, start=1):
        PlaylistItem.objects.create(playlist=playlist, media=media, position=start + offset)
    playlist.save(update_fields=["updated_at"])
    return playlist


def playlist_from_media(name, media_list):
    """Nowa playlista z materiałów; nazwa zajęta → dopisuje „(2)”, „(3)”…"""
    base, candidate, n = name.strip()[:90] or "Import", name.strip()[:90] or "Import", 2
    while Playlist.objects.filter(name=candidate).exists():
        candidate = f"{base} ({n})"
        n += 1
    return append_to_playlist(Playlist.objects.create(name=candidate), media_list)


def schedule_all_day(playlist, *, group=None, device=None, priority=10):
    return Schedule.objects.create(playlist=playlist, group=group, device=device, priority=priority, days="0123456")

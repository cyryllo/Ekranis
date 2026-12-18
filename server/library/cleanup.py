# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Sprzątanie plików bez właściciela w bazie.

Usunięcie materiału kasuje tylko wpis w bazie; plik w magazynie (po sha256), miniatura, wersje filmów pod
profile i źródła prezentacji zostają na dysku. To zadanie znajduje takie pliki i kasuje je dopiero wtedy, gdy są
osierocone dłużej niż EKRANIS_ORPHAN_GRACE_HOURS (ekran mógł jeszcze pobierać plik według starego manifestu,
a plik świeżo wgrany jest w magazynie chwilę przed zapisaniem wpisu). Pierwsze wykrycie zapisujemy w OrphanFile,
więc zapas liczy się od chwili, gdy plik przestał być używany, a nie od daty jego wgrania.

Rusza tylko pliki o znanych nazwach (sha256 w magazynie i miniaturach, źródła prezentacji, pliki tymczasowe
po przerwanym wgrywaniu); wszystko inne w tych katalogach zostaje.
"""
import logging
import re
import shutil
import time
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from .documents import documents_dir
from .models import Document, Media, OrphanFile, Rendition
from .storage import REL_PATH_RE

log = logging.getLogger(__name__)

THUMB_RE = re.compile(r"^[0-9a-f]{2}/[0-9a-f]{64}\.jpg$")
TEMP_PREFIXES = (".part-", ".thumb-")  # pliki tymczasowe zapisu atomowego obok celu
INCOMING_TEMP = ("upload-", "transcode-")  # przerwane wgrywanie i zmniejszanie filmów


@dataclass
class Candidate:
    path: Path
    size: int
    kind: str  # media, thumb, document, temp


@dataclass
class CleanupResult:
    orphans: list = field(default_factory=list)  # (Candidate, od kiedy osierocony)
    deleted: list = field(default_factory=list)  # Candidate
    skipped: list = field(default_factory=list)  # powody pominięcia całych katalogów

    @property
    def deleted_bytes(self):
        return sum(c.size for c in self.deleted)

    @property
    def orphan_bytes(self):
        return sum(c.size for c, _ in self.orphans)


def _size(path: Path):
    if path.is_dir():
        return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return path.stat().st_size


def _walk(root: Path):
    """Pliki pod root jako (ścieżka względna z '/', Path); brak katalogu = nic."""
    if not root.is_dir():
        return
    for path in root.rglob("*"):
        if path.is_file():
            yield path.relative_to(root).as_posix(), path


def find_candidates(result: CleanupResult):
    """Pliki, do których nie odwołuje się żaden wpis w bazie (bez względu na wiek)."""
    found = []
    store = Path(settings.EKRANIS_MEDIA_STORE)
    media_paths = set(Media.objects.values_list("rel_path", flat=True))
    used = media_paths | set(Rendition.objects.exclude(rel_path="").values_list("rel_path", flat=True))
    if not media_paths and any(_walk(store)):
        # pusta biblioteka przy pełnym magazynie: raczej zła baza (np. nieudane odtworzenie) niż sprzątanie
        result.skipped.append(f"{store}: brak materiałów w bazie, magazyn nie jest pusty")
    else:
        for rel, path in _walk(store):
            if REL_PATH_RE.match(rel) and rel not in used:
                found.append(Candidate(path, path.stat().st_size, "media"))
            elif path.name.startswith(TEMP_PREFIXES):
                found.append(Candidate(path, path.stat().st_size, "temp"))
        thumbs = Path(settings.EKRANIS_THUMB_DIR)
        shas = set(Media.objects.values_list("sha256", flat=True))
        for rel, path in _walk(thumbs):
            if THUMB_RE.match(rel) and path.stem not in shas:
                found.append(Candidate(path, path.stat().st_size, "thumb"))
            elif path.name.startswith(TEMP_PREFIXES):
                found.append(Candidate(path, path.stat().st_size, "temp"))

    docs = documents_dir()
    if docs.is_dir():
        sources = {Path(p).name for p in Document.objects.values_list("source_path", flat=True)}
        for path in docs.iterdir():
            if path.is_file() and path.name not in sources:
                found.append(Candidate(path, path.stat().st_size, "document"))
    incoming = Path(settings.EKRANIS_INCOMING_DIR)
    if incoming.is_dir():
        for path in incoming.iterdir():
            if path.name.startswith(INCOMING_TEMP):
                found.append(Candidate(path, _size(path), "temp"))
    return found


def _remove(path: Path, roots):
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)
    parent = path.parent  # puste katalogi ab/cd po ostatnim pliku
    while parent not in roots and any(parent.is_relative_to(r) for r in roots):
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent


def cleanup_storage(grace_hours=None, dry_run=False):
    """Zapisuje nowo wykryte sieroty, kasuje te osierocone dłużej niż zapas. dry_run: nic nie zmienia."""
    grace_hours = settings.EKRANIS_ORPHAN_GRACE_HOURS if grace_hours is None else grace_hours
    now = timezone.now()
    cutoff = now - timedelta(hours=grace_hours)
    mtime_cutoff = time.time() - grace_hours * 3600
    result = CleanupResult()
    candidates = find_candidates(result)
    known = dict(OrphanFile.objects.values_list("path", "first_seen"))
    current = {str(c.path) for c in candidates}
    roots = {Path(settings.EKRANIS_MEDIA_STORE), Path(settings.EKRANIS_THUMB_DIR), documents_dir(),
             Path(settings.EKRANIS_INCOMING_DIR)}
    if not dry_run:
        # plik znowu używany (np. ten sam plik wgrany ponownie) albo już go nie ma: zapominamy
        OrphanFile.objects.exclude(path__in=current).delete()
        OrphanFile.objects.bulk_create([OrphanFile(path=p, first_seen=now) for p in current - known.keys()],
                                       ignore_conflicts=True)
    for cand in candidates:
        first_seen = known.get(str(cand.path), now)
        result.orphans.append((cand, first_seen))
        try:
            fresh = cand.path.stat().st_mtime > mtime_cutoff
        except OSError:
            continue
        if first_seen > cutoff or fresh:
            continue
        result.deleted.append(cand)
        if not dry_run:
            _remove(cand.path, roots)
    if not dry_run and result.deleted:
        OrphanFile.objects.filter(path__in=[str(c.path) for c in result.deleted]).delete()
        log.info("Sprzątanie magazynu: usunięto %d plików (%d B)", len(result.deleted), result.deleted_bytes)
    for reason in result.skipped:
        log.warning("Sprzątanie magazynu pominięte: %s", reason)
    return result

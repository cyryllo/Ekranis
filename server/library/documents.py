# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Konwersja prezentacji (PPTX/PPT/ODP/PDF) na film MP4 albo osobne slajdy-obrazy.

Kroki (worker, kolejka media):
  1. LibreOffice bez GUI: prezentacja → PDF (PDF wejściowy pomija ten krok),
  2. poppler (pdftoppm): strony PDF → PNG, dłuższy bok 1920 px,
  3a. film: ffmpeg skleja strony w MP4 H.264 1920×1080 (pion: 1080×1920), każda strona `slide_seconds`,
  3b. slajdy: każda strona jako obraz w bibliotece + playlista z czasem slajdu.
Wynik trafia do biblioteki zwykłą ścieżką (ingest_file), więc deduplikacja i przetwarzanie są te same.
"""

import logging
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.db import transaction
from django.utils import timezone
# Komunikaty błędów trafiają do bazy i panelu: w języku serwera (worker działa w języku domyślnym).
from django.utils.translation import gettext
from PIL import Image

from playlists.models import Playlist, PlaylistItem

from .importer import ImportResult, append_to_playlist, ingest_file, playlist_from_media
from .models import Document, Media

log = logging.getLogger(__name__)

DOCUMENT_EXTENSIONS = {".pptx", ".ppt", ".pps", ".ppsx", ".odp", ".pdf"}
MAX_PAGES = 300
LONG_SIDE = 1920
TIMEOUTS = {"office": 300, "pdftoppm": 300, "ffmpeg": 1800}


class ConversionError(Exception):
    pass


def documents_dir():
    return Path(settings.EKRANIS_INCOMING_DIR) / "documents"


def store_source(uploaded_file, ext):
    """Zapisuje źródło prezentacji (poza magazynem mediów; ekrany go nie dostają)."""
    target_dir = documents_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{uuid.uuid4().hex}{ext}"
    size = 0
    with open(target, "wb") as out:
        for chunk in uploaded_file.chunks():
            out.write(chunk)
            size += len(chunk)
    return target, size


def _run(cmd, step, cwd=None, env=None):
    try:
        proc = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=TIMEOUTS[step])
    except FileNotFoundError as exc:
        raise ConversionError(gettext("Brak programu %(program)s na serwerze.") % {"program": cmd[0]}) from exc
    except subprocess.TimeoutExpired as exc:
        raise ConversionError(gettext("%(step)s: przekroczony czas (%(seconds)s s).")
                              % {"step": step, "seconds": TIMEOUTS[step]}) from exc
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
        raise ConversionError((gettext("%(step)s: kod %(code)s. %(output)s")
                               % {"step": step, "code": proc.returncode, "output": " ".join(tail)}).strip())
    return proc


def to_pdf(source: Path, workdir: Path) -> Path:
    if source.suffix.lower() == ".pdf":
        return source
    profile = workdir / "lo-profile"
    env = {**os.environ, "HOME": str(workdir)}
    _run(["soffice", "--headless", "--norestore", "--nologo", "--nolockcheck", "--nodefault",
          f"-env:UserInstallation={profile.as_uri()}", "--convert-to", "pdf", "--outdir", str(workdir),
          str(source)], "office", env=env)
    pdf = workdir / f"{source.stem}.pdf"
    if not pdf.exists():
        raise ConversionError(gettext("LibreOffice nie utworzył pliku PDF (uszkodzony albo zabezpieczony plik?)."))
    return pdf


def render_pages(pdf: Path, workdir: Path) -> list:
    """Strony PDF jako PNG (dłuższy bok LONG_SIDE), w kolejności stron."""
    out_dir = workdir / "pages"
    out_dir.mkdir(exist_ok=True)
    _run(["pdftoppm", "-png", "-scale-to", str(LONG_SIDE), "-l", str(MAX_PAGES), str(pdf), str(out_dir / "p")],
         "pdftoppm")
    pages = sorted(out_dir.glob("p-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
    if not pages:
        raise ConversionError(gettext("Dokument nie ma stron do wyświetlenia."))
    return pages


def frame_size(first_page: Path):
    """Rozmiar filmu z orientacji pierwszej strony: poziomo 1920×1080, pionowo 1080×1920."""
    with Image.open(first_page) as img:
        width, height = img.size
    return (1080, 1920) if height > width else (1920, 1080)


def build_video(pages: list, seconds: int, workdir: Path) -> Path:
    width, height = frame_size(pages[0])
    listing = workdir / "pages.txt"
    lines = []
    for page in pages:
        lines += [f"file '{page.as_posix()}'", f"duration {seconds}"]
    # Bez powtarzania ostatniego pliku (obejście dla starego ffmpeg): ffmpeg 7 sam liczy czas ostatniego slajdu,
    # a powtórka wydłużała go o kilka sekund. Filtr fps=25 daje stałą liczbę klatek, -t pilnuje długości.
    listing.write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = workdir / "prezentacja.mp4"
    vf = (f"fps=25,scale={width}:{height}:force_original_aspect_ratio=decrease,"
          f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,format=yuv420p")
    _run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
          "-i", str(listing), "-vf", vf, "-t", str(len(pages) * seconds),
          "-c:v", "libx264", "-preset", "medium", "-tune", "stillimage",
          "-crf", "20", "-profile:v", "high", "-level", "4.1", "-movflags", "+faststart", "-an", str(out)], "ffmpeg")
    return out


def _ingest(path: Path, display_name: str, doc: Document, result: ImportResult):
    created_before = result.created
    with path.open("rb") as fh:
        ingest_file(File(fh, name=path.name), path.name, folder=doc.folder, user=doc.created_by, result=result)
    media = result.media[-1][1]
    if result.created > created_before:  # nowy materiał: nazwa z prezentacji zamiast pliku tymczasowego
        media.name = display_name[:200]
        media.original_name = doc.original_name[:255]
        media.save(update_fields=["name", "original_name"])
    return media


def convert(doc: Document):
    """Pełna konwersja jednego dokumentu. Błędy zapisuje w dokumencie (status FAILED).

    Dokument z wcześniejszym wynikiem to ponowna konwersja (inny czas slajdu albo film/slajdy): nowy wynik
    zastępuje stary w playlistach w tym samym miejscu, a stary znika z biblioteki, jeśli nic go już nie używa.
    Do końca konwersji ekrany grają poprzednią wersję; po błędzie wszystko zostaje po staremu.
    """
    previous = list(doc.result_media.all())
    doc.status, doc.error = Document.Status.CONVERTING, ""
    doc.save(update_fields=["status", "error"])
    workdir = Path(tempfile.mkdtemp(prefix=f"ekranis-doc-{doc.pk}-"))
    try:
        pdf = to_pdf(Path(doc.source_path), workdir)
        pages = render_pages(pdf, workdir)
        doc.pages = len(pages)
        result = ImportResult()
        if doc.mode == Document.Mode.VIDEO:
            media = [_ingest(build_video(pages, doc.slide_seconds, workdir), doc.name, doc, result)]
            durations = [None]
        else:
            # Nazwa slajdu w języku serwera (zadanie workera), tak jak komunikaty błędów.
            slide_name = gettext("%(name)s – slajd %(number)02d")
            media = [_ingest(page, slide_name % {"name": doc.name, "number": n}, doc, result)
                     for n, page in enumerate(pages, 1)]
            durations = [doc.slide_seconds] * len(media)
        with transaction.atomic():
            doc.result_media.set(media)
            if previous:
                touched = replace_in_playlists(previous, media, durations)
                if not touched and doc.mode == Document.Mode.SLIDES:
                    doc.playlist_name = ""  # slajdy bez playlisty byłyby luźnymi obrazami: nowa playlista
                    doc.playlist = _playlist_for(doc, media, durations)
                remove_unused(previous, keep=media)
            else:
                doc.playlist = _playlist_for(doc, media, durations)
        doc.status, doc.finished_at = Document.Status.READY, timezone.now()
        doc.save(update_fields=["status", "pages", "playlist", "playlist_name", "finished_at"])
        log.info("Prezentacja %s: stron %d, wynik %s", doc, len(pages), doc.mode)
    except (ConversionError, OSError) as exc:
        log.warning("Konwersja prezentacji %s nieudana: %s", doc, exc)
        doc.status, doc.error, doc.finished_at = Document.Status.FAILED, str(exc)[:2000], timezone.now()
        doc.save(update_fields=["status", "error", "pages", "finished_at"])
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    return doc


def _playlist_for(doc, media, durations):
    """Slajdy zawsze dostają playlistę; film tylko gdy podano nazwę playlisty przy wgrywaniu."""
    name = doc.playlist_name.strip()
    if not name and doc.mode == Document.Mode.VIDEO:
        return None
    existing = Playlist.objects.filter(name=name).first() if name else None
    playlist = append_to_playlist(existing, media) if existing else playlist_from_media(name or doc.name, media)
    # Czas slajdu na pozycjach dodanych właśnie z tej prezentacji.
    added = PlaylistItem.objects.filter(playlist=playlist).order_by("-position")[:len(media)]
    for item, duration in zip(reversed(list(added)), durations):
        if duration and item.media.kind == Media.Kind.IMAGE:
            item.duration = duration
            item.save(update_fields=["duration"])
    return playlist


def replace_in_playlists(old, new, durations):
    """Podmienia stary wynik konwersji na nowy we wszystkich playlistach; zwraca liczbę zmienionych playlist.

    Ciąg kolejnych pozycji ze starego wyniku (cały film albo blok slajdów) zastępuje cały nowy wynik, z datami
    ważności pierwszej pozycji ciągu. Gdy w playliście są tylko wybrane slajdy, a wynik dalej jest slajdami,
    slajd N zastępuje nowy slajd N (bez dokładania pozostałych).
    """
    index = {m.pk: i for i, m in enumerate(old)}
    slide_to_slide = all(m.kind == Media.Kind.IMAGE for m in old + list(new))
    count = 0
    for playlist in Playlist.objects.filter(items__media__in=old).distinct():
        items = list(playlist.items.order_by("position", "id"))
        ordered, i = [], 0
        while i < len(items):
            if items[i].media_id not in index:
                ordered.append(items[i])
                i += 1
                continue
            run = []
            while i < len(items) and items[i].media_id in index:
                run.append(items[i])
                i += 1
            if slide_to_slide and {it.media_id for it in run} != set(index):
                pairs = [(new[index[it.media_id]], durations[index[it.media_id]])
                         for it in run if index[it.media_id] < len(new)]
            else:
                pairs = list(zip(new, durations))
            first = run[0]
            ordered += [PlaylistItem(playlist=playlist, media=m, duration=d, valid_from=first.valid_from,
                                     valid_to=first.valid_to) for m, d in pairs]
            PlaylistItem.objects.filter(pk__in=[it.pk for it in run]).delete()
        for position, item in enumerate(ordered, start=1):
            if item.pk is None or item.position != position:
                item.position = position
                item.save()
        playlist.save(update_fields=["updated_at"])
        count += 1
    return count


def remove_unused(old, keep):
    """Usuwa z biblioteki stary wynik, którego nie używa już żadna playlista ani inna prezentacja."""
    keep_ids = {m.pk for m in keep}
    for media in old:
        if media.pk in keep_ids or PlaylistItem.objects.filter(media=media).exists():
            continue
        if media.source_documents.exists():
            continue
        log.info("Ponowna konwersja: usuwam nieużywany poprzedni wynik %s", media)
        media.delete()


def delete_source(doc: Document):
    try:
        Path(doc.source_path).unlink(missing_ok=True)
    except OSError:
        log.warning("Nie udało się usunąć źródła prezentacji %s", doc.source_path)

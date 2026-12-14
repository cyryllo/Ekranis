# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Zmniejszanie filmów pod profil wyświetlania (ffmpeg w workerze, kolejka media).

Film większy niż profil (dłuższy bok ponad dłuższy bok profilu albo krótszy ponad krótszy) dostaje wersję
(`Rendition`) zmieszczoną w profilu z zachowaniem proporcji i orientacji. Film, który się mieści, ekran dostaje
w oryginale, bez kopii. Wynik trafia do magazynu po sha256, jak każdy plik dla ekranów.
"""

import json
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.files import File
# Błąd wersji widać w panelu (strona materiału): w języku serwera, bo worker działa w języku domyślnym.
from django.utils.translation import gettext

from .models import DisplayProfile, Media, Rendition
from .storage import abs_path, ingest_upload

log = logging.getLogger(__name__)

MIN_TIMEOUT = 1800        # s; dłuższy film dostaje więcej (TIMEOUT_PER_SECOND × czas trwania)
TIMEOUT_PER_SECOND = 20

ENCODERS = {
    DisplayProfile.Codec.H264: ["-c:v", "libx264", "-preset", "medium", "-crf", "21", "-profile:v", "high"],
    DisplayProfile.Codec.HEVC: ["-c:v", "libx265", "-preset", "medium", "-crf", "24", "-tag:v", "hvc1",
                                "-x265-params", "log-level=error"],
}


class TranscodeError(Exception):
    pass


def _rotation(stream):
    """Obrót zapisany w filmie (telefony): macierz w side_data albo stary znacznik `rotate`."""
    for side in stream.get("side_data_list") or []:
        if "rotation" in side:
            return int(float(side["rotation"]))
    try:
        return int(float((stream.get("tags") or {}).get("rotate", 0)))
    except ValueError:
        return 0


def probe(path):
    """Czas trwania i rozdzielczość (tak, jak film widać po obrocie) przez ffprobe. Bez ffprobe: pusty słownik."""
    if not shutil.which("ffprobe"):
        return {}
    cmd = ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
    out = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
                         check=True).stdout
    data = json.loads(out or "{}")
    info = {}
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if video:
        info["width"], info["height"] = video.get("width"), video.get("height")
        if abs(_rotation(video)) % 180 == 90:  # ffmpeg obraca przy dekodowaniu, więc liczy się rozmiar po obrocie
            info["width"], info["height"] = info["height"], info["width"]
    try:
        info["duration"] = float(data.get("format", {}).get("duration"))
    except (TypeError, ValueError):
        pass
    return info


def needs_rendition(media, profile) -> bool:
    if media.kind != Media.Kind.VIDEO or not media.width or not media.height:
        return False
    long_side, short_side = max(media.width, media.height), min(media.width, media.height)
    return long_side > profile.long_side or short_side > profile.short_side


def target_size(width, height, profile):
    """Rozmiar zmieszczony w profilu w orientacji filmu, z zachowaniem proporcji, parzysty (wymóg yuv420p)."""
    box_w, box_h = (profile.long_side, profile.short_side) if width >= height else (profile.short_side, profile.long_side)
    scale = min(box_w / width, box_h / height, 1.0)
    even = lambda v: max(2, int(v * scale) // 2 * 2)  # noqa: E731
    return even(width), even(height)


def ffmpeg_command(source, target, size, profile):
    width, height = size
    return [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
        "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn",
        "-vf", f"scale={width}:{height}:flags=lanczos,format=yuv420p",
        *ENCODERS[profile.video_codec],
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(target),
    ]


def encode(media, profile, workdir: Path) -> Path:
    if not shutil.which("ffmpeg"):
        raise TranscodeError(gettext("Brak programu %(program)s na serwerze.") % {"program": "ffmpeg"})
    out = workdir / "wersja.mp4"
    size = target_size(media.width, media.height, profile)
    timeout = max(MIN_TIMEOUT, int((media.duration or 0) * TIMEOUT_PER_SECOND))
    try:
        proc = subprocess.run(ffmpeg_command(abs_path(media.rel_path), out, size, profile), stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise TranscodeError(gettext("%(step)s: przekroczony czas (%(seconds)s s).")
                             % {"step": "ffmpeg", "seconds": timeout}) from exc
    if proc.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        tail = " ".join((proc.stderr or "").strip().splitlines()[-3:])
        raise TranscodeError((gettext("%(step)s: kod %(code)s. %(output)s")
                              % {"step": "ffmpeg", "code": proc.returncode, "output": tail}).strip())
    return out


def make_rendition(media, profile):
    """Przygotowuje wersję filmu pod profil (albo jej nie potrzeba). Zwraca Rendition albo None.

    Błąd zapisuje w wersji (stan „Błąd”); ekran z tym profilem gra wtedy oryginał.
    """
    if not needs_rendition(media, profile):
        Rendition.objects.filter(media=media, profile=profile).delete()  # np. profil zmieniony na większy
        return None
    rendition, _ = Rendition.objects.update_or_create(
        media=media, profile=profile,
        defaults={"status": Media.Status.PROCESSING, "error": "", "sha256": "", "rel_path": "", "size": 0},
    )
    incoming = Path(settings.EKRANIS_INCOMING_DIR)
    incoming.mkdir(parents=True, exist_ok=True)
    workdir = Path(tempfile.mkdtemp(dir=incoming, prefix=f"transcode-{media.pk}-{profile.pk}-"))
    try:
        out = encode(media, profile, workdir)
        info = probe(out)
        with out.open("rb") as fh:
            sha, rel, size = ingest_upload(File(fh, name=out.name), ".mp4")
        rendition.sha256, rendition.rel_path, rendition.size = sha, rel, size
        rendition.duration = info.get("duration") or media.duration
        rendition.width, rendition.height = info.get("width"), info.get("height")
        rendition.status = Media.Status.READY
        log.info("Film %s zmniejszony pod profil %s: %sx%s, %d B", media, profile, rendition.width,
                 rendition.height, size)
    except (TranscodeError, OSError, subprocess.SubprocessError, ValueError) as exc:
        log.warning("Film %s pod profil %s: %s", media, profile, exc)
        rendition.status, rendition.error = Media.Status.FAILED, str(exc)[:2000]
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    # update zamiast save: profil albo materiał mógł zostać usunięty w trakcie (wtedy nic się nie zapisuje)
    fields = ("sha256", "rel_path", "size", "duration", "width", "height", "status", "error")
    Rendition.objects.filter(pk=rendition.pk).update(**{f: getattr(rendition, f) for f in fields})
    return rendition


def missing_for_profile(profile):
    """Gotowe filmy, które potrzebują wersji pod profil, a jej nie mają (bez tych z błędem)."""
    done = set(Rendition.objects.filter(profile=profile).values_list("media_id", flat=True))
    videos = Media.objects.filter(kind=Media.Kind.VIDEO, status=Media.Status.READY).exclude(pk__in=done)
    return [m for m in videos if needs_rendition(m, profile)]

# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Miniatury do panelu: JPEG z dłuższym bokiem THUMB_SIZE px, nazwane po sha256 pliku.

Obraz: pomniejszenie przez Pillow (pierwsza klatka GIF-a, obrót z EXIF).
Wideo: kadr z ok. 10% długości (najwyżej 3 s od początku) przez ffmpeg.
Miniatury leżą poza magazynem mediów (ekrany ich nie dostają) i można je w każdej chwili odtworzyć.
"""

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from PIL import Image, ImageOps, UnidentifiedImageError

from .storage import abs_path

log = logging.getLogger(__name__)

THUMB_SIZE = 480


def thumb_path(media) -> Path:
    return Path(settings.EKRANIS_THUMB_DIR) / media.sha256[:2] / f"{media.sha256}.jpg"


def has_thumb(media) -> bool:
    return thumb_path(media).exists()


def _image_thumb(source, target):
    with Image.open(source) as img:
        img = ImageOps.exif_transpose(img)
        img.thumbnail((THUMB_SIZE, THUMB_SIZE))
        img.convert("RGB").save(target, "JPEG", quality=82, optimize=True)


def _video_thumb(source, target, duration):
    if not shutil.which("ffmpeg"):
        raise OSError("brak ffmpeg")
    seek = min(3.0, duration * 0.1) if duration else 1.0
    for position in (seek, 0.0):  # bardzo krótki film: kadr z samego początku
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{position:.2f}",
               "-i", str(source), "-frames:v", "1",
               "-vf", f"scale='min({THUMB_SIZE},iw)':'min({THUMB_SIZE},ih)':force_original_aspect_ratio=decrease",
               "-q:v", "4", str(target)]
        subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        if Path(target).exists() and Path(target).stat().st_size > 0:
            return
    raise OSError("ffmpeg nie zapisał kadru")


def make_thumbnail(media) -> bool:
    """Tworzy (lub odtwarza) miniaturę. Zwraca True, gdy się udało; błąd tylko loguje."""
    source = abs_path(media.rel_path)
    target = thumb_path(media)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".thumb-", suffix=".jpg")
    os.close(fd)
    try:
        if media.kind == "image":
            _image_thumb(source, tmp)
        else:
            os.unlink(tmp)  # ffmpeg nie nadpisze pustego pliku tymczasowego na wszystkich wersjach
            _video_thumb(source, tmp, media.duration)
        os.chmod(tmp, 0o644)
        os.replace(tmp, target)
        return True
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError, subprocess.SubprocessError) as exc:
        log.warning("Miniatura %s (%s) nieudana: %s", media, media.rel_path, exc)
        return False
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

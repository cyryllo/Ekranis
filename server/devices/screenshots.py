# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Zrzuty ekranu z urządzeń: kontrola, zmniejszenie do JPEG, pomiar jasności."""

import io
import os
import tempfile
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext as _
from PIL import Image, ImageStat, UnidentifiedImageError

MAX_SIDE = 960


class ScreenshotError(Exception):
    pass


def path_for(device):
    return Path(settings.EKRANIS_SCREENSHOT_DIR) / f"{device.pk}.jpg"


def save_screenshot(device, data: bytes):
    """Sprawdza i zapisuje zrzut. Zwraca średnią jasność (0–255)."""
    if not data:
        raise ScreenshotError(_("Pusty plik."))
    if len(data) > settings.EKRANIS_SCREENSHOT_MAX_BYTES:
        raise ScreenshotError(_("Plik za duży."))
    if not (data.startswith(b"\xff\xd8\xff") or data.startswith(b"\x89PNG\r\n\x1a\n")):
        raise ScreenshotError(_("To nie jest JPEG ani PNG."))
    try:
        with Image.open(io.BytesIO(data)) as img:
            if img.width * img.height > 40_000_000:
                raise ScreenshotError(_("Za duża rozdzielczość."))
            img = img.convert("RGB")
            img.thumbnail((MAX_SIDE, MAX_SIDE))
            brightness = ImageStat.Stat(img.convert("L")).mean[0]
            out = io.BytesIO()
            img.save(out, "JPEG", quality=80)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ScreenshotError(_("Nie da się odczytać obrazu.")) from exc

    target = path_for(device)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".shot-")
    with os.fdopen(fd, "wb") as fh:
        fh.write(out.getvalue())
    os.replace(tmp, target)

    device.screenshot_at = timezone.now()
    device.screenshot_brightness = round(brightness, 1)
    device.save(update_fields=["screenshot_at", "screenshot_brightness"])
    return brightness

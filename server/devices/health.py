# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Ocena stanu ekranu na podstawie statusu i ostatniego raportu agenta.

Poziomy jak w projekcie: ok, info, warn, bad, off. Zawsze z etykietą słowną,
żeby stan nie był przekazywany samym kolorem. `kind` to stały klucz problemu,
po którym silnik alertów rozpoznaje, że to wciąż ten sam problem. Etykiety i opisy są w bieżącym języku
(w panelu: osoby oglądającej; w silniku alertów: domyślnym języku serwera, bo tak trafiają do bazy i maili).
"""

from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext as _

from library.models import Rendition
from library.storage import IMAGE_EXTENSIONS

from .models import Device

# Zrzut starszy niż to nie świadczy o obecnym stanie ekranu (agent robi go co 15 min).
SCREENSHOT_FRESH = timedelta(minutes=40)


@dataclass
class Health:
    level: str
    label: str
    detail: str = ""
    kind: str = "ok"

    @property
    def is_problem(self):
        return self.level in ("warn", "bad")


def device_health(device, now=None):
    """Stan ekranu w chwili `now` (domyślnie teraz)."""
    now = now or timezone.now()
    if device.status == Device.Status.PENDING:
        return Health("off", _("Oczekuje"), _("czeka na akceptację"), "pending")
    if device.status == Device.Status.BLOCKED:
        return Health("off", _("Zablokowane"), "", "blocked")
    if not device.online_at(now):
        if device.last_seen:
            since = timezone.localtime(device.last_seen)
            return Health("bad", _("Offline"), _("brak raportu od %(since)s") % {"since": f"{since:%d.%m %H:%M}"},
                          "offline")
        return Health("bad", _("Offline"), _("jeszcze się nie zgłosiło"), "offline")

    status = device.last_status or {}
    display = status.get("display") or {}
    if display.get("state") == "off":
        # Wygaszony celowo (godziny pracy albo ręcznie): to nie awaria, więc bez alertów.
        reason = _("wygaszony ręcznie") if display.get("reason") == "manual" else _("poza godzinami pracy")
        return Health("off", _("Wygaszony"), reason, "display_off")
    playback = status.get("playback") or {}
    system = status.get("system") or {}
    sync = status.get("sync") or {}

    if playback.get("state") == "unavailable":
        return Health("bad", _("Odtwarzacz nie działa"), playback.get("error", ""), "player")
    # Przy obrazie mpv podaje pozycję 0.0, więc ten sam obraz w kolejnym obiegu playlisty wyglądał jak „stoi”
    # (agenty do 0.9.3 zgłaszały wtedy position_advancing=False). Zamrożenie oceniamy tylko dla filmów.
    playing_image = Path(playback.get("file") or "").suffix.lower() in IMAGE_EXTENSIONS
    if playback.get("state") == "playing" and playback.get("position_advancing") is False and not playing_image:
        return Health("bad", _("Obraz zamrożony"), _("czas odtwarzania stoi"), "frozen")
    if (playback.get("state") == "playing" and device.screenshot_at and device.screenshot_brightness is not None
            and now - device.screenshot_at < SCREENSHOT_FRESH
            and device.screenshot_brightness < settings.EKRANIS_BLACK_THRESHOLD):
        shot = timezone.localtime(device.screenshot_at)
        return Health("warn", _("Czarny obraz"), _("zrzut z %(time)s jest prawie czarny") % {"time": f"{shot:%H:%M}"},
                      "black")
    hdmi = system.get("hdmi") or {}
    if hdmi and not any(v == "connected" for v in hdmi.values()):
        return Health("warn", _("HDMI odłączone"), _("brak podłączonego telewizora"), "hdmi")
    throttled = system.get("throttled") or {}
    if throttled.get("undervoltage_now"):
        return Health("warn", _("Niedobór napięcia"), _("sprawdź zasilacz"), "power")
    temp = system.get("temp_c")
    if isinstance(temp, (int, float)) and temp >= 80:
        return Health("warn", _("Wysoka temperatura"), f"{temp:.0f} °C", "temp")
    disk = system.get("disk_free_pct")
    if isinstance(disk, (int, float)) and disk < 10:
        return Health("warn", _("Mało miejsca"), _("wolne %(percent)s%%") % {"percent": f"{disk:.0f}"}, "disk")
    if sync and sync.get("complete") is False:
        missing = _("brakuje plików: %(missing)s") % {"missing": sync.get("missing", "?")}
        return Health("info", _("Synchronizacja"), missing, "sync")
    if status.get("pending_version") and status.get("pending_version") != status.get("manifest_version"):
        return Health("info", _("Synchronizacja"), _("pobiera nową playlistę"), "sync")
    return Health("ok", _("OK"))


def media_names():
    """sha256 pliku → nazwa materiału (do opisu „co gra teraz”)."""
    return dict(Rendition.objects.values_list("sha256", "media__name"))


def now_playing(device, names=None):
    """Krótki opis: „Dzienna · Plakat jesień”, albo pusty napis."""
    status = device.last_status or {}
    playing = status.get("playing") or {}
    playback = status.get("playback") or {}
    playlist = playing.get("playlist") or ""
    item = ""
    filename = playback.get("file") or ""
    if filename:
        sha = filename.split(".", 1)[0]
        item = (names or {}).get(sha, "")
    return " · ".join(part for part in (playlist, item) if part)

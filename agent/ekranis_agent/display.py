# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Godziny pracy ekranu: włączanie i wygaszanie obrazu według okien z manifestu.

Decyzja jest lokalna (działa bez sieci): obraz włączony, gdy manifest nie ma sekcji „display”
albo gdy trwa któreś z jej okien. Ręczne „Wygaś / Włącz teraz” z panelu obowiązuje do najbliższej
zmiany według godzin pracy (np. „Włącz teraz” w nocy działa do rana, potem znów rządzi harmonogram).

Samo wygaszanie robi skrypt pomocniczy uruchamiany przez sudo (install/display-power.sh):
zatrzymuje odtwarzacz i usypia wyjście obrazu (HDMI-CEC, gdy telewizor to obsługuje, albo DPMS
przez /sys/class/graphics/fb*/blank).
"""

import logging
import subprocess
import time
from datetime import datetime

from .i18n import _
from .scheduler import entry_active

log = logging.getLogger(__name__)


def scheduled_on(manifest, now: datetime) -> bool:
    windows = ((manifest or {}).get("display") or {}).get("windows") or []
    return not windows or any(entry_active(w, now) for w in windows)


class Display:
    RETRY_SECONDS = 60

    def __init__(self, cfg, state_store):
        helper = cfg.get("display_helper")
        self.helper = list(helper) if isinstance(helper, (list, tuple)) else ([helper] if helper else [])
        self.sudo = ["sudo", "-n"] if cfg.get("display_sudo", True) else []
        self.enabled = bool(cfg.get("display_control", True)) and bool(self.helper)
        self.store = state_store           # (load, save) na plik w katalogu danych
        saved = self.store[0]() or {}
        self.state = saved.get("state")    # "on" / "off" / None (nieznany po pierwszym starcie)
        self.reason = saved.get("reason", "schedule")
        self.since = saved.get("since")
        self.override = saved.get("override")  # {"state": "on"/"off", "scheduled": True/False}
        self.error = None
        self._next_try = 0.0

    def _save(self):
        self.store[1]({"state": self.state, "reason": self.reason, "since": self.since, "override": self.override})

    def desired(self, manifest, now):
        """(stan, powód): ręczne ustawienie ma pierwszeństwo, dopóki harmonogram się nie zmieni."""
        planned = scheduled_on(manifest, now)
        if self.override and self.override.get("scheduled") == planned:
            return self.override["state"], "manual"
        if self.override:  # harmonogram się zmienił: ręczne ustawienie wygasa
            self.override = None
            self._save()
        return ("on" if planned else "off"), "schedule"

    def set_override(self, state, manifest, now):
        self.override = {"state": state, "scheduled": scheduled_on(manifest, now)}
        self._next_try = 0.0
        self._save()

    def update(self, manifest, now):
        """Doprowadza ekran do stanu z harmonogramu. Zwraca True, gdy obraz ma być włączony."""
        target, reason = self.desired(manifest, now)
        if not self.enabled:
            return True
        # Pierwszy start z nieznanym stanem: włączony obraz to stan normalny, nie ruszamy go.
        current = self.state or "on"
        if target == current:
            if self.state is None or self.reason != reason:
                self.state, self.reason = current, reason
                self.since = self.since or time.time()
                self._save()
            return target == "on"
        if time.monotonic() < self._next_try:
            return current == "on"
        try:
            subprocess.run(self.sudo + self.helper + [target], check=True, timeout=90, capture_output=True, text=True)
        except (subprocess.SubprocessError, OSError) as exc:
            detail = getattr(exc, "stderr", "") or str(exc)
            self.error = f"{target}: {detail.strip()[:200]}"
            self._next_try = time.monotonic() + self.RETRY_SECONDS
            log.warning(_("Nie udało się włączyć ekranu: %s") if target == "on"
                        else _("Nie udało się wygasić ekranu: %s"), self.error)
            return current == "on"
        self.error = None
        self.state, self.reason, self.since = target, reason, time.time()
        self._save()
        log.info(_("Ekran %s (%s)"), _("włączony") if target == "on" else _("wygaszony"),
                 _("ręcznie") if reason == "manual" else _("godziny pracy"))
        return target == "on"

    def report(self):
        return {"state": self.state or "on", "reason": self.reason, "since": self.since,
                "control": self.enabled, "error": self.error}

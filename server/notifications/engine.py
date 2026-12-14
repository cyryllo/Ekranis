# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Silnik alertów: co minutę ocenia ekrany, otwiera i zamyka alerty, wysyła maile.

Zasady:
- alert = jeden problem jednego ekranu, od pojawienia się do zniknięcia;
- mail o problemie idzie raz, gdy problem trwa dłużej niż jego opóźnienie
  (ALERT_DELAYS); krótkie zakłócenia nie generują maili;
- mail „wróciło” idzie tylko dla problemów, o których był mail;
- w ciszy nocnej wysyłane są tylko alerty krytyczne, pozostałe czekają do rana
  (jeśli nadal trwają);
- wyciszone urządzenie nie generuje maili (alerty nadal widać w panelu);
- wszystko z jednego przebiegu idzie w jednym mailu, żeby nie zalać skrzynki.
"""

import logging

from django.conf import settings
from django.utils import timezone

from devices.health import device_health
from devices.models import Device, Event

from .mail import panel_url, send_mail
from .models import ALERT_KINDS, DeviceAlert, MailSettings

log = logging.getLogger(__name__)


def update_alerts(now=None):
    """Synchronizuje tabelę alertów ze stanem ekranów. Zwraca (otwarte, zamknięte)."""
    now = now or timezone.now()
    open_alerts = {(a.device_id, a.kind): a for a in DeviceAlert.objects.filter(resolved_at=None)}
    seen = set()
    opened = 0
    for device in Device.objects.filter(status=Device.Status.ACTIVE):
        health = device_health(device, now)
        if health.kind not in ALERT_KINDS:
            continue
        key = (device.pk, health.kind)
        seen.add(key)
        alert = open_alerts.get(key)
        if alert:
            alert.level, alert.label, alert.detail = health.level, health.label, health.detail[:255]
            alert.last_seen_at = now
            alert.save(update_fields=["level", "label", "detail", "last_seen_at"])
        else:
            DeviceAlert.objects.create(device=device, kind=health.kind, level=health.level, label=health.label,
                                       detail=health.detail[:255], opened_at=now, last_seen_at=now)
            opened += 1
    closed = 0
    for key, alert in open_alerts.items():
        if key not in seen:
            alert.resolved_at = now
            alert.save(update_fields=["resolved_at"])
            closed += 1
    return opened, closed


def _group_names(device):
    names = ", ".join(str(g) for g in device.groups.all())
    return f" ({names})" if names else ""


def _minutes(delta):
    minutes = int(delta.total_seconds() // 60)
    if minutes < 60:
        return f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if minutes else f"{hours} h"


def compose(new_alerts, resolved_alerts):
    parts = []
    if new_alerts:
        parts.append(f"{len(new_alerts)} nowy problem" if len(new_alerts) == 1 else f"nowe problemy: {len(new_alerts)}")
    if resolved_alerts:
        parts.append(f"rozwiązane: {len(resolved_alerts)}")
    if len(new_alerts) == 1 and not resolved_alerts:
        a = new_alerts[0]
        subject = f"[{settings.EKRANIS_PRODUCT_NAME}] {a.label}: {a.device.name}"
    elif len(resolved_alerts) == 1 and not new_alerts:
        a = resolved_alerts[0]
        subject = f"[{settings.EKRANIS_PRODUCT_NAME}] Wróciło: {a.device.name} ({a.label})"
    else:
        subject = f"[{settings.EKRANIS_PRODUCT_NAME}] " + ", ".join(parts).capitalize()

    lines = []
    if new_alerts:
        lines.append("NOWE PROBLEMY")
        for a in new_alerts:
            weight = "krytyczny" if a.level == "bad" else "ostrzeżenie" if a.level == "warn" else "informacja"
            since = timezone.localtime(a.opened_at)
            lines.append(f"- {a.device.name}{_group_names(a.device)}: {a.label} [{weight}]")
            if a.detail:
                lines.append(f"  {a.detail}")
            lines.append(f"  od {since:%d.%m %H:%M} · {panel_url(f'/panel/urzadzenia/{a.device_id}/')}")
        lines.append("")
    if resolved_alerts:
        lines.append("ROZWIĄZANE")
        for a in resolved_alerts:
            lines.append(f"- {a.device.name}: {a.label} (trwało {_minutes(a.duration)})")
        lines.append("")
    lines.append(f"Wszystkie alerty: {panel_url('/panel/alerty/')}")
    lines.append(f"Wiadomość wysłana automatycznie przez serwer {settings.EKRANIS_PRODUCT_NAME}.")
    return subject, "\n".join(lines) + "\n"


def due_notifications(cfg, now):
    local = timezone.localtime(now)
    quiet = cfg.is_quiet(local.time())
    new_alerts = []
    for alert in DeviceAlert.objects.filter(resolved_at=None, notified_at=None).select_related("device"):
        if now - alert.opened_at < alert.delay or alert.device.muted_at(now):
            continue
        if quiet and alert.level != "bad":
            continue
        new_alerts.append(alert)
    resolved_alerts = list(
        DeviceAlert.objects.filter(resolved_at__isnull=False, notified_at__isnull=False, resolved_notified_at=None)
        .select_related("device")
    )
    return new_alerts, resolved_alerts


def notify(now=None):
    """Wysyła zaległe maile. Zwraca liczbę wysłanych wiadomości (0 albo 1)."""
    now = now or timezone.now()
    cfg = MailSettings.load()
    if not cfg.enabled or not cfg.recipient_list():
        return 0
    new_alerts, resolved_alerts = due_notifications(cfg, now)
    if not new_alerts and not resolved_alerts:
        return 0
    subject, body = compose(new_alerts, resolved_alerts)
    try:
        send_mail(cfg.recipient_list(), subject, body, cfg=cfg)
    except Exception as exc:  # noqa: BLE001 - każdy błąd SMTP (sieć, logowanie, adres) ma trafić do panelu
        message = str(exc)[:500]
        if message != cfg.last_error:
            Event.objects.create(device=None, kind="mail_error", message=f"Nie wysłano alertu e-mail: {message}")
        MailSettings.objects.filter(pk=cfg.pk).update(last_error=message, last_error_at=now)
        log.warning("Wysyłka alertu nie powiodła się: %s", message)
        return 0
    DeviceAlert.objects.filter(pk__in=[a.pk for a in new_alerts]).update(notified_at=now)
    DeviceAlert.objects.filter(pk__in=[a.pk for a in resolved_alerts]).update(resolved_notified_at=now)
    if cfg.last_error:
        MailSettings.objects.filter(pk=cfg.pk).update(last_error="", last_error_at=None)
    return 1


def run(now=None):
    now = now or timezone.now()
    opened, closed = update_alerts(now)
    sent = notify(now)
    return {"opened": opened, "closed": closed, "mails": sent}

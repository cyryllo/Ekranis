# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy

from .models import Command, Device, EnrollmentToken, Event, Heartbeat, hash_token
from .nfs import sync_nfs_exports

log = logging.getLogger(__name__)


class EnrollmentError(Exception):
    pass


def log_event(device, kind, message="", **params):
    """Zdarzenie w historii ekranu. Treść zapisuje się w języku serwera (EKRANIS_LANGUAGE), niezależnie od języka
    osoby, która je wywołała: message to tekst z gettext_lazy, wstawki w params (%(nazwa)s)."""
    with translation.override(settings.LANGUAGE_CODE):
        text = str(message) % params if params else str(message)
    Event.objects.create(device=device, kind=kind, message=text)


def _schedule_exports_sync():
    transaction.on_commit(sync_nfs_exports)


@transaction.atomic
def enroll_device(*, token, serial, mac="", hostname="", ip=None, model="", os_version="", agent_version=""):
    """Rejestruje urządzenie tokenem jednorazowym. Zwraca (device, jawny_sekret)."""
    enrollment = (
        # of=("self",): PostgreSQL nie blokuje strony LEFT JOIN (grupa jest opcjonalna).
        EnrollmentToken.objects.select_for_update(of=("self",))
        .filter(token_hash=hash_token(token))
        .select_related("group")
        .first()
    )
    if enrollment is None or not enrollment.is_valid():
        raise EnrollmentError("Nieprawidłowy, wykorzystany lub wygasły token.")

    device = Device.objects.select_for_update().filter(serial=serial).first()
    if device is not None and device.status == Device.Status.BLOCKED:
        raise EnrollmentError("To urządzenie jest zablokowane.")

    created = device is None
    if created:
        device = Device(serial=serial, name=enrollment.suggested_name or hostname or serial,
                        rotation=enrollment.rotation)

    device.mac = mac or device.mac
    device.hostname = hostname or device.hostname
    device.model = model or device.model
    device.os_version = os_version or device.os_version
    device.agent_version = agent_version or device.agent_version
    if ip:
        device.last_ip = ip
    secret = device.issue_token()
    if settings.EKRANIS_AUTO_APPROVE and device.status == Device.Status.PENDING:
        device.status = Device.Status.ACTIVE
        device.approved_at = timezone.now()
    device.save()

    if enrollment.group_id:
        device.groups.add(enrollment.group)

    enrollment.used_at = timezone.now()
    enrollment.device = device
    enrollment.save(update_fields=["used_at", "device"])

    log_event(device, "enrolled", gettext_lazy("Nowe urządzenie") if created
              else gettext_lazy("Ponowna rejestracja (nowy sekret)"))
    if device.status == Device.Status.ACTIVE:
        _schedule_exports_sync()
    return device, secret


@transaction.atomic
def approve_devices(devices):
    count = 0
    for device in devices:
        if device.status == Device.Status.ACTIVE:
            continue
        device.status = Device.Status.ACTIVE
        device.approved_at = timezone.now()
        if not device.token_hash:
            # Zablokowane urządzenie straciło sekret; musi przejść dodawanie od nowa.
            device.status = Device.Status.PENDING
            device.save(update_fields=["status", "approved_at"])
            continue
        device.save(update_fields=["status", "approved_at"])
        log_event(device, "approved", gettext_lazy("Zaakceptowano w panelu"))
        count += 1
    _schedule_exports_sync()
    return count


@transaction.atomic
def block_devices(devices):
    count = 0
    for device in devices:
        device.status = Device.Status.BLOCKED
        device.token_hash = None
        device.save(update_fields=["status", "token_hash"])
        log_event(device, "blocked", gettext_lazy("Zablokowano w panelu; sekret unieważniony"))
        count += 1
    _schedule_exports_sync()
    return count


@transaction.atomic
def remove_devices(devices):
    """Usuwa urządzenia z bazy razem z ich wpisami harmonogramu, godzinami pracy, zdarzeniami i poleceniami.

    Klucz przestaje działać od razu (nie ma już rekordu), NFS traci ich adresy, zrzut ekranu znika z dysku.
    Ślad zostaje tylko w dzienniku zmian panelu (zapisuje go wołający).
    """
    from .screenshots import path_for

    names = []
    for device in devices:
        shot = path_for(device)
        transaction.on_commit(lambda shot=shot: shot.unlink(missing_ok=True))
        names.append(device.name)
        device.delete()
    _schedule_exports_sync()
    return names


def retire_pending(device):
    """Niewykonane jeszcze polecenie „Wycofaj ekran” (czeka na urządzenie) albo None."""
    return device.commands.filter(kind=Command.Kind.RETIRE,
                                  state__in=[Command.State.QUEUED, Command.State.SENT]).first()


def queue_command(devices, kind, user=None, args=None):
    created = [
        Command.objects.create(device=device, kind=kind, args=args or {}, created_by=user)
        for device in devices
    ]
    return len(created)


HEARTBEAT_FIELDS = ("agent_version",)


@transaction.atomic
def record_heartbeat(device, data, remote_ip=None):
    """Zapisuje raport i zwraca polecenia do wykonania (oznaczone jako wysłane)."""
    now = timezone.now()
    ip_changed = bool(remote_ip) and remote_ip != device.last_ip

    device.last_seen = now
    if remote_ip:
        device.last_ip = remote_ip
    device.agent_version = str(data.get("agent_version") or device.agent_version)[:32]
    device.manifest_version_reported = str(data.get("manifest_version") or "")[:64]
    device.last_status = data
    device.save(update_fields=["last_seen", "last_ip", "agent_version", "manifest_version_reported", "last_status"])
    Heartbeat.objects.create(device=device, data=data)

    if ip_changed:
        log_event(device, "ip_changed", gettext_lazy("Nowy adres IP: %(ip)s"), ip=remote_ip)
        if device.status == Device.Status.ACTIVE:
            _schedule_exports_sync()

    commands = list(device.commands.select_for_update().filter(state=Command.State.QUEUED).order_by("id"))
    for command in commands:
        command.state = Command.State.SENT
        command.sent_at = now
        command.save(update_fields=["state", "sent_at"])
    return commands


def finish_command(device, command_id, ok, result):
    command = device.commands.filter(pk=command_id).first()
    if command is None:
        return None
    command.state = Command.State.DONE if ok else Command.State.FAILED
    command.result = result if isinstance(result, dict) else {"result": result}
    command.finished_at = timezone.now()
    command.save(update_fields=["state", "result", "finished_at"])
    return command

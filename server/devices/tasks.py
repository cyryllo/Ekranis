# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from .models import Heartbeat
from .nfs import sync_nfs_exports


@shared_task
def cleanup_heartbeats():
    cutoff = timezone.now() - timedelta(days=settings.EKRANIS_HEARTBEAT_RETENTION_DAYS)
    deleted, _ = Heartbeat.objects.filter(created_at__lt=cutoff).delete()
    return deleted


@shared_task
def refresh_nfs_exports():
    """Zabezpieczenie: plik eksportów odtwarzany okresowo, nawet gdy jakaś zmiana umknęła."""
    return sync_nfs_exports()

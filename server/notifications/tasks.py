# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from celery import shared_task

from . import engine


@shared_task
def evaluate_alerts():
    return engine.run()

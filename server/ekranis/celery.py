# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ekranis.settings")

app = Celery("ekranis")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

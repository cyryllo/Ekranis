# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from .celery import app as celery_app

# Wersja Ekranis (serwer i agent mają ten sam numer: agent/ekranis_agent/__init__.py, CHANGELOG.md).
__version__ = "0.9.6"

__all__ = ("celery_app", "__version__")

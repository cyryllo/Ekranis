# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Ocena stanu ekranu: implementacja w devices/health.py (używa jej też silnik alertów)."""

from devices.health import Health, device_health, media_names, now_playing

__all__ = ["Health", "device_health", "media_names", "now_playing"]

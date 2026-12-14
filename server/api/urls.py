# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.urls import path

from . import views

urlpatterns = [
    path("enroll", views.EnrollView.as_view(), name="api-enroll"),
    path("devices/me/heartbeat", views.HeartbeatView.as_view(), name="api-heartbeat"),
    path("devices/me/manifest", views.ManifestView.as_view(), name="api-manifest"),
    path("devices/me/screenshot", views.ScreenshotView.as_view(), name="api-screenshot"),
    path("devices/me/unregister", views.UnregisterView.as_view(), name="api-unregister"),
    path("devices/me/commands/<int:command_id>/result", views.CommandResultView.as_view(), name="api-command-result"),
]

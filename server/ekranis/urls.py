# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from api.views import MediaDownloadView

admin.site.site_header = f"{settings.EKRANIS_PRODUCT_NAME} — administracja techniczna"
admin.site.site_title = settings.EKRANIS_PRODUCT_NAME
admin.site.index_title = "Dane systemu"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("api.urls")),
    path("media/<str:sha256>", MediaDownloadView.as_view(), name="media-download"),
    path("panel/", include(("panel.urls", "panel"), namespace="panel")),
    path("", RedirectView.as_view(pattern_name="panel:dashboard", permanent=False)),
]

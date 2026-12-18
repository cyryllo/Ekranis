# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.utils.translation import gettext

from ekranis import __version__

from devices.models import Device

from .access import can_use_panel, is_admin, role_name
from .health import device_health
from .scope import request_scope

SECTIONS = {
    "dashboard": "dashboard",
    "alerts": "alerts",
    "devices": "devices",
    "device": "devices",
    "groups": "groups",
    "group": "groups",
    "enroll": "enroll",
    "media": "media",
    "playlists": "playlists",
    "playlist": "playlists",
    "schedule": "schedule",
    "settings": "settings",
    "audit": "audit",
    "help": "help",
    "account": "account",
}


def panel(request):
    match = getattr(request, "resolver_match", None)
    if not match or match.namespace != "panel" or not can_use_panel(request.user):
        return {}
    prefix = (match.url_name or "").split("-", 1)[0]
    admin = is_admin(request.user)
    alert_count = 0
    if admin:
        active = Device.objects.filter(status=Device.Status.ACTIVE)
        alert_count = sum(1 for d in active if device_health(d).is_problem)
    return {
        "section": SECTIONS.get(prefix, ""),
        "is_admin": admin,
        "role_name": role_name(request.user),
        "alert_count": alert_count,
        "scope": request_scope(request),
        "js_texts": js_texts(),
    }


def js_texts():
    """Teksty dla panel.js (wstawiane do strony jako JSON). {n}, {min}, {time}: wartości wstawiane przez skrypt."""
    return {
        "selected": gettext("Zaznaczone: {n}"),
        "preview": gettext("Podgląd"),
        "refresh_on": gettext("Odświeżanie co {min} min · {time}"),
        "refresh_off": gettext("Odświeżanie wyłączone"),
        "turn_off": gettext("wyłącz"),
        "turn_on": gettext("włącz"),
        "session_expired": gettext("Sesja wygasła: odśwież stronę"),
    }


def branding(request):
    """Nazwa produktu i adres kodu źródłowego: na każdej stronie, także na logowaniu."""
    return {"product_name": settings.EKRANIS_PRODUCT_NAME, "source_url": settings.EKRANIS_SOURCE_URL,
            "ekranis_version": __version__}

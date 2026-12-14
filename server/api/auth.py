# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from rest_framework import authentication, exceptions, permissions

from devices.models import Device, hash_token


class DeviceTokenAuthentication(authentication.BaseAuthentication):
    """Nagłówek `Authorization: Bearer <device_secret>`; request.auth = Device."""

    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).decode("latin-1")
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0] != self.keyword:
            raise exceptions.AuthenticationFailed(_("Nieprawidłowy nagłówek Authorization."))
        device = Device.objects.filter(token_hash=hash_token(parts[1])).first()
        if device is None or device.status == Device.Status.BLOCKED:
            raise exceptions.AuthenticationFailed(_("Nieznane lub zablokowane urządzenie."))
        return (None, device)

    def authenticate_header(self, request):
        return self.keyword


class IsDevice(permissions.BasePermission):
    def has_permission(self, request, view):
        return isinstance(request.auth, Device)


class IsActiveDevice(IsDevice):
    message = gettext_lazy("Urządzenie oczekuje na akceptację.")

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.auth.status == Device.Status.ACTIVE


def client_ip(request):
    if settings.EKRANIS_BEHIND_PROXY:
        ip = request.META.get("HTTP_X_REAL_IP")
        if ip:
            return ip.strip()
    return request.META.get("REMOTE_ADDR")

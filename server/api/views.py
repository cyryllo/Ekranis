# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from devices.models import Device
from devices.screenshots import ScreenshotError, save_screenshot
from devices.services import EnrollmentError, enroll_device, finish_command, record_heartbeat, remove_devices
from library.models import Media, Rendition
from library.storage import abs_path
from playlists.manifest import build_manifest, files_for_device

from .auth import DeviceTokenAuthentication, IsActiveDevice, IsDevice, client_ip
from .serializers import CommandResultSerializer, EnrollSerializer


class DeviceAPIView(APIView):
    authentication_classes = [DeviceTokenAuthentication]
    permission_classes = [IsDevice]


class EnrollView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "enroll"

    def post(self, request):
        serializer = EnrollSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data["ip"] = client_ip(request) or data.get("ip")
        try:
            device, secret = enroll_device(**data)
        except EnrollmentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        return Response(
            {
                "device_id": str(device.pk),
                "device_secret": secret,
                "name": device.name,
                "status": device.status,
                "heartbeat_interval": settings.EKRANIS_HEARTBEAT_INTERVAL,
                "language": settings.LANGUAGE_CODE,  # język komunikatów agenta (agent/ekranis_agent/i18n.py)
            },
            status=status.HTTP_201_CREATED,
        )


class HeartbeatView(DeviceAPIView):
    def post(self, request):
        device = request.auth
        data = request.data if isinstance(request.data, dict) else {}
        commands = record_heartbeat(device, data, remote_ip=client_ip(request))
        active = device.status == Device.Status.ACTIVE
        return Response({
            "status": device.status,
            "name": device.name,
            "manifest_version": build_manifest(device)["version"] if active else None,
            "commands": [c.as_payload() for c in commands],
            "heartbeat_interval": settings.EKRANIS_HEARTBEAT_INTERVAL,
            "language": settings.LANGUAGE_CODE,
        })


class ManifestView(DeviceAPIView):
    permission_classes = [IsActiveDevice]

    def get(self, request):
        manifest = build_manifest(request.auth)
        etag = f'"{manifest["version"]}"'
        if request.headers.get("If-None-Match") == etag:
            return HttpResponse(status=304, headers={"ETag": etag})
        return Response(manifest, headers={"ETag": etag})


class CommandResultView(DeviceAPIView):
    def post(self, request, command_id):
        serializer = CommandResultSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        command = finish_command(request.auth, command_id, serializer.validated_data["ok"],
                                 serializer.validated_data["result"])
        if command is None:
            return Response({"detail": _("Nie ma takiego polecenia.")}, status=status.HTTP_404_NOT_FOUND)
        return Response({"state": command.state})


class UnregisterView(DeviceAPIView):
    """Urządzenie wycofuje się samo (ekranis-uninstall albo polecenie „Wycofaj ekran”): znika z panelu i NFS."""

    def post(self, request):
        from panel.models import AuditLog

        device = request.auth
        AuditLog.objects.create(username=f"urządzenie {device.name}", action="wyrejestrowanie", object_type="device",
                                object_id=str(device.pk), object_repr=device.name,
                                details=f"ekran odinstalował agenta (IP {client_ip(request) or '?'})")
        remove_devices([device])
        return Response({"removed": True})


class ScreenshotView(DeviceAPIView):
    """Zrzut ekranu wysyłany przez agenta jako surowe body (image/jpeg albo image/png)."""

    parser_classes = []

    def post(self, request):
        try:
            brightness = save_screenshot(request.auth, request.body)
        except ScreenshotError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"brightness": round(brightness, 1)})


class MediaDownloadView(DeviceAPIView):
    """Zapasowe pobieranie pliku. W produkcji plik wysyła nginx (X-Accel-Redirect)."""

    permission_classes = [IsActiveDevice]

    def get(self, request, sha256):
        if sha256 not in files_for_device(request.auth):
            raise Http404
        rendition = Rendition.objects.filter(sha256=sha256, status=Media.Status.READY).first()
        if rendition is None:
            raise Http404
        if settings.EKRANIS_USE_X_ACCEL:
            response = HttpResponse(content_type="application/octet-stream")
            response["X-Accel-Redirect"] = settings.EKRANIS_X_ACCEL_PREFIX + rendition.rel_path
            return response
        path = abs_path(rendition.rel_path)
        if not path.exists():
            raise Http404
        return FileResponse(open(path, "rb"), content_type="application/octet-stream")

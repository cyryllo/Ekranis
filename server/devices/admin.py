# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import json

from django.contrib import admin, messages
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext, gettext_lazy as _, ngettext

from .models import Command, Device, EnrollmentToken, Event, Group
from .services import approve_devices, block_devices, queue_command


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("__str__", "device_count")
    search_fields = ("name",)
    autocomplete_fields = ("parent",)

    @admin.display(description=_("urządzeń"))
    def device_count(self, obj):
        return obj.devices.count()


class EventInline(admin.TabularInline):
    model = Event
    extra = 0
    can_delete = False
    fields = ("created_at", "kind", "message")
    readonly_fields = fields
    ordering = ("-created_at",)
    max_num = 0
    show_change_link = False

    def get_queryset(self, request):
        return super().get_queryset(request).order_by("-created_at")


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("name", "status_badge", "online", "last_ip", "last_seen", "agent_version", "group_list")
    list_filter = ("status", "groups")
    search_fields = ("name", "serial", "hostname", "last_ip", "mac")
    filter_horizontal = ("groups",)
    readonly_fields = (
        "id", "serial", "mac", "hostname", "model", "os_version", "agent_version", "last_ip",
        "created_at", "approved_at", "last_seen", "manifest_version_reported", "last_status_pretty",
    )
    fieldsets = (
        (None, {"fields": ("name", "status", "groups", "rotation", "profile")}),
        (_("Sprzęt"), {"fields": ("id", "serial", "mac", "hostname", "model", "os_version", "agent_version")}),
        (_("Stan"), {"fields": ("last_ip", "last_seen", "created_at", "approved_at", "manifest_version_reported", "last_status_pretty")}),
    )
    inlines = [EventInline]
    actions = ["approve", "block", "cmd_reload", "cmd_sync", "cmd_restart_player", "cmd_reboot"]

    @admin.display(description=_("status"), ordering="status")
    def status_badge(self, obj):
        colors = {"active": "#1F5A41", "pending": "#7A4F0E", "blocked": "#8E2B1C"}
        return format_html('<b style="color:{}">{}</b>', colors.get(obj.status, "#333"), obj.get_status_display())

    @admin.display(description="online", boolean=True)
    def online(self, obj):
        return obj.is_online

    @admin.display(description=_("grupy"))
    def group_list(self, obj):
        return ", ".join(str(g) for g in obj.groups.all())

    @admin.display(description=_("ostatni raport"))
    def last_status_pretty(self, obj):
        return format_html("<pre style='max-height:24em;overflow:auto'>{}</pre>",
                           json.dumps(obj.last_status, indent=2, ensure_ascii=False))

    @admin.action(description=_("Zaakceptuj wybrane urządzenia"))
    def approve(self, request, queryset):
        n = approve_devices(list(queryset))
        self.message_user(request, gettext("Zaakceptowano: %(n)s.") % {"n": n}, messages.SUCCESS)

    @admin.action(description=_("Zablokuj wybrane urządzenia (unieważnia sekret)"))
    def block(self, request, queryset):
        n = block_devices(list(queryset))
        self.message_user(request, gettext("Zablokowano: %(n)s.") % {"n": n}, messages.WARNING)

    def _cmd(self, request, queryset, kind):
        n = queue_command(list(queryset), kind, user=request.user)
        self.message_user(request, ngettext("Polecenie „%(command)s” w kolejce dla %(n)s urządzenia.",
                                            "Polecenie „%(command)s” w kolejce dla %(n)s urządzeń.", n)
                          % {"command": Command.Kind(kind).label, "n": n})

    @admin.action(description=_("Polecenie: przeładuj playlistę"))
    def cmd_reload(self, request, queryset):
        self._cmd(request, queryset, Command.Kind.RELOAD)

    @admin.action(description=_("Polecenie: synchronizuj teraz"))
    def cmd_sync(self, request, queryset):
        self._cmd(request, queryset, Command.Kind.SYNC)

    @admin.action(description=_("Polecenie: restart odtwarzacza"))
    def cmd_restart_player(self, request, queryset):
        self._cmd(request, queryset, Command.Kind.RESTART_PLAYER)

    @admin.action(description=_("Polecenie: restart urządzenia"))
    def cmd_reboot(self, request, queryset):
        self._cmd(request, queryset, Command.Kind.REBOOT)


@admin.register(EnrollmentToken)
class EnrollmentTokenAdmin(admin.ModelAdmin):
    list_display = ("suggested_name", "group", "created_at", "expires_at", "used_at", "device")
    readonly_fields = ("suggested_name", "group", "created_at", "expires_at", "used_at", "device", "created_by")

    def add_view(self, request, form_url="", extra_context=None):
        # Token tworzy formularz w panelu, bo jawna wartość trafia tylko do pobieranego pliku.
        return redirect(reverse("panel:enroll"))

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Command)
class CommandAdmin(admin.ModelAdmin):
    list_display = ("created_at", "device", "kind", "state", "sent_at", "finished_at")
    list_filter = ("state", "kind")
    readonly_fields = ("device", "kind", "args", "state", "result", "created_at", "sent_at", "finished_at", "created_by")

    def has_add_permission(self, request):
        return False


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "device", "kind", "message")
    list_filter = ("kind",)
    search_fields = ("message", "device__name")
    readonly_fields = ("created_at", "device", "kind", "message")

    def has_add_permission(self, request):
        return False

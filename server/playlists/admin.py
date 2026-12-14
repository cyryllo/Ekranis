# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Playlist, PlaylistItem, Schedule


class PlaylistItemInline(admin.TabularInline):
    model = PlaylistItem
    extra = 1
    autocomplete_fields = ("media",)
    fields = ("position", "media", "duration", "valid_from", "valid_to")


class ScheduleInline(admin.TabularInline):
    model = Schedule
    extra = 0
    autocomplete_fields = ("device", "group")
    fields = ("device", "group", "days", "start_time", "end_time", "date_from", "date_to", "priority", "enabled")


@admin.register(Playlist)
class PlaylistAdmin(admin.ModelAdmin):
    list_display = ("name", "item_count", "updated_at")
    search_fields = ("name",)
    inlines = [PlaylistItemInline, ScheduleInline]

    @admin.display(description=_("pozycji"))
    def item_count(self, obj):
        return obj.items.count()


@admin.register(Schedule)
class ScheduleAdmin(admin.ModelAdmin):
    list_display = ("playlist", "device", "group", "days", "start_time", "end_time", "priority", "enabled")
    list_filter = ("enabled", "group")
    autocomplete_fields = ("playlist", "device", "group")

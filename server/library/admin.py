# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path

from django import forms
from django.contrib import admin
from django.db import transaction
from django.template.defaultfilters import filesizeformat
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy

from .models import DisplayProfile, Document, Media, Rendition
from .storage import IMAGE_EXTENSIONS, VIDEO_EXTENSIONS, ingest_upload, kind_for_extension
from .tasks import process_media


class MediaUploadForm(forms.ModelForm):
    upload = forms.FileField(label=gettext_lazy("Plik"))

    class Meta:
        model = Media
        fields = ["name", "tags", "folder", "valid_from", "valid_to"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].required = False
        self.fields["upload"].help_text = gettext("Wideo: %(video)s. Obrazy: %(images)s.") % {
            "video": ", ".join(sorted(VIDEO_EXTENSIONS)), "images": ", ".join(sorted(IMAGE_EXTENSIONS))}
        self.fields["name"].help_text = gettext("Puste = nazwa pliku.")

    def clean(self):
        cleaned = super().clean()
        upload = cleaned.get("upload")
        if not upload:
            return cleaned
        ext = Path(upload.name).suffix.lower()
        kind = kind_for_extension(ext)
        if kind is None:
            raise forms.ValidationError(gettext("Nieobsługiwany typ pliku. Prezentacje (PowerPoint, PDF) wgrywa się "
                                                "w panelu: Biblioteka mediów."))
        sha, rel, size = ingest_upload(upload, ext)
        existing = Media.objects.filter(sha256=sha).first()
        if existing:
            raise forms.ValidationError(gettext("Ten plik już jest w bibliotece jako „%(name)s”.")
                                        % {"name": existing.name})
        self.ingested = {"sha256": sha, "rel_path": rel, "size": size, "kind": kind, "original_name": upload.name}
        return cleaned


class RenditionInline(admin.TabularInline):
    model = Rendition
    extra = 0
    can_delete = False
    fields = ("profile", "status", "width", "height", "size", "duration", "rel_path", "error")
    readonly_fields = fields
    max_num = 0


@admin.register(Media)
class MediaAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "status", "human_size", "duration", "folder", "created_at")
    list_filter = ("kind", "status", "folder")
    search_fields = ("name", "tags", "original_name", "sha256")
    inlines = [RenditionInline]
    readonly_fields = ("kind", "status", "error", "sha256", "rel_path", "original_name", "size",
                       "duration", "width", "height", "created_at", "created_by")

    def get_form(self, request, obj=None, **kwargs):
        if obj is None:
            kwargs["form"] = MediaUploadForm
        return super().get_form(request, obj, **kwargs)

    def get_readonly_fields(self, request, obj=None):
        return () if obj is None else self.readonly_fields

    def get_fields(self, request, obj=None):
        if obj is None:
            return ["upload", "name", "tags", "folder", "valid_from", "valid_to"]
        return super().get_fields(request, obj)

    def save_model(self, request, obj, form, change):
        if not change:
            data = form.ingested
            obj.sha256 = data["sha256"]
            obj.rel_path = data["rel_path"]
            obj.size = data["size"]
            obj.kind = data["kind"]
            obj.original_name = data["original_name"]
            obj.name = obj.name or Path(data["original_name"]).stem
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        if not change:
            transaction.on_commit(lambda: process_media.delay(obj.pk))

    @admin.display(description=gettext_lazy("rozmiar"), ordering="size")
    def human_size(self, obj):
        return filesizeformat(obj.size)


@admin.register(DisplayProfile)
class DisplayProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "width", "height", "video_codec", "is_default")


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("name", "mode", "slide_seconds", "status", "pages", "created_at", "finished_at")
    list_filter = ("status", "mode")
    search_fields = ("name", "original_name")
    readonly_fields = ("original_name", "source_path", "size", "status", "error", "pages", "result_media",
                       "playlist", "created_at", "finished_at", "created_by")

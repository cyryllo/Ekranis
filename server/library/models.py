# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.db import models, transaction


class DisplayProfile(models.Model):
    """Największa rozdzielczość filmu dla ekranu. Większe filmy worker zmniejsza (library/transcode.py),
    mniejsze ekran dostaje w oryginale. Orientacja nie ma znaczenia: 1920×1080 obejmuje też film 1080×1920."""

    class Codec(models.TextChoices):
        H264 = "h264", "H.264"
        HEVC = "hevc", "HEVC (H.265)"

    name = models.CharField("nazwa", max_length=64, unique=True, help_text="np. 1080p albo 4K")
    width = models.PositiveIntegerField("szerokość", default=1920)
    height = models.PositiveIntegerField("wysokość", default=1080)
    video_codec = models.CharField("kodek wideo", max_length=8, choices=Codec.choices, default=Codec.H264,
                                   help_text="Kodek zmniejszonych filmów.")
    is_default = models.BooleanField("domyślny", default=False,
                                     help_text="Dla ekranów bez wybranego profilu. Domyślny jest dokładnie jeden.")

    class Meta:
        verbose_name = "profil wyświetlania"
        verbose_name_plural = "profile wyświetlania"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["is_default"], condition=models.Q(is_default=True),
                                    name="uniq_default_profile"),
        ]

    def __str__(self):
        return self.name

    @property
    def long_side(self):
        return max(self.width, self.height)

    @property
    def short_side(self):
        return min(self.width, self.height)

    @classmethod
    def default(cls):
        return cls.objects.filter(is_default=True).first()

    def make_default(self):
        with transaction.atomic():
            DisplayProfile.objects.filter(is_default=True).exclude(pk=self.pk).update(is_default=False)
            self.is_default = True
            self.save(update_fields=["is_default"])


class Media(models.Model):
    class Kind(models.TextChoices):
        VIDEO = "video", "Wideo"
        IMAGE = "image", "Obraz"

    class Status(models.TextChoices):
        PROCESSING = "processing", "W przygotowaniu"
        READY = "ready", "Gotowe"
        FAILED = "failed", "Błąd"

    name = models.CharField("nazwa", max_length=200)
    kind = models.CharField("rodzaj", max_length=16, choices=Kind.choices)
    status = models.CharField("stan", max_length=16, choices=Status.choices, default=Status.PROCESSING)
    error = models.TextField("błąd", blank=True)
    sha256 = models.CharField(max_length=64, unique=True, editable=False)
    rel_path = models.CharField("ścieżka w magazynie", max_length=255, editable=False)
    original_name = models.CharField("oryginalna nazwa pliku", max_length=255, blank=True)
    size = models.BigIntegerField("rozmiar (B)", default=0)
    duration = models.FloatField("czas trwania (s)", null=True, blank=True)
    width = models.PositiveIntegerField("szerokość", null=True, blank=True)
    height = models.PositiveIntegerField("wysokość", null=True, blank=True)
    tags = models.CharField("tagi", max_length=255, blank=True)
    folder = models.CharField("folder", max_length=100, blank=True)
    valid_from = models.DateField("ważne od", null=True, blank=True)
    valid_to = models.DateField("ważne do", null=True, blank=True)
    created_at = models.DateTimeField("dodano", auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        verbose_name = "materiał"
        verbose_name_plural = "materiały"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class Rendition(models.Model):
    """Plik, który faktycznie trafia na ekran. profile=None oznacza oryginał."""

    media = models.ForeignKey(Media, on_delete=models.CASCADE, related_name="renditions")
    profile = models.ForeignKey(DisplayProfile, null=True, blank=True, on_delete=models.CASCADE)
    sha256 = models.CharField(max_length=64, db_index=True)
    rel_path = models.CharField(max_length=255)
    size = models.BigIntegerField(default=0)
    duration = models.FloatField(null=True, blank=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Media.Status.choices, default=Media.Status.PROCESSING)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "wersja pliku"
        verbose_name_plural = "wersje plików"
        constraints = [
            models.UniqueConstraint(fields=["media", "profile"], name="uniq_rendition_per_profile"),
            models.UniqueConstraint(
                fields=["media"], condition=models.Q(profile__isnull=True), name="uniq_original_rendition"
            ),
        ]

    def __str__(self):
        return f"{self.media} [{self.profile or 'oryginał'}]"


class Document(models.Model):
    """Prezentacja (PPTX/PPT/ODP/PDF) wgrana do konwersji na film MP4 albo osobne slajdy-obrazy."""

    class Mode(models.TextChoices):
        VIDEO = "video", "Film MP4"
        SLIDES = "slides", "Osobne slajdy"

    class Status(models.TextChoices):
        PENDING = "pending", "W kolejce"
        CONVERTING = "converting", "Konwersja"
        READY = "ready", "Gotowe"
        FAILED = "failed", "Błąd"

    name = models.CharField("nazwa", max_length=200)
    original_name = models.CharField("oryginalna nazwa pliku", max_length=255)
    source_path = models.CharField("plik źródłowy", max_length=255, editable=False)
    size = models.BigIntegerField("rozmiar (B)", default=0)
    mode = models.CharField("wynik", max_length=16, choices=Mode.choices, default=Mode.VIDEO)
    slide_seconds = models.PositiveSmallIntegerField("czas slajdu (s)", default=10)
    folder = models.CharField("folder", max_length=100, blank=True)
    playlist_name = models.CharField("playlista docelowa", max_length=90, blank=True)
    status = models.CharField("stan", max_length=16, choices=Status.choices, default=Status.PENDING)
    error = models.TextField("błąd", blank=True)
    pages = models.PositiveIntegerField("liczba stron", null=True, blank=True)
    result_media = models.ManyToManyField(Media, blank=True, related_name="source_documents",
                                          verbose_name="materiały wynikowe")
    playlist = models.ForeignKey("playlists.Playlist", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+", verbose_name="utworzona playlista")
    created_at = models.DateTimeField("dodano", auto_now_add=True)
    finished_at = models.DateTimeField("zakończono", null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        verbose_name = "prezentacja"
        verbose_name_plural = "prezentacje"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

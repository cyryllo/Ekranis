# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.db import models, transaction
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _


class DisplayProfile(models.Model):
    """Największa rozdzielczość filmu dla ekranu. Większe filmy worker zmniejsza (library/transcode.py),
    mniejsze ekran dostaje w oryginale. Orientacja nie ma znaczenia: 1920×1080 obejmuje też film 1080×1920."""

    class Codec(models.TextChoices):
        H264 = "h264", "H.264"
        HEVC = "hevc", "HEVC (H.265)"

    name = models.CharField(_("nazwa"), max_length=64, unique=True, help_text=_("np. 1080p albo 4K"))
    width = models.PositiveIntegerField(_("szerokość"), default=1920)
    height = models.PositiveIntegerField(_("wysokość"), default=1080)
    video_codec = models.CharField(_("kodek wideo"), max_length=8, choices=Codec.choices, default=Codec.H264,
                                   help_text=_("Kodek zmniejszonych filmów."))
    is_default = models.BooleanField(
        _("domyślny"), default=False,
        help_text=_("Dla ekranów bez wybranego profilu. Domyślny jest dokładnie jeden."))

    class Meta:
        verbose_name = _("profil wyświetlania")
        verbose_name_plural = _("profile wyświetlania")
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
        VIDEO = "video", _("Wideo")
        IMAGE = "image", _("Obraz")

    class Status(models.TextChoices):
        PROCESSING = "processing", _("W przygotowaniu")
        READY = "ready", _("Gotowe")
        FAILED = "failed", _("Błąd")

    name = models.CharField(_("nazwa"), max_length=200)
    kind = models.CharField(_("rodzaj"), max_length=16, choices=Kind.choices)
    status = models.CharField(_("stan"), max_length=16, choices=Status.choices, default=Status.PROCESSING)
    error = models.TextField(_("błąd"), blank=True)
    sha256 = models.CharField(max_length=64, unique=True, editable=False)
    rel_path = models.CharField(_("ścieżka w magazynie"), max_length=255, editable=False)
    original_name = models.CharField(_("oryginalna nazwa pliku"), max_length=255, blank=True)
    size = models.BigIntegerField(_("rozmiar (B)"), default=0)
    duration = models.FloatField(_("czas trwania (s)"), null=True, blank=True)
    width = models.PositiveIntegerField(_("szerokość"), null=True, blank=True)
    height = models.PositiveIntegerField(_("wysokość"), null=True, blank=True)
    tags = models.CharField(_("tagi"), max_length=255, blank=True)
    folder = models.CharField(_("folder"), max_length=100, blank=True)
    valid_from = models.DateField(_("ważne od"), null=True, blank=True)
    valid_to = models.DateField(_("ważne do"), null=True, blank=True)
    created_at = models.DateTimeField(_("dodano"), auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        verbose_name = _("materiał")
        verbose_name_plural = _("materiały")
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
        verbose_name = _("wersja pliku")
        verbose_name_plural = _("wersje plików")
        constraints = [
            models.UniqueConstraint(fields=["media", "profile"], name="uniq_rendition_per_profile"),
            models.UniqueConstraint(
                fields=["media"], condition=models.Q(profile__isnull=True), name="uniq_original_rendition"
            ),
        ]

    def __str__(self):
        return f"{self.media} [{self.profile or gettext('oryginał')}]"


class Document(models.Model):
    """Prezentacja (PPTX/PPT/ODP/PDF) wgrana do konwersji na film MP4 albo osobne slajdy-obrazy."""

    class Mode(models.TextChoices):
        VIDEO = "video", _("Film MP4")
        SLIDES = "slides", _("Osobne slajdy")

    class Status(models.TextChoices):
        PENDING = "pending", _("W kolejce")
        CONVERTING = "converting", _("Konwersja")
        READY = "ready", _("Gotowe")
        FAILED = "failed", _("Błąd")

    name = models.CharField(_("nazwa"), max_length=200)
    original_name = models.CharField(_("oryginalna nazwa pliku"), max_length=255)
    source_path = models.CharField(_("plik źródłowy"), max_length=255, editable=False)
    size = models.BigIntegerField(_("rozmiar (B)"), default=0)
    mode = models.CharField(_("wynik"), max_length=16, choices=Mode.choices, default=Mode.VIDEO)
    slide_seconds = models.PositiveSmallIntegerField(_("czas slajdu (s)"), default=10)
    folder = models.CharField(_("folder"), max_length=100, blank=True)
    playlist_name = models.CharField(_("playlista docelowa"), max_length=90, blank=True)
    status = models.CharField(_("stan"), max_length=16, choices=Status.choices, default=Status.PENDING)
    error = models.TextField(_("błąd"), blank=True)
    pages = models.PositiveIntegerField(_("liczba stron"), null=True, blank=True)
    result_media = models.ManyToManyField(Media, blank=True, related_name="source_documents",
                                          verbose_name=_("materiały wynikowe"))
    playlist = models.ForeignKey("playlists.Playlist", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+", verbose_name=_("utworzona playlista"))
    created_at = models.DateTimeField(_("dodano"), auto_now_add=True)
    finished_at = models.DateTimeField(_("zakończono"), null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        verbose_name = _("prezentacja")
        verbose_name_plural = _("prezentacje")
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class OrphanFile(models.Model):
    """Plik na dysku bez wpisu w bazie, z chwilą pierwszego wykrycia (sprzątanie magazynu, library/cleanup.py)."""

    path = models.CharField(max_length=500, unique=True)
    first_seen = models.DateTimeField()

    class Meta:
        verbose_name = _("plik do usunięcia")
        verbose_name_plural = _("pliki do usunięcia")

    def __str__(self):
        return self.path

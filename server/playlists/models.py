# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

DAYS_HELP = _("Cyfry dni tygodnia: 0=pon … 6=niedz. Np. 01234 = dni robocze.")


class Playlist(models.Model):
    name = models.CharField(_("nazwa"), max_length=100, unique=True)
    description = models.TextField(_("opis"), blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("playlista")
        verbose_name_plural = _("playlisty")
        ordering = ["name"]

    def __str__(self):
        return self.name


class PlaylistItem(models.Model):
    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE, related_name="items")
    media = models.ForeignKey("library.Media", verbose_name=_("materiał"), on_delete=models.PROTECT)
    position = models.PositiveIntegerField(_("kolejność"), default=0)
    duration = models.PositiveIntegerField(
        _("czas wyświetlania (s)"), null=True, blank=True,
        help_text=_("Dla obrazów; puste = domyślny czas. Wideo gra w całości."),
    )
    valid_from = models.DateField(_("ważne od"), null=True, blank=True)
    valid_to = models.DateField(_("ważne do"), null=True, blank=True)

    class Meta:
        verbose_name = _("pozycja playlisty")
        verbose_name_plural = _("pozycje playlisty")
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.playlist} #{self.position}: {self.media}"


class Schedule(models.Model):
    playlist = models.ForeignKey(
        Playlist, verbose_name=_("playlista"), on_delete=models.CASCADE, related_name="schedules",
    )
    device = models.ForeignKey(
        "devices.Device", verbose_name=_("urządzenie"), null=True, blank=True, on_delete=models.CASCADE,
        related_name="schedules",
    )
    group = models.ForeignKey(
        "devices.Group", verbose_name=_("grupa"), null=True, blank=True, on_delete=models.CASCADE,
        related_name="schedules",
    )
    days = models.CharField(
        _("dni"), max_length=7, default="0123456", help_text=DAYS_HELP,
        validators=[RegexValidator(r"^[0-6]{1,7}$", _("Podaj cyfry 0–6."))],
    )
    start_time = models.TimeField(_("od godziny"), null=True, blank=True, help_text=_("Puste = cały dzień."))
    end_time = models.TimeField(_("do godziny"), null=True, blank=True)
    date_from = models.DateField(_("od dnia"), null=True, blank=True)
    date_to = models.DateField(_("do dnia"), null=True, blank=True)
    priority = models.IntegerField(_("priorytet"), default=10,
                                   help_text=_("Wyższy wygrywa, gdy kilka wpisów obowiązuje naraz."))
    enabled = models.BooleanField(_("aktywny"), default=True)

    class Meta:
        verbose_name = _("harmonogram")
        verbose_name_plural = _("harmonogramy")
        ordering = ["-priority", "id"]

    def __str__(self):
        target = self.device or self.group
        return f"{self.playlist} → {target} (prio {self.priority})"

    def clean(self):
        if bool(self.device_id) == bool(self.group_id):
            raise ValidationError(gettext("Wybierz urządzenie albo grupę (dokładnie jedno)."))
        if (self.start_time is None) != (self.end_time is None):
            raise ValidationError(gettext("Podaj obie godziny albo żadnej."))
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValidationError(gettext("Data początkowa jest późniejsza niż końcowa."))

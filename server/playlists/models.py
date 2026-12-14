# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models

DAYS_HELP = "Cyfry dni tygodnia: 0=pon … 6=niedz. Np. 01234 = dni robocze."


class Playlist(models.Model):
    name = models.CharField("nazwa", max_length=100, unique=True)
    description = models.TextField("opis", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "playlista"
        verbose_name_plural = "playlisty"
        ordering = ["name"]

    def __str__(self):
        return self.name


class PlaylistItem(models.Model):
    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE, related_name="items")
    media = models.ForeignKey("library.Media", verbose_name="materiał", on_delete=models.PROTECT)
    position = models.PositiveIntegerField("kolejność", default=0)
    duration = models.PositiveIntegerField(
        "czas wyświetlania (s)", null=True, blank=True,
        help_text="Dla obrazów; puste = domyślny czas. Wideo gra w całości.",
    )
    valid_from = models.DateField("ważne od", null=True, blank=True)
    valid_to = models.DateField("ważne do", null=True, blank=True)

    class Meta:
        verbose_name = "pozycja playlisty"
        verbose_name_plural = "pozycje playlisty"
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.playlist} #{self.position}: {self.media}"


class Schedule(models.Model):
    playlist = models.ForeignKey(Playlist, verbose_name="playlista", on_delete=models.CASCADE, related_name="schedules")
    device = models.ForeignKey(
        "devices.Device", verbose_name="urządzenie", null=True, blank=True, on_delete=models.CASCADE,
        related_name="schedules",
    )
    group = models.ForeignKey(
        "devices.Group", verbose_name="grupa", null=True, blank=True, on_delete=models.CASCADE,
        related_name="schedules",
    )
    days = models.CharField(
        "dni", max_length=7, default="0123456", help_text=DAYS_HELP,
        validators=[RegexValidator(r"^[0-6]{1,7}$", "Podaj cyfry 0–6.")],
    )
    start_time = models.TimeField("od godziny", null=True, blank=True, help_text="Puste = cały dzień.")
    end_time = models.TimeField("do godziny", null=True, blank=True)
    date_from = models.DateField("od dnia", null=True, blank=True)
    date_to = models.DateField("do dnia", null=True, blank=True)
    priority = models.IntegerField("priorytet", default=10, help_text="Wyższy wygrywa, gdy kilka wpisów obowiązuje naraz.")
    enabled = models.BooleanField("aktywny", default=True)

    class Meta:
        verbose_name = "harmonogram"
        verbose_name_plural = "harmonogramy"
        ordering = ["-priority", "id"]

    def __str__(self):
        target = self.device or self.group
        return f"{self.playlist} → {target} (prio {self.priority})"

    def clean(self):
        if bool(self.device_id) == bool(self.group_id):
            raise ValidationError("Wybierz urządzenie albo grupę (dokładnie jedno).")
        if (self.start_time is None) != (self.end_time is None):
            raise ValidationError("Podaj obie godziny albo żadnej.")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValidationError("Data początkowa jest późniejsza niż końcowa.")

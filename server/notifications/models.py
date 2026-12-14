# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import time, timedelta

from django.core.validators import validate_email
from django.db import models
from django.utils.translation import gettext, gettext_lazy as _

# Po ilu minutach trwania problemu wysłać mail. Krótkie zakłócenia (np. restart
# odtwarzacza) mijają, zanim ktokolwiek dostanie wiadomość.
ALERT_DELAYS = {
    "offline": timedelta(minutes=0),   # sam stan „offline” już oznacza 5 min bez raportu
    "player": timedelta(minutes=2),
    "frozen": timedelta(minutes=2),
    "black": timedelta(minutes=0),     # zrzut co 15 min, więc stan i tak trwa co najmniej tyle
    "hdmi": timedelta(minutes=2),
    "power": timedelta(minutes=5),
    "temp": timedelta(minutes=5),
    "disk": timedelta(minutes=0),
    "sync": timedelta(minutes=30),
}
ALERT_KINDS = set(ALERT_DELAYS)


class MailSettings(models.Model):
    """Ustawienia SMTP edytowane w panelu (jeden rekord). Pusty host = wysyłka wyłączona."""

    class Encryption(models.TextChoices):
        NONE = "none", _("Brak")
        STARTTLS = "tls", "STARTTLS"
        SSL = "ssl", "SSL"

    smtp_host = models.CharField(_("host SMTP"), max_length=200, blank=True)
    smtp_port = models.PositiveIntegerField(_("port"), default=587)
    smtp_encryption = models.CharField(_("szyfrowanie"), max_length=4, choices=Encryption.choices,
                                       default=Encryption.STARTTLS)
    smtp_username = models.CharField(_("użytkownik SMTP"), max_length=200, blank=True)
    # Jak w DIT: hasło w bazie, chronione dostępem do bazy i kopii zapasowych.
    smtp_password = models.CharField(_("hasło SMTP"), max_length=200, blank=True)
    from_email = models.EmailField(_("adres nadawcy"), blank=True)
    from_name = models.CharField(_("nazwa nadawcy"), max_length=100, default="Ekranis")
    recipients = models.TextField(_("odbiorcy alertów"), blank=True, help_text=_("Jeden adres w wierszu."))
    quiet_enabled = models.BooleanField(_("cisza nocna"), default=True)
    quiet_from = models.TimeField(_("cisza od"), default=time(22, 0))
    quiet_to = models.TimeField(_("cisza do"), default=time(6, 0))
    last_error = models.TextField(_("ostatni błąd wysyłki"), blank=True)
    last_error_at = models.DateTimeField(null=True, blank=True)
    last_sent_at = models.DateTimeField(_("ostatnia wysyłka"), null=True, blank=True)

    class Meta:
        verbose_name = _("ustawienia e-mail")
        verbose_name_plural = _("ustawienia e-mail")

    def __str__(self):
        return self.smtp_host or gettext("(wysyłka wyłączona)")

    @classmethod
    def load(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def enabled(self):
        return bool(self.smtp_host.strip())

    def recipient_list(self):
        out = []
        for line in self.recipients.replace(",", "\n").splitlines():
            address = line.strip()
            if not address:
                continue
            try:
                validate_email(address)
            except Exception:  # noqa: BLE001 - błędny adres pomijamy; formularz pilnuje poprawności
                continue
            if address not in out:
                out.append(address)
        return out

    def is_quiet(self, local_time):
        if not self.quiet_enabled:
            return False
        start, end = self.quiet_from, self.quiet_to
        if start <= end:
            return start <= local_time < end
        return local_time >= start or local_time < end


class DeviceAlert(models.Model):
    """Jeden problem jednego ekranu: od otwarcia do rozwiązania, z informacją o wysłanych mailach."""

    device = models.ForeignKey("devices.Device", on_delete=models.CASCADE, related_name="alerts")
    kind = models.CharField(_("rodzaj"), max_length=20)
    level = models.CharField(_("waga"), max_length=8)
    label = models.CharField(_("problem"), max_length=100)
    detail = models.CharField(_("szczegóły"), max_length=255, blank=True)
    opened_at = models.DateTimeField(_("od"), db_index=True)
    last_seen_at = models.DateTimeField(_("ostatnio stwierdzony"))
    resolved_at = models.DateTimeField(_("rozwiązany"), null=True, blank=True, db_index=True)
    notified_at = models.DateTimeField(_("mail o problemie"), null=True, blank=True)
    resolved_notified_at = models.DateTimeField(_("mail o rozwiązaniu"), null=True, blank=True)

    class Meta:
        verbose_name = _("alert")
        verbose_name_plural = _("alerty")
        ordering = ["-opened_at"]
        indexes = [models.Index(fields=["device", "kind", "resolved_at"])]

    def __str__(self):
        return f"{self.device} — {self.label}"

    @property
    def duration(self):
        end = self.resolved_at or self.last_seen_at
        return end - self.opened_at

    @property
    def delay(self):
        return ALERT_DELAYS.get(self.kind, timedelta(minutes=2))

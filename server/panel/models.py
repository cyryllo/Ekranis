# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class AuditLog(models.Model):
    """Dziennik zmian w panelu: kto, co i kiedy zmienił.

    Login i nazwa obiektu są zapisane jako tekst, żeby wpis przetrwał usunięcie
    użytkownika albo obiektu.
    """

    created_at = models.DateTimeField(_("czas"), auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    username = models.CharField(_("użytkownik"), max_length=150)
    action = models.CharField(_("akcja"), max_length=40)
    object_type = models.CharField(_("rodzaj obiektu"), max_length=40, db_index=True)
    object_id = models.CharField(_("id obiektu"), max_length=64, blank=True)
    object_repr = models.CharField(_("obiekt"), max_length=200, blank=True)
    details = models.TextField(_("szczegóły"), blank=True)

    class Meta:
        verbose_name = _("wpis dziennika zmian")
        verbose_name_plural = _("dziennik zmian")
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.username}: {self.action} {self.object_repr}"


class UserScope(models.Model):
    """„Ogranicz do grup” dla operatora treści: widzi i zmienia tylko ekrany tych grup (z podgrupami).

    Brak rekordu albo pusta lista grup = dostęp do wszystkich ekranów. Administratorów nie ogranicza.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ekranis_scope",
                                verbose_name=_("użytkownik"))
    groups = models.ManyToManyField("devices.Group", related_name="+", verbose_name=_("grupy"))

    class Meta:
        verbose_name = _("ograniczenie do grup")
        verbose_name_plural = _("ograniczenia do grup")

    def __str__(self):
        return f"{self.user}: {', '.join(str(g) for g in self.groups.all())}"


class UserPreference(models.Model):
    """Ustawienia użytkownika panelu. Język pusty = język domyślny serwera (EKRANIS_LANGUAGE)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="ekranis_preference", verbose_name=_("użytkownik"))
    language = models.CharField(_("język"), max_length=10, blank=True)

    class Meta:
        verbose_name = _("ustawienia użytkownika")
        verbose_name_plural = _("ustawienia użytkowników")

    def __str__(self):
        return f"{self.user}: {self.language or '-'}"

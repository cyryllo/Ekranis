# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Wspólny punkt wysyłki maili (jak sendMail() w DIT): wszystkie powiadomienia przechodzą tędy.

Ustawienia SMTP pochodzą z bazy (MailSettings, edytowane w panelu). Błąd wysyłki
leci do wywołującego, bo tylko on wie, czy ma zablokować operację, czy ostrzec.
Treść wiadomości powstaje w języku domyślnym serwera (EKRANIS_LANGUAGE), komunikaty błędów
w języku bieżącego użytkownika (trafiają do panelu).
"""

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from .models import MailSettings


class MailNotConfigured(Exception):
    pass


def build_connection(cfg):
    return get_connection(
        backend=settings.EKRANIS_MAIL_BACKEND,
        host=cfg.smtp_host.strip(),
        port=cfg.smtp_port,
        username=cfg.smtp_username.strip() or None,
        password=cfg.smtp_password or None,
        use_tls=cfg.smtp_encryption == MailSettings.Encryption.STARTTLS,
        use_ssl=cfg.smtp_encryption == MailSettings.Encryption.SSL,
        timeout=20,
        fail_silently=False,
    )


def send_mail(to, subject, body, cfg=None):
    """Wysyła wiadomość tekstową. `to` to adres albo lista adresów."""
    cfg = cfg or MailSettings.load()
    if not cfg.enabled:
        raise MailNotConfigured(_("Wysyłka wyłączona: uzupełnij host SMTP w ustawieniach."))
    recipients = [to] if isinstance(to, str) else list(to)
    if not recipients:
        raise MailNotConfigured(_("Brak odbiorców."))
    sender_address = cfg.from_email.strip() or cfg.smtp_username.strip()
    if not sender_address:
        raise MailNotConfigured(_("Uzupełnij adres nadawcy."))
    sender = f"{cfg.from_name} <{sender_address}>" if cfg.from_name else sender_address
    message = EmailMessage(subject=subject, body=body, from_email=sender, to=recipients,
                           connection=build_connection(cfg))
    message.send()
    MailSettings.objects.filter(pk=cfg.pk).update(last_sent_at=timezone.now())


def panel_url(path=""):
    return f"{settings.EKRANIS_PUBLIC_URL}{path}"


def compose_test_mail():
    """Temat i treść wiadomości testowej, zawsze w języku domyślnym serwera (jak alerty)."""
    product = {"product": settings.EKRANIS_PRODUCT_NAME}
    with translation.override(settings.LANGUAGE_CODE):
        subject = _("Testowa wiadomość z panelu %(product)s") % product
        body = (_("To jest testowa wiadomość wysłana z ustawień poczty panelu %(product)s.") % product + "\n\n"
                + _("Jeśli ją widzisz, konfiguracja działa poprawnie.") + "\n\n"
                + _("Panel: %(url)s") % {"url": panel_url("/panel/")} + "\n")
    return subject, body


def send_test_mail(address):
    subject, body = compose_test_mail()
    send_mail(address, subject, body)

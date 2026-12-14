# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta
from smtplib import SMTPException

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.core import mail
from django.core.mail.backends.base import BaseEmailBackend
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from devices.models import Device, Event, Group
from panel.models import UserPreference

from . import engine
from .models import DeviceAlert, MailSettings


class FailingBackend(BaseEmailBackend):
    def send_messages(self, messages):
        raise SMTPException("535 Authentication failed")


def at(hour, minute=0, day=20):
    return timezone.make_aware(datetime(2026, 11, day, hour, minute))


@override_settings(EKRANIS_MAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   EKRANIS_PUBLIC_URL="https://ekranis.test")
class AlertEngineTests(TestCase):
    def setUp(self):
        cfg = MailSettings.load()
        cfg.smtp_host = "smtp.firma.local"
        cfg.from_email = "ekranis@firma.local"
        cfg.recipients = "it@firma.local\nadmin@firma.local"
        cfg.save()
        self.group = Group.objects.create(name="Budynek B")
        self.device = Device.objects.create(name="Korytarz 1p", serial="s1", status=Device.Status.ACTIVE)
        self.device.groups.add(self.group)

    def set_state(self, now, *, online=True, playback=None):
        self.device.last_seen = now if online else now - timedelta(hours=1)
        self.device.last_status = {"playback": playback or {"state": "playing"}}
        self.device.save()

    def test_offline_mail_once_then_recovery(self):
        now = at(12)
        self.set_state(now, online=False)
        with self.settings(EKRANIS_OFFLINE_AFTER_SECONDS=300):
            result = engine.run(now)
        self.assertEqual(result, {"opened": 1, "closed": 0, "mails": 1})
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, "[Ekranis] Offline: Korytarz 1p")
        self.assertEqual(message.to, ["it@firma.local", "admin@firma.local"])
        self.assertIn("Korytarz 1p (Budynek B): Offline [krytyczny]", message.body)
        self.assertIn(f"https://ekranis.test/panel/urzadzenia/{self.device.pk}/", message.body)

        engine.run(now + timedelta(minutes=1))           # nadal offline: bez drugiego maila
        self.assertEqual(len(mail.outbox), 1)

        later = now + timedelta(minutes=20)
        self.set_state(later, online=True)
        result = engine.run(later)
        self.assertEqual(result["closed"], 1)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[1].subject, "[Ekranis] Wróciło: Korytarz 1p (Offline)")
        self.assertIn("trwało 20 min", mail.outbox[1].body)

    def test_short_glitch_sends_nothing(self):
        now = at(12)
        self.set_state(now, playback={"state": "unavailable", "error": "brak gniazda"})
        engine.run(now)                                  # odtwarzacz: opóźnienie 2 min
        self.set_state(now + timedelta(minutes=1))
        engine.run(now + timedelta(minutes=1))
        self.assertEqual(len(mail.outbox), 0)
        alert = DeviceAlert.objects.get()
        self.assertIsNotNone(alert.resolved_at)
        self.assertIsNone(alert.notified_at)

    def test_delay_respected(self):
        now = at(12)
        self.set_state(now, playback={"state": "unavailable"})
        engine.run(now)
        self.assertEqual(len(mail.outbox), 0)
        self.set_state(now + timedelta(minutes=3), playback={"state": "unavailable"})
        engine.run(now + timedelta(minutes=3))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Odtwarzacz nie działa", mail.outbox[0].subject)

    def test_quiet_hours_hold_warnings_but_not_critical(self):
        night = at(23)
        self.device.last_seen = night
        self.device.last_status = {"system": {"disk_free_pct": 5}}
        self.device.save()
        other = Device.objects.create(name="Hol B", serial="s2", status=Device.Status.ACTIVE,
                                      last_seen=night - timedelta(hours=1))
        engine.run(night)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Hol B", mail.outbox[0].body)       # offline = krytyczny, idzie w nocy
        self.assertNotIn("Mało miejsca", mail.outbox[0].body)

        morning = at(6, 5, day=21)
        self.device.last_seen = morning
        self.device.save()
        other.last_seen = morning - timedelta(hours=1)
        other.save()
        engine.run(morning)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("Mało miejsca", mail.outbox[1].body)

    def test_muted_device_sends_nothing(self):
        now = timezone.now()
        self.device.alerts_muted_until = now + timedelta(hours=1)
        self.set_state(now, online=False)
        engine.run(now)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(DeviceAlert.objects.filter(resolved_at=None).count(), 1)

    def test_disabled_or_no_recipients(self):
        now = at(12)
        self.set_state(now, online=False)
        MailSettings.objects.update(recipients="")
        engine.run(now)
        self.assertEqual(len(mail.outbox), 0)
        MailSettings.objects.update(recipients="it@firma.local", smtp_host="")
        engine.run(now)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(EKRANIS_MAIL_BACKEND="notifications.tests.FailingBackend")
    def test_smtp_failure_recorded_once_and_retried(self):
        now = at(12)
        self.set_state(now, online=False)
        engine.run(now)
        engine.run(now + timedelta(minutes=1))
        cfg = MailSettings.load()
        self.assertIn("535", cfg.last_error)
        self.assertEqual(Event.objects.filter(kind="mail_error").count(), 1)
        self.assertIsNone(DeviceAlert.objects.get().notified_at)   # ponowi przy następnym przebiegu

    def test_quiet_window_across_midnight(self):
        cfg = MailSettings.load()
        self.assertTrue(cfg.is_quiet(at(23).time()))
        self.assertTrue(cfg.is_quiet(at(5, 59).time()))
        self.assertFalse(cfg.is_quiet(at(6).time()))
        self.assertFalse(cfg.is_quiet(at(12).time()))

    def offline_and_back(self):
        """Ekran offline (mail o problemie), po 20 min wraca (mail o rozwiązaniu)."""
        now = at(12)
        self.set_state(now, online=False)
        engine.run(now)
        later = now + timedelta(minutes=20)
        self.set_state(later, online=True)
        engine.run(later)
        self.assertEqual(len(mail.outbox), 2)
        return mail.outbox

    @override_settings(LANGUAGE_CODE="en")
    def test_mail_in_server_language_english(self):
        """Mail w języku serwera, nawet gdy aktywny jest inny język (np. użytkownika panelu)."""
        with translation.override("pl"):
            problem, recovery = self.offline_and_back()
        self.assertEqual(problem.subject, "[Ekranis] Offline: Korytarz 1p")
        self.assertIn("NEW PROBLEMS", problem.body)
        self.assertIn("Korytarz 1p (Budynek B): Offline [critical]", problem.body)
        self.assertIn("All alerts: https://ekranis.test/panel/alerty/", problem.body)
        self.assertNotIn("NOWE PROBLEMY", problem.body)
        self.assertEqual(recovery.subject, "[Ekranis] Recovered: Korytarz 1p (Offline)")
        self.assertIn("(lasted 20 min)", recovery.body)

    def test_mail_in_server_language_polish(self):
        with translation.override("en"):
            problem, recovery = self.offline_and_back()
        self.assertIn("NOWE PROBLEMY", problem.body)
        self.assertIn("Korytarz 1p (Budynek B): Offline [krytyczny]", problem.body)
        self.assertIn("Wszystkie alerty: https://ekranis.test/panel/alerty/", problem.body)
        self.assertEqual(recovery.subject, "[Ekranis] Wróciło: Korytarz 1p (Offline)")
        self.assertIn("(trwało 20 min)", recovery.body)


@override_settings(EKRANIS_MAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class MailSettingsPanelTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("admin", email="admin@firma.local", password="x-long-password-1")
        user.groups.add(AuthGroup.objects.get(name="Administratorzy"))
        self.client.force_login(user)
        self.user = user

    def post_settings(self, **overrides):
        data = {"smtp_host": "smtp.firma.local", "smtp_port": 587, "smtp_encryption": "tls",
                "smtp_username": "ekranis", "smtp_password": "", "from_email": "ekranis@firma.local",
                "from_name": "Ekranis", "recipients": "it@firma.local", "quiet_enabled": "on",
                "quiet_from": "22:00", "quiet_to": "06:00"}
        data.update(overrides)
        return self.client.post(reverse("panel:settings-mail"), data)

    def test_save_keeps_password_when_blank(self):
        self.post_settings(smtp_password="tajne")
        self.assertEqual(MailSettings.load().smtp_password, "tajne")
        self.post_settings(smtp_password="")
        self.assertEqual(MailSettings.load().smtp_password, "tajne")
        page = self.client.get(reverse("panel:settings") + "?sekcja=poczta")
        self.assertNotContains(page, "tajne")

    def test_invalid_recipient_rejected(self):
        response = self.post_settings(recipients="it@firma.local\nto-nie-adres")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(MailSettings.load().recipients, "")

    def test_send_test_mail(self):
        self.post_settings()
        response = self.client.post(reverse("panel:settings-mail-test"), {"address": "ja@firma.local"}, follow=True)
        self.assertContains(response, "Wysłano testową wiadomość")
        self.assertEqual(mail.outbox[0].to, ["ja@firma.local"])
        self.assertEqual(mail.outbox[0].from_email, "Ekranis <ekranis@firma.local>")

    def send_test_as(self, language):
        """Wiadomość testowa wysłana przez użytkownika, który wybrał w panelu podany język."""
        UserPreference.objects.create(user=self.user, language=language)
        self.post_settings()
        response = self.client.post(reverse("panel:settings-mail-test"), {"address": "ja@firma.local"}, follow=True)
        self.assertEqual(len(mail.outbox), 1)
        return response, mail.outbox[0]

    @override_settings(LANGUAGE_CODE="en")
    def test_test_mail_in_server_language_english(self):
        response, message = self.send_test_as("pl")
        self.assertContains(response, "Wysłano testową wiadomość")       # panel w języku użytkownika
        self.assertEqual(message.subject, "Test message from the Ekranis panel")
        self.assertIn("If you can see it, the configuration works.", message.body)

    def test_test_mail_in_server_language_polish(self):
        _response, message = self.send_test_as("en")
        self.assertEqual(message.subject, "Testowa wiadomość z panelu Ekranis")
        self.assertIn("Jeśli ją widzisz, konfiguracja działa poprawnie.", message.body)

    def test_test_mail_without_configuration(self):
        response = self.client.post(reverse("panel:settings-mail-test"), {"address": "ja@firma.local"}, follow=True)
        self.assertContains(response, "uzupełnij host SMTP")

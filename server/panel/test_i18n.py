# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import gettext as gnu_gettext
import io
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from ekranis import i18n

from .access import ADMIN_GROUP
from .models import UserPreference


class CatalogTests(SimpleTestCase):
    def test_translations_are_complete(self):
        """Każdy tekst z kodu i szablonów ma tłumaczenie (inaczej: manage.py update_translations i uzupełnić .po)."""
        call_command("update_translations", "--check", stdout=io.StringIO())

    def test_po_roundtrip_and_plural_forms(self):
        entries = [
            i18n.Entry(msgid='Tekst z "cudzysłowem"\ni nową linią', msgstr='Text with "quotes"\nand a new line'),
            i18n.Entry(msgid="%(n)s plik", msgid_plural="%(n)s pliki", msgstr_plural=["%(n)s file", "%(n)s files"]),
            i18n.Entry(msgid="Otwórz", msgctxt="przycisk", msgstr="Open"),
            i18n.Entry(msgid="Bez tłumaczenia"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            po = Path(tmp) / "en" / "LC_MESSAGES" / "django.po"
            i18n.write_po(po, "en", entries)
            header, loaded = i18n.read_po(po)
            self.assertEqual([(e.key, e.msgstr, e.msgstr_plural) for e in loaded],
                             [(e.key, e.msgstr, e.msgstr_plural) for e in entries])
            self.assertIn("nplurals=2", header["Plural-Forms"])
            i18n.compile_dir(tmp)
            with open(po.with_suffix(".mo"), "rb") as handle:
                catalog = gnu_gettext.GNUTranslations(handle)
        self.assertEqual(catalog.gettext('Tekst z "cudzysłowem"\ni nową linią'), 'Text with "quotes"\nand a new line')
        self.assertEqual(catalog.ngettext("%(n)s plik", "%(n)s pliki", 5), "%(n)s files")
        self.assertEqual(catalog.pgettext("przycisk", "Otwórz"), "Open")
        self.assertEqual(catalog.gettext("Bez tłumaczenia"), "Bez tłumaczenia")

    def test_polish_plural_forms(self):
        entry = i18n.Entry(msgid="%(n)s ekran", msgid_plural="%(n)s ekrany",
                           msgstr_plural=["%(n)s ekran", "%(n)s ekrany", "%(n)s ekranów"])
        with tempfile.TemporaryDirectory() as tmp:
            po = Path(tmp) / "pl" / "LC_MESSAGES" / "django.po"
            i18n.write_po(po, "pl", [entry])
            i18n.compile_dir(tmp)
            with open(po.with_suffix(".mo"), "rb") as handle:
                catalog = gnu_gettext.GNUTranslations(handle)
        forms = {n: catalog.ngettext("%(n)s ekran", "%(n)s ekrany", n) for n in (1, 2, 5, 12, 22, 25)}
        self.assertEqual(forms, {1: "%(n)s ekran", 2: "%(n)s ekrany", 5: "%(n)s ekranów", 12: "%(n)s ekranów",
                                 22: "%(n)s ekrany", 25: "%(n)s ekranów"})

    def test_incomplete_polish_plural_is_not_compiled(self):
        """Pusta trzecia forma nie może dać pustego tekstu w panelu: wpis bez kompletu form jest pomijany."""
        entry = i18n.Entry(msgid="%(n)s ekran", msgid_plural="%(n)s ekrany", msgstr_plural=["a", "b", ""])
        self.assertFalse(entry.translated)


class LanguageTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("admin", password="x-very-long-password")
        self.user.groups.add(AuthGroup.objects.get(name=ADMIN_GROUP))

    def test_login_page_default_language(self):
        response = self.client.get(reverse("panel:login"))
        self.assertContains(response, "Zaloguj się")
        self.assertContains(response, '<html lang="pl">')

    def test_login_page_follows_browser_and_cookie(self):
        response = self.client.get(reverse("panel:login"), HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9")
        self.assertContains(response, "Sign in")
        self.assertContains(response, '<html lang="en">')
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "pl"
        response = self.client.get(reverse("panel:login"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(response, "Zaloguj się")

    @override_settings(LANGUAGE_CODE="en")
    def test_server_default_language(self):
        response = self.client.get(reverse("panel:login"))
        self.assertContains(response, "Sign in")

    def test_user_choice_is_saved_and_wins_over_browser(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("panel:language"), {"language": "en", "next": reverse("panel:help")})
        self.assertRedirects(response, reverse("panel:help"), fetch_redirect_response=False)
        self.assertEqual(UserPreference.objects.get(user=self.user).language, "en")
        self.assertEqual(response.cookies[settings.LANGUAGE_COOKIE_NAME].value, "en")
        page = self.client.get(reverse("panel:dashboard"), HTTP_ACCEPT_LANGUAGE="pl")
        self.assertContains(page, "Log out")
        self.assertContains(page, '"session_expired": "Session expired: reload the page"')

    def test_unknown_language_falls_back_to_server_default(self):
        UserPreference.objects.create(user=self.user, language="xx")
        self.client.force_login(self.user)
        page = self.client.get(reverse("panel:dashboard"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(page, "Wyloguj")
        response = self.client.post(reverse("panel:language"), {"language": "de"})
        self.assertRedirects(response, reverse("panel:dashboard"), fetch_redirect_response=False)
        self.assertEqual(UserPreference.objects.get(user=self.user).language, "")

    def test_language_switch_requires_post(self):
        self.assertEqual(self.client.get(reverse("panel:language")).status_code, 405)

    def test_csv_template_in_user_language(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from .views.enroll import parse_csv

        self.client.force_login(self.user)
        polish = self.client.get(reverse("panel:enroll-csv"))
        self.assertIn("wzor-urzadzenia.csv", polish["Content-Disposition"])
        UserPreference.objects.create(user=self.user, language="en")
        english = self.client.get(reverse("panel:enroll-csv"))
        self.assertIn("devices-template.csv", english["Content-Disposition"])
        body = english.content.decode("utf-8-sig")
        self.assertTrue(body.startswith("name;group;rotation"))
        rows = parse_csv(SimpleUploadedFile("t.csv", english.content))
        self.assertEqual([r["name"] for r in rows], ["Reception-TV2", "Hall C"])
        self.assertEqual(rows[0]["rotation"], 90)


class ServerLanguageTests(TestCase):
    """Treści zapisywane w bazie (historia ekranu) są w języku serwera, nie osoby, która kliknęła."""

    def test_event_message_in_server_language(self):
        from django.utils import translation
        from django.utils.translation import gettext_lazy

        from devices.models import Device, Event
        from devices.services import log_event

        device = Device.objects.create(name="TV", serial="s-i18n", status=Device.Status.ACTIVE)
        with translation.override("en"):
            log_event(device, "ip_changed", gettext_lazy("Nowy adres IP: %(ip)s"), ip="10.0.0.5")
        self.assertEqual(Event.objects.get(device=device).message, "Nowy adres IP: 10.0.0.5")
        with override_settings(LANGUAGE_CODE="en"), translation.override("pl"):
            log_event(device, "approved", gettext_lazy("Zaakceptowano w panelu"))
        self.assertEqual(Event.objects.filter(kind="approved").get().message, "Approved in the panel")

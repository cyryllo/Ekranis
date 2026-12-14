# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import re
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from ekranis import __version__

ROOT = Path(settings.BASE_DIR).parent
AGENT_INIT = ROOT / "agent" / "ekranis_agent" / "__init__.py"
CHANGELOG = ROOT / "CHANGELOG.md"


class VersionTests(TestCase):
    def test_semantic_version(self):
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")

    @skipUnless(AGENT_INIT.exists(), "brak kodu agenta obok serwera")
    def test_agent_has_same_version(self):
        agent = re.search(r'__version__ = "(.+)"', AGENT_INIT.read_text(encoding="utf-8")).group(1)
        self.assertEqual(agent, __version__, "serwer i agent mają mieć ten sam numer wersji")

    @skipUnless(CHANGELOG.exists(), "brak CHANGELOG.md (np. w obrazie serwera)")
    def test_changelog_describes_current_version(self):
        self.assertIn(f"## [{__version__}]", CHANGELOG.read_text(encoding="utf-8"))

    def test_version_in_panel(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin", "a@example.com", "x"))
        self.assertContains(self.client.get(reverse("panel:dashboard")), f"Ekranis {__version__}")

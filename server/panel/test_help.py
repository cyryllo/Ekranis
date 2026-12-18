# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import re

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.test import TestCase, override_settings
from django.urls import reverse

from panel.access import OPERATOR_GROUP
from panel.help_topics import HELP_DIR, all_topics
from panel.markdown import render, slugify


class MarkdownTests(TestCase):
    def test_render_subset(self):
        title, body, toc = render(
            "# Tytuł\n\nWstęp z **ważnym** i *kursywą* oraz `kod`.\n\n"
            "## 1. Pierwszy\n\n1. krok\n2. Wybierz:\n   - **Playlistę**;\n   - dni\n3. koniec\n\n"
            "| A | B |\n| --- | --- |\n| x | **y** |\n\n"
            "## Drugi rozdział\n\nTekst\nw dwóch liniach.\n- punkt\n"
        )
        self.assertEqual(title, "Tytuł")
        self.assertEqual(toc, [("1-pierwszy", "1. Pierwszy"), ("drugi-rozdzial", "Drugi rozdział")])
        self.assertIn("<strong>ważnym</strong>", body)
        self.assertIn("<em>kursywą</em>", body)
        self.assertIn("<code>kod</code>", body)
        self.assertIn("<ol><li>krok</li><li>Wybierz:<ul><li><strong>Playlistę</strong>;</li><li>dni</li></ul></li>"
                      "<li>koniec</li></ol>", body)
        self.assertIn("<td><strong>y</strong></td>", body)
        self.assertIn("<p>Tekst w dwóch liniach.</p>\n<ul><li>punkt</li></ul>", body)

    def test_steps_images_callouts_and_links(self):
        _, body, _ = render(
            "### Krok 2. Zapisz zmiany\n\n![Okno zapisu](../static/panel/help/zapis.png)\n\n"
            "> **Wskazówka:** Można cofnąć.\n\nZobacz [Harmonogram](harmonogram.md#priorytety).",
            link_url=lambda u: "/panel/pomoc/" + u.replace(".md", "/"),
            image_url=lambda u: "/static/" + u.rsplit("/", 1)[-1])
        self.assertIn('<h3 id="krok-2-zapisz-zmiany" class="help-step"><span class="help-step-n">2</span>Zapisz zmiany</h3>', body)
        self.assertIn('<figure class="help-shot"><img src="/static/zapis.png" alt="Okno zapisu" loading="lazy">'
                      "<figcaption>Okno zapisu</figcaption></figure>", body)
        self.assertIn('<div class="help-callout help-tip"><b>Wskazówka</b><p>Można cofnąć.</p></div>', body)
        self.assertIn('<a href="/panel/pomoc/harmonogram/#priorytety">Harmonogram</a>', body)
        # Regresja: klasy treści pomocy nie mogą kolidować z klasami panelu (.shot, .step, .preview…)
        for cls in re.findall(r'class="([^"]+)"', body):
            for name in cls.split():
                self.assertTrue(name.startswith("help-"), f"klasa bez przedrostka help-: {name}")

    def test_html_is_escaped_and_unsafe_links_dropped(self):
        _, body, _ = render('<script>alert(1)</script> [zły](javascript:alert(1)) [dobry](https://example.com)')
        self.assertNotIn("<script>", body)
        self.assertIn('<a href="#">zły</a>', body)
        self.assertIn('<a href="https://example.com" target="_blank" rel="noopener">dobry</a>', body)

    def test_slugify_polish(self):
        self.assertEqual(slugify("5. Najczęstsze pytania – źle, łatwo"), "5-najczestsze-pytania-zle-latwo")


class HelpContentTests(TestCase):
    """Każdy temat ma nagłówek, a każdy zrzut ekranu i link do innego tematu istnieje."""

    def test_topics_images_and_links_exist(self):
        import re

        topics = all_topics()
        slugs = {t.slug for t in topics}
        self.assertGreaterEqual(len(topics), 10)
        static_dir = HELP_DIR.parent / "static" / "panel" / "help"
        for topic in topics:
            self.assertTrue(topic.title and topic.summary, topic.slug)
            for image in re.findall(r"!\[[^\]]*\]\(\.\./static/panel/help/([^)]+)\)", topic.body):
                self.assertTrue((static_dir / image).exists(), f"{topic.slug}: brak zrzutu {image}")
            for target in re.findall(r"\]\(([a-z0-9-]+)\.md", topic.body):
                self.assertIn(target, slugs, f"{topic.slug}: link do nieistniejącego tematu {target}")


@override_settings(EKRANIS_SUPPORT_CONTACT="helpdesk wew. 123", EKRANIS_PRODUCT_NAME="Ekranis")
class HelpPageTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("operator", "o@example.com", "x")
        user.groups.add(AuthGroup.objects.get(name=OPERATOR_GROUP))
        self.client.force_login(user)

    def test_tiles_for_operator_hide_admin_topics(self):
        page = self.client.get(reverse("panel:help"))
        self.assertContains(page, "help-tile")
        self.assertContains(page, reverse("panel:help-topic", args=["harmonogram"]))
        self.assertNotContains(page, reverse("panel:help-topic", args=["kopie-zapasowe"]))
        self.assertEqual(self.client.get(reverse("panel:help-topic", args=["kopie-zapasowe"])).status_code, 404)

    def test_topic_page_with_placeholders_and_pager(self):
        page = self.client.get(reverse("panel:help-topic", args=["pierwsze-kroki"]))
        self.assertContains(page, "http://testserver/panel/")
        self.assertNotContains(page, "[ADRES PANELU]")
        self.assertContains(page, 'class="help-step"')
        self.assertContains(page, "/static/panel/help/pulpit.png")
        self.assertContains(page, reverse("panel:help-topic", args=["biblioteka"]))  # następny temat
        faq = self.client.get(reverse("panel:help-topic", args=["pytania"]))
        self.assertContains(faq, "helpdesk wew. 123")

    def test_search(self):
        page = self.client.get(reverse("panel:help"), {"q": "priorytet"})
        self.assertContains(page, "Wyniki dla")
        self.assertContains(page, reverse("panel:help-topic", args=["harmonogram"]) + "#priorytety")
        empty = self.client.get(reverse("panel:help"), {"q": "xyzzyqq"})
        self.assertContains(empty, "Nic nie znaleziono")

    def test_sidebar_has_help_author_and_brand(self):
        page = self.client.get(reverse("panel:dashboard"))
        self.assertContains(page, reverse("panel:help"))
        self.assertContains(page, "Cyryl Sochacki")
        self.assertContains(page, "https://cyryllo.pl")
        self.assertContains(page, "panel/brand/ekranis-mark-dark.svg")
        self.assertContains(page, "<title>Pulpit — Ekranis</title>", html=False)

    def test_login_page_shows_brand_and_author(self):
        self.client.logout()
        page = self.client.get(reverse("panel:login"))
        self.assertContains(page, "Logowanie — Ekranis")
        self.assertContains(page, "Cyryl Sochacki")
        self.assertContains(page, "favicon.svg")


class HelpTranslationTests(TestCase):
    """Wersje językowe pomocy (help/<język>/): te same tematy i kroki, istniejące kotwice i zrzuty (albo polskie)."""

    def _anchors(self, topic):
        import re

        from panel.markdown import slugify

        headings = re.findall(r"^#{2,3} (.+)$", topic.body, flags=re.M)
        anchors = set()
        for heading in headings:
            step = re.match(r"^(?:Krok|Step) \d+\.\s*(.*)$", heading)
            anchors.add(slugify(heading))
            if step:
                anchors.add(slugify(step.group(1)))
        return anchors

    def test_links_with_anchors_point_to_existing_sections(self):
        import re

        for language in ("pl", "en"):
            topics = {t.slug: t for t in all_topics(language)}
            for topic in topics.values():
                for slug, anchor in re.findall(r"\]\(([a-z0-9-]+)\.md#([a-z0-9-]+)\)", topic.body):
                    self.assertIn(anchor, self._anchors(topics[slug]),
                                  f"{language}/{topic.slug}: brak rozdziału #{anchor} w {slug}")

    def test_english_topics_match_polish(self):
        import re

        from panel.help_topics import STATIC_HELP_DIR

        polish = {t.slug: t for t in all_topics("pl")}
        english_dir = HELP_DIR / "en"
        files = [p for p in english_dir.glob("*.md") if p.name != "README.md"]
        self.assertEqual({p.stem for p in files}, set(polish), "każdy temat ma wersję angielską")
        for topic in all_topics("en"):
            self.assertEqual(topic.steps, polish[topic.slug].steps, f"en/{topic.slug}: inna liczba kroków")
            self.assertEqual(topic.admin_only, polish[topic.slug].admin_only, topic.slug)
            self.assertNotIn("Krok ", topic.body, topic.slug)
            for image in re.findall(r"!\[[^\]]*\]\(\.\./\.\./static/panel/help/en/([^)]+)\)", topic.body):
                self.assertTrue((STATIC_HELP_DIR / "en" / image).exists() or (STATIC_HELP_DIR / image).exists(),
                                f"en/{topic.slug}: brak zrzutu {image}")

    def test_english_user_sees_english_help(self):
        from panel.models import UserPreference

        user = get_user_model().objects.create_user("operator-en", "o@example.com", "x")
        user.groups.add(AuthGroup.objects.get(name=OPERATOR_GROUP))
        UserPreference.objects.create(user=user, language="en")
        self.client.force_login(user)
        page = self.client.get(reverse("panel:help-topic", args=["biblioteka"]))
        self.assertContains(page, "<h1")
        self.assertContains(page, "Media library")
        self.assertContains(page, 'class="help-step"')
        self.assertNotContains(page, "Biblioteka mediów")


class HelpLinkTests(TestCase):
    """Podpowiedzi „?” w szablonach: każdy wskazany rozdział istnieje po polsku i ma odpowiednik w tłumaczeniu."""

    TAG = re.compile(r'\{% help_link "([\w-]+)"(?: "([\w-]+)")? %\}')

    def usages(self):
        templates = HELP_DIR.parent / "templates" / "panel"
        return {m.groups() for p in templates.glob("*.html") for m in self.TAG.finditer(p.read_text(encoding="utf-8"))}

    def test_every_link_points_to_a_section(self):
        from django.utils import translation

        from panel.help_topics import section_link
        from panel.markdown import headings

        usages = self.usages()
        self.assertGreater(len(usages), 10)
        for slug, section in usages:
            with self.subTest(slug=slug, section=section):
                source = (HELP_DIR / f"{slug}.md").read_text(encoding="utf-8")
                translated = (HELP_DIR / "en" / f"{slug}.md").read_text(encoding="utf-8")
                pl_anchors = [a for a, _ in headings(source)]
                if section:
                    self.assertIn(section, pl_anchors)
                self.assertEqual(len(pl_anchors), len(headings(translated)), "inna liczba nagłówków w tłumaczeniu")
                with translation.override("pl"):
                    url, _ = section_link(slug, section)
                    self.assertTrue(url.endswith(f"#{section}") if section else "#" not in url)
                with translation.override("en"):
                    url_en, title_en = section_link(slug, section)
                    self.assertEqual(url_en.split("#")[0], url.split("#")[0])
                    if section:
                        self.assertIn(url_en.split("#")[1], [a for a, _ in headings(translated)])

    def test_rendered_in_panel(self):
        from panel.access import ADMIN_GROUP

        admin = get_user_model().objects.create_user("adm", password="x-very-long-password")
        admin.groups.add(AuthGroup.objects.get(name=ADMIN_GROUP))
        self.client.force_login(admin)
        page = self.client.get(reverse("panel:schedule-new"))
        self.assertContains(page, 'class="help-q" href="/panel/pomoc/harmonogram/#priorytety"')
        self.assertContains(page, 'target="_blank"')

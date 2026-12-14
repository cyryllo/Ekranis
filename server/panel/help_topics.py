# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Tematy pomocy: pliki Markdown w panel/help/ z nagłówkiem, np.

    ---
    tytul: Biblioteka mediów
    opis: Wgrywanie filmów i obrazów, foldery, podgląd, daty ważności.
    ikona: image
    dla: wszyscy            (albo: admin)
    kolejnosc: 20
    ---
    # Biblioteka mediów
    ...

Zrzuty ekranu leżą w panel/static/panel/help/ i są podpinane jako ![Podpis](../static/panel/help/plik.png),
więc ten sam plik czyta się też poprawnie w repozytorium (GitHub).
"""

import re
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse

from .markdown import plain, render

HELP_DIR = Path(__file__).resolve().parent / "help"
IMAGE_RE = re.compile(r"^(?:\.\./static/panel/help/)?([a-z0-9][a-z0-9-]*\.(?:png|jpg|webp))$")
TOPIC_LINK_RE = re.compile(r"^([a-z0-9-]+)\.md(#[a-z0-9-]+)?$")


@dataclass
class Topic:
    slug: str
    title: str
    summary: str
    icon: str
    admin_only: bool
    order: int
    body: str

    @property
    def steps(self):
        return len(re.findall(r"^### Krok \d+\.", self.body, flags=re.M))


def _parse(path):
    text = path.read_text(encoding="utf-8")
    meta = {}
    if text.startswith("---"):
        header, _, text = text[3:].partition("\n---")
        for line in header.strip().splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
        text = text.lstrip("\n")
    return Topic(slug=path.stem, title=meta.get("tytul", path.stem), summary=meta.get("opis", ""),
                 icon=meta.get("ikona", "file"), admin_only=meta.get("dla", "wszyscy") == "admin",
                 order=int(meta.get("kolejnosc", 100)), body=text)


def all_topics():
    return sorted((_parse(p) for p in HELP_DIR.glob("*.md") if p.name != "README.md"), key=lambda t: (t.order, t.slug))


def visible_topics(is_admin):
    return [t for t in all_topics() if is_admin or not t.admin_only]


def fill_placeholders(text, request):
    panel_url = request.build_absolute_uri(reverse("panel:dashboard"))
    contact = settings.EKRANIS_SUPPORT_CONTACT or "dział IT"
    return text.replace("[ADRES PANELU]", panel_url).replace("[KONTAKT DO IT]", contact)


def _image_url(url):
    m = IMAGE_RE.match(url)
    return static(f"panel/help/{m.group(1)}") if m else "#"


def _link_url(url):
    m = TOPIC_LINK_RE.match(url)
    if not m:
        return url
    return reverse("panel:help-topic", args=[m.group(1)]) + (m.group(2) or "")


def render_topic(topic, request):
    return render(fill_placeholders(topic.body, request), link_url=_link_url, image_url=_image_url)


def search(query, topics, limit=30):
    """Wyszukiwanie w rozdziałach (## …) tematów. Zwraca [(temat, tytuł rozdziału, kotwica, fragment)]."""
    from .markdown import slugify

    words = [w for w in query.lower().split() if len(w) > 1]
    if not words:
        return []
    results = []
    for topic in topics:
        sections = re.split(r"^## ", topic.body, flags=re.M)
        for index, section in enumerate(sections):
            heading, _, content = section.partition("\n")
            if index == 0:
                heading, content = topic.title, section
            text = " ".join(plain(content).split())
            haystack = f"{heading} {text}".lower()
            if all(w in haystack for w in words):
                pos = max(text.lower().find(words[0]), 0)
                start = max(pos - 80, 0)
                snippet = ("…" if start else "") + text[start:start + 220] + ("…" if start + 220 < len(text) else "")
                anchor = "" if index == 0 else slugify(heading.strip())
                results.append((topic, heading.strip(), anchor, snippet))
    return results[:limit]

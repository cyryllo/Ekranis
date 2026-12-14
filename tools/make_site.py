# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Strona WWW projektu (GitHub Pages) po polsku i po angielsku: opis z README, instrukcja użytkownika z pomocy panelu,
instalacja z docs/.

Jedno źródło tekstów: tematy pomocy (server/panel/help/*.md, help/en/), zrzuty (server/panel/static/panel/help/),
README.md i README.en.md (sekcje z opisem, schematem i wymaganiami) oraz docs/*.md i docs/en/*.md. Wersja polska
w katalogu głównym, angielska w en/. Style pomocy kopiowane z panel.css, więc instrukcja wygląda jak w panelu.
Bez dodatkowych zależności (Django z serwera, własny renderer Markdown).

    server/.venv/Scripts/python tools/make_site.py            # wynik w _site/
    server/.venv/Scripts/python tools/make_site.py --out DIR

Podgląd: python -m http.server -d _site 8000, potem http://127.0.0.1:8000/
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "server"
SITE_SRC = Path(__file__).resolve().parent / "site"
PANEL_STATIC = SERVER / "panel" / "static" / "panel"
REPO_URL = "https://github.com/cyryllo/Ekranis"
SITE_URL = "https://cyryllo.github.io/Ekranis/"

# Języki strony. Dokumenty dla administratora: plik w docs/ → strona (ta sama kolejność w obu językach,
# bo po niej przełącznik języka łączy odpowiedniki).
LANGS = {
    "pl": {
        "prefix": "",
        "guide": "instrukcja",
        "docs": "administracja",
        "readme": "README.md",
        "sections": ("Co potrafi", "Jak to działa", "Wymagania"),
        "shots": "zrzuty/",
        "admin_docs": [
            ("serwer-instalacja.md", "instalacja-serwera", "Instalacja serwera",
             "Docker, certyfikat HTTPS (reverse proxy albo wewnętrzne CA), NFS, zapora, kopie zapasowe, "
             "odtwarzanie i aktualizacje.", "sliders"),
            ("test-na-pi.md", "instalacja-ekranu", "Instalacja ekranu (Raspberry Pi)",
             "Armbian na Raspberry Pi, skrypt instalacyjny z panelu, lista kontrolna, aktualizacja i wycofanie ekranu.",
             "monitor"),
            ("rozwoj.md", "dla-programistow", "Dla programistów",
             "Budowa obrazu z kodu, testy, tłumaczenia, zrzuty ekranu, strona projektu i wydania.", "layers"),
        ],
        "gallery": [
            ("biblioteka.png", "Biblioteka mediów: wgrywanie plików i prezentacji"),
            ("playlista.png", "Playlista: kolejność i czas wyświetlania"),
            ("harmonogram.png", "Harmonogram tygodnia dla grupy ekranów"),
            ("urzadzenie.png", "Ekran: co gra teraz, zrzut, stan i polecenia"),
        ],
        "placeholders": {
            "[ADRES PANELU]": "adres podany przez administratora (np. https://ekranis.firma.local/panel/)",
            "[KONTAKT DO IT]": "dział IT (kontakt podaje administrator)",
        },
        "s": {
            "lang_name": "Polski", "other": "English", "other_lang": "en",
            "home_title": "Ekranis: ekrany informacyjne pod jedną kontrolą",
            "description": "Ekranis: darmowy system do zarządzania ekranami informacyjnymi (digital signage) na "
                           "Raspberry Pi. Panel WWW, playlisty, harmonogram, monitoring.",
            "skip": "Przejdź do treści", "menu": "Menu", "start": "Start", "guide": "Instrukcja",
            "install": "Instalacja", "footer_text": "Darmowy system do zarządzania ekranami informacyjnymi.",
            "footer": "Stopka", "user_guide": "Instrukcja użytkownika", "source_code": "Kod źródłowy (GitHub)",
            "changelog": "Dziennik zmian",
            "hero_title": "Ekrany informacyjne pod jedną kontrolą",
            "hero_lead": [
                "Ekranis to darmowy system do zarządzania ekranami informacyjnymi (digital signage) w firmie, szkole "
                "czy urzędzie. Z jednego panelu w przeglądarce wgrywasz filmy, obrazy i prezentacje, układasz je "
                "w playlisty, planujesz, co i kiedy ma grać na których ekranach, i widzisz, czy każdy ekran działa.",
                "Ekranami są tanie komputery Raspberry Pi z Armbianem podłączone do telewizorów albo monitorów. "
                "Całość działa w Twojej sieci, bez chmury, abonamentu i kont w zewnętrznych usługach.",
            ],
            "server_install": "Instalacja serwera", "code_on_github": "Kod na GitHubie",
            "hero_note": "Wolne oprogramowanie na licencji AGPL-3.0 · panel po polsku i po angielsku · "
                         "wersja przed wydaniem 1.0",
            "hero_alt": "Pulpit: stan wszystkich ekranów ze zrzutem tego, co pokazują",
            "features": "Co potrafi", "looks": "Jak wygląda", "how": "Jak to działa",
            "flow_label": "Schemat: panel, serwer, ekran",
            "flow": [("Przeglądarka", "panel WWW"), ("Serwer", "Linux + Docker: panel i API, konwersje, PostgreSQL"),
                     ("Ekran", "Raspberry Pi z Armbianem: agent, lokalna kopia plików, mpv"),
                     ("Telewizor", "albo monitor")],
            "guide_note": "Te same instrukcje są w panelu pod „Pomoc”. Krok po kroku, ze zrzutami ekranu.",
            "all_topics": "Wszystkie tematy", "requirements": "Wymagania",
            "guide_description": "Instrukcja użytkownika Ekranis: biblioteka mediów, prezentacje, playlisty, "
                                 "harmonogram, ekrany, grupy, alerty, kopie zapasowe.",
            "guide_intro": "Te same teksty są w panelu pod „Pomoc” (lewy dolny róg). Zrzuty ekranu pochodzą "
                           "z panelu z przykładowymi danymi.",
            "search_placeholder": "Szukaj w instrukcji, np. harmonogram", "search_short": "Szukaj w instrukcji",
            "results": "Wyniki", "nothing": "Nic nie znaleziono.", "everyday": "Codzienna praca",
            "administration": "Administracja", "for_admins": "dla administratorów", "steps": "kroki",
            "in_topic": "W tym temacie", "contents": "Spis treści", "documents": "Dokumenty",
            "other_topics": "Inne tematy", "source": "Źródło", "guide_suffix": "Instrukcja",
        },
    },
    "en": {
        "prefix": "en/",
        "guide": "guide",
        "docs": "docs",
        "readme": "README.en.md",
        "sections": ("What it does", "How it works", "Requirements"),
        "shots": "zrzuty/en/",
        "admin_docs": [
            ("en/server-installation.md", "server-installation", "Server installation",
             "Docker, HTTPS certificate (reverse proxy or internal CA), NFS, firewall, backups, restore and updates.",
             "sliders"),
            ("en/screen-installation.md", "screen-installation", "Screen installation (Raspberry Pi)",
             "Armbian on Raspberry Pi, installation script from the panel, checklist, updating and retiring a screen.",
             "monitor"),
            ("en/development.md", "development", "For developers",
             "Building the image from source, tests, translations, screenshots, the project site and releases.",
             "layers"),
        ],
        "gallery": [
            ("biblioteka.png", "Media library: uploading files and presentations"),
            ("playlista.png", "Playlist: order and display time"),
            ("harmonogram.png", "Weekly schedule for a group of screens"),
            ("urzadzenie.png", "A screen: what plays now, screenshot, state and commands"),
        ],
        "placeholders": {
            "[ADRES PANELU]": "the address given by your administrator (e.g. https://ekranis.example.local/panel/)",
            "[KONTAKT DO IT]": "the IT department (your administrator gives the contact)",
        },
        "s": {
            "lang_name": "English", "other": "Polski", "other_lang": "pl",
            "home_title": "Ekranis: information screens under one control",
            "description": "Ekranis: free digital signage system for Raspberry Pi screens. Web panel, playlists, "
                           "schedule, monitoring.",
            "skip": "Skip to content", "menu": "Menu", "start": "Home", "guide": "Guide",
            "install": "Installation", "footer_text": "Free system for managing information screens.",
            "footer": "Footer", "user_guide": "User guide", "source_code": "Source code (GitHub)",
            "changelog": "Changelog (Polish)",
            "hero_title": "Information screens under one control",
            "hero_lead": [
                "Ekranis is a free digital signage system for a company, school or office. From one web panel you "
                "upload videos, pictures and presentations, arrange them in playlists, plan what plays on which "
                "screens and when, and see whether every screen works.",
                "The screens are cheap Raspberry Pi computers with Armbian connected to TVs or monitors. Everything "
                "runs in your own network, without a cloud, subscription or accounts in external services.",
            ],
            "server_install": "Server installation", "code_on_github": "Code on GitHub",
            "hero_note": "Free software under AGPL-3.0 · panel in English and Polish · pre-1.0 version",
            "hero_alt": "Dashboard: the state of all screens with a screenshot of what they show",
            "features": "What it does", "looks": "What it looks like", "how": "How it works",
            "flow_label": "Diagram: panel, server, screen",
            "flow": [("Browser", "web panel"), ("Server", "Linux + Docker: panel and API, conversions, PostgreSQL"),
                     ("Screen", "Raspberry Pi with Armbian: agent, local copy of files, mpv"),
                     ("TV", "or monitor")],
            "guide_note": "The same guides are in the panel under Help. Step by step, with screenshots.",
            "all_topics": "All topics", "requirements": "Requirements",
            "guide_description": "Ekranis user guide: media library, presentations, playlists, schedule, screens, "
                                 "groups, alerts, backups.",
            "guide_intro": "The same texts are in the panel under Help (bottom left corner). The screenshots come "
                           "from the panel with sample data.",
            "search_placeholder": "Search the guide, e.g. schedule", "search_short": "Search the guide",
            "results": "Results", "nothing": "Nothing found.", "everyday": "Everyday work",
            "administration": "Administration", "for_admins": "for administrators", "steps": "steps",
            "in_topic": "In this topic", "contents": "Contents", "documents": "Documents",
            "other_topics": "Other topics", "source": "Source", "guide_suffix": "Guide",
        },
    },
}


def setup_django():
    sys.path.insert(0, str(SERVER))
    import django
    from django.conf import settings

    settings.configure(
        USE_I18N=False,
        STATIC_URL="/static/",
        INSTALLED_APPS=[],
        TEMPLATES=[{"BACKEND": "django.template.backends.django.DjangoTemplates",
                    "DIRS": [str(SITE_SRC), str(SERVER / "panel" / "templates")]}],
    )
    django.setup()


def readme_sections(name):
    """Sekcje README (## Tytuł → treść)."""
    text = (ROOT / name).read_text(encoding="utf-8")
    parts = re.split(r"^## ", text, flags=re.M)
    return {p.partition("\n")[0].strip(): p.partition("\n")[2] for p in parts[1:]}


def site_pages():
    """Pliki z repozytorium, które mają swoją stronę: ścieżka w repozytorium → ścieżka od katalogu głównego strony."""
    pages = {}
    for cfg in LANGS.values():
        for src, slug, *_ in cfg["admin_docs"]:
            pages[f"docs/{src}"] = f"{cfg['prefix']}{cfg['docs']}/{slug}.html"
    return pages


def repo_link(base):
    """Link względny z pliku w repozytorium (base = katalog pliku) → strona albo GitHub."""
    pages = site_pages()

    def link(url, root):
        path, _, anchor = url.partition("#")
        target = (base / path).resolve()
        try:
            rel = target.relative_to(ROOT).as_posix()
        except ValueError:
            return url
        suffix = f"#{anchor}" if anchor else ""
        if rel in pages:
            return root + pages[rel] + suffix
        for lang, cfg in LANGS.items():
            folder = "server/panel/help/" + ("" if lang == "pl" else f"{lang}/")
            if rel.startswith(folder) and rel.endswith(".md") and "/" not in rel[len(folder):]:
                name = Path(rel).stem
                page = "index.html" if name == "README" else f"{name}.html"
                return f"{root}{cfg['prefix']}{cfg['guide']}/{page}{suffix}"
        kind = "tree" if target.is_dir() else "blob"
        return f"{REPO_URL}/{kind}/main/{rel}{suffix}"

    return link


def build(out):
    if out.exists():
        shutil.rmtree(out)
    assets = out / "assets"
    (assets / "help").mkdir(parents=True)

    # Zasoby wspólne dla obu języków: czcionki, znak, zrzuty.
    shutil.copytree(PANEL_STATIC / "fonts", assets / "fonts")
    shutil.copytree(PANEL_STATIC / "brand", assets / "brand")
    from panel import help_topics

    shutil.copytree(help_topics.STATIC_HELP_DIR, assets / "help", dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("*.md", "*.txt"))
    shutil.copytree(ROOT / "docs" / "zrzuty", assets / "zrzuty")
    (assets / "site.css").write_text(site_css(), encoding="utf-8", newline="\n")
    (out / ".nojekyll").write_text("", encoding="utf-8")

    counts = {lang: build_language(out, lang) for lang in LANGS}
    return counts


def build_language(out, lang):
    from django.template.loader import render_to_string

    from panel import help_topics
    from panel.markdown import plain, render, slugify

    cfg = LANGS[lang]
    other = LANGS[cfg["s"]["other_lang"]]
    home = out / cfg["prefix"] if cfg["prefix"] else out
    (home / cfg["guide"]).mkdir(parents=True, exist_ok=True)
    (home / cfg["docs"]).mkdir(parents=True, exist_ok=True)

    topics = help_topics.all_topics(lang)
    assert topics, "brak tematów pomocy"
    common = {"repo_url": REPO_URL, "admin_docs": cfg["admin_docs"], "s": cfg["s"], "lang": lang,
              "guide": cfg["guide"], "docs": cfg["docs"]}

    def write(rel, template, alt, **context):
        """rel: ścieżka od katalogu języka; alt: odpowiednik w drugim języku (od katalogu głównego strony)."""
        full = cfg["prefix"] + rel
        root = "../" * full.count("/")
        home_url = root + cfg["prefix"]
        html = render_to_string(template, {**common, **context, "root": root, "home": home_url,
                                           "alt_url": root + alt})
        (out / full).write_text(html, encoding="utf-8", newline="\n")

    def help_image(url, root):
        m = help_topics.IMAGE_RE.match(url)
        if not m:
            return "#"
        name = m.group(1)
        if "/" in name and not (help_topics.STATIC_HELP_DIR / name).is_file():
            name = name.rsplit("/", 1)[-1]  # brak zrzutu w tym języku: polski, jak w panelu
        return f"{root}assets/help/{name}"

    def topic_link(url):
        m = help_topics.TOPIC_LINK_RE.match(url)
        if m:
            return f"{m.group(1)}.html" + (m.group(2) or "")
        base = help_topics.HELP_DIR / ("" if lang == "pl" else lang)
        return repo_link(base)(url, "../" * (cfg["prefix"] + cfg["guide"] + "/x").count("/"))

    def fill(text):
        for key, value in cfg["placeholders"].items():
            text = text.replace(key, value)
        return text

    def other_guide(page):
        return f"{other['prefix']}{other['guide']}/{page}"

    # Instrukcja: tematy.
    search_index = []
    image_root = "../" * (cfg["prefix"] + cfg["guide"] + "/x").count("/")
    for index, topic in enumerate(topics):
        _, body, toc = render(fill(topic.body), link_url=topic_link, image_url=lambda u: help_image(u, image_root))
        prev_topic = topics[index - 1] if index else None
        next_topic = topics[index + 1] if index + 1 < len(topics) else None
        write(f"{cfg['guide']}/{topic.slug}.html", "topic.html", other_guide(f"{topic.slug}.html"),
              topic=topic, body=body, toc=toc, prev=prev_topic, next=next_topic, section="guide",
              title=f"{topic.title} · {cfg['s']['guide_suffix']}")
        for number, part in enumerate(re.split(r"^## ", topic.body, flags=re.M)):
            heading, _, content = part.partition("\n")
            if number == 0:
                heading, content = topic.title, part
            search_index.append({
                "t": topic.title, "h": heading.strip(), "u": f"{topic.slug}.html"
                + ("" if number == 0 else "#" + slugify(heading.strip())),
                "x": " ".join(re.sub(r"(?<!\S)-{3,}(?!\S)", " ", plain(fill(content))).split()),
            })
    write(f"{cfg['guide']}/index.html", "help_index.html", other_guide("index.html"),
          title=cfg["s"]["user_guide"], everyday=[t for t in topics if not t.admin_only],
          admin=[t for t in topics if t.admin_only], search_index=search_index, section="guide")

    # Dla administratora: dokumenty z docs/.
    for number, (src, slug, title, summary, _icon) in enumerate(cfg["admin_docs"]):
        path = ROOT / "docs" / src
        md = path.read_text(encoding="utf-8")
        docs_root = "../" * (cfg["prefix"] + cfg["docs"] + "/x").count("/")
        _, body, toc = render(md, link_url=lambda u: repo_link(path.parent)(u, docs_root))
        other_slug = other["admin_docs"][number][1]
        write(f"{cfg['docs']}/{slug}.html", "doc.html", f"{other['prefix']}{other['docs']}/{other_slug}.html",
              title=title, summary=summary, body=body, toc=toc, source=f"{REPO_URL}/blob/main/docs/{src}",
              section="docs")

    # Strona główna: sekcje z README.
    sections = readme_sections(cfg["readme"])
    readme_link = repo_link(ROOT)
    home_root = "../" * cfg["prefix"].count("/")
    features_name, how_name, requirements_name = cfg["sections"]

    def readme_html(name, cut=None):
        text = sections[name]
        if cut:
            text = text.split(cut, 1)[0]
        text = re.sub(r"```mermaid.*?```\s*", "", text, flags=re.S)
        _, html, _ = render(text, link_url=lambda u: readme_link(u, home_root))
        return html

    write("index.html", "index.html", f"{other['prefix']}index.html", title=cfg["s"]["home_title"],
          features=readme_html(features_name, cut="<table>"), how=readme_html(how_name),
          requirements=readme_html(requirements_name), gallery=cfg["gallery"], shots=cfg["shots"],
          topics=topics[:6], site_url=SITE_URL, section="start")
    return len(topics)


def site_css():
    """Style strony: zmienne, czcionki i style pomocy z panel.css + własne (tools/site/site.css)."""
    panel = (PANEL_STATIC / "panel.css").read_text(encoding="utf-8")
    picked = [m.group(0) for m in re.finditer(r"^@font-face\{.*?\}$", panel, flags=re.M)]
    picked.append(re.search(r"^:root\{.*?\}", panel, flags=re.M | re.S).group(0))
    picked += [line for line in panel.splitlines()
               if line.startswith((".help-", "section + section > .help-group", "@media (max-width:700px){.help-"))]
    header = "/* SPDX-FileCopyrightText: 2026 Cyryl Sochacki */\n/* SPDX-License-Identifier: AGPL-3.0-only */\n"
    own = (SITE_SRC / "site.css").read_text(encoding="utf-8")
    own = own.split("*/", 2)[-1] if own.startswith("/* SPDX") else own
    return header + "/* Z panel.css (tools/make_site.py) */\n" + "\n".join(picked) + "\n\n" + own.lstrip()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=ROOT / "_site")
    args = parser.parse_args()
    setup_django()
    counts = build(args.out.resolve())
    files = sum(1 for p in args.out.rglob("*") if p.is_file())
    topics = ", ".join(f"{lang}: {count}" for lang, count in counts.items())
    print(f"Strona gotowa: {args.out} (tematów instrukcji {topics}; plików: {files})")


if __name__ == "__main__":
    main()

# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Strona WWW projektu (GitHub Pages): opis z README, instrukcja użytkownika z pomocy panelu, instalacja z docs/.

Jedno źródło tekstów: tematy pomocy (server/panel/help/*.md), zrzuty (server/panel/static/panel/help/),
README.md (sekcje „Co potrafi”, „Jak to działa”, „Wymagania”) i docs/*.md. Style pomocy kopiowane z panel.css,
więc instrukcja wygląda jak w panelu. Bez dodatkowych zależności (Django z serwera, własny renderer Markdown).

    server/.venv/Scripts/python tools/make_site.py            # wynik w _site/
    server/.venv/Scripts/python tools/make_site.py --out DIR

Podgląd: python -m http.server -d _site 8000, potem http://127.0.0.1:8000/
"""

import argparse
import json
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

# Dokumenty dla administratora: plik w docs/ → strona.
ADMIN_DOCS = [
    ("serwer-instalacja.md", "instalacja-serwera", "Instalacja serwera",
     "Docker, certyfikaty HTTPS, NFS, zapora, kopie zapasowe, odtwarzanie i aktualizacje.", "sliders"),
    ("test-na-pi.md", "instalacja-ekranu", "Instalacja ekranu (Raspberry Pi)",
     "Armbian na Raspberry Pi, skrypt instalacyjny z panelu, lista kontrolna, aktualizacja i wycofanie ekranu.",
     "monitor"),
    ("rozwoj.md", "dla-programistow", "Dla programistów",
     "Budowa obrazu z kodu, testy, tłumaczenia, zrzuty ekranu, strona projektu i wydania.", "layers"),
]
GALLERY = [
    ("biblioteka.png", "Biblioteka mediów: wgrywanie plików i prezentacji"),
    ("playlista.png", "Playlista: kolejność i czas wyświetlania"),
    ("harmonogram.png", "Harmonogram tygodnia dla grupy ekranów"),
    ("urzadzenie.png", "Ekran: co gra teraz, zrzut, stan i polecenia"),
]
PLACEHOLDERS = {
    "[ADRES PANELU]": "adres podany przez administratora (np. https://ekranis.firma.local/panel/)",
    "[KONTAKT DO IT]": "dział IT (kontakt podaje administrator)",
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


def readme_sections():
    """Sekcje README.md (## Tytuł → treść)."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    parts = re.split(r"^## ", text, flags=re.M)
    return {p.partition("\n")[0].strip(): p.partition("\n")[2] for p in parts[1:]}


def repo_link(base):
    """Link względny z pliku w repozytorium (base = katalog pliku) → strona albo GitHub."""
    pages = {f"docs/{src}": f"administracja/{slug}.html" for src, slug, *_ in ADMIN_DOCS}

    def link(url, root):
        path, _, anchor = url.partition("#")
        target = (base / path).resolve()
        try:
            rel = target.relative_to(ROOT).as_posix()
        except ValueError:
            return url
        if rel in pages:
            return root + pages[rel] + (f"#{anchor}" if anchor else "")
        if rel.startswith("server/panel/help/") and rel.endswith(".md") and rel.count("/") == 3:
            name = Path(rel).stem
            return root + ("instrukcja/" if name == "README" else f"instrukcja/{name}.html")
        kind = "tree" if target.is_dir() else "blob"
        return f"{REPO_URL}/{kind}/main/{rel}" + (f"#{anchor}" if anchor else "")

    return link


def build(out):
    from django.template.loader import render_to_string

    from panel import help_topics
    from panel.markdown import plain, render, slugify

    if out.exists():
        shutil.rmtree(out)
    assets = out / "assets"
    (assets / "help").mkdir(parents=True)
    (out / "instrukcja").mkdir()
    (out / "administracja").mkdir()

    # Zasoby: czcionki, znak, zrzuty (tylko polskie: strona na razie po polsku).
    shutil.copytree(PANEL_STATIC / "fonts", assets / "fonts")
    shutil.copytree(PANEL_STATIC / "brand", assets / "brand")
    for png in help_topics.STATIC_HELP_DIR.glob("*.png"):
        shutil.copy2(png, assets / "help" / png.name)
    shutil.copytree(ROOT / "docs" / "zrzuty", assets / "zrzuty", ignore=shutil.ignore_patterns("en"))
    (assets / "site.css").write_text(site_css(), encoding="utf-8", newline="\n")
    (out / ".nojekyll").write_text("", encoding="utf-8")

    topics = help_topics.all_topics("pl")
    order = [t.slug for t in topics]
    common = {"repo_url": REPO_URL, "admin_docs": ADMIN_DOCS}

    def write(rel, template, **context):
        root = "../" * rel.count("/")
        html = render_to_string(template, {**common, **context, "root": root})
        (out / rel).write_text(html, encoding="utf-8", newline="\n")

    def help_image(url, root):
        m = help_topics.IMAGE_RE.match(url)
        if not m:
            return "#"
        name = m.group(1).rsplit("/", 1)[-1]
        return f"{root}assets/help/{name}"

    def topic_link(url):
        m = help_topics.TOPIC_LINK_RE.match(url)
        if m:
            return f"{m.group(1)}.html" + (m.group(2) or "")
        return repo_link(help_topics.HELP_DIR)(url, "../")

    def fill(text):
        for key, value in PLACEHOLDERS.items():
            text = text.replace(key, value)
        return text

    # Instrukcja: tematy.
    search_index = []
    for index, topic in enumerate(topics):
        _, body, toc = render(fill(topic.body), link_url=topic_link, image_url=lambda u: help_image(u, "../"))
        prev_topic = topics[index - 1] if index else None
        next_topic = topics[index + 1] if index + 1 < len(topics) else None
        write(f"instrukcja/{topic.slug}.html", "topic.html", topic=topic, body=body, toc=toc,
              prev=prev_topic, next=next_topic, section="instrukcja",
              title=f"{topic.title} · Instrukcja")
        for number, part in enumerate(re.split(r"^## ", topic.body, flags=re.M)):
            heading, _, content = part.partition("\n")
            if number == 0:
                heading, content = topic.title, part
            search_index.append({
                "t": topic.title, "h": heading.strip(), "u": f"{topic.slug}.html"
                + ("" if number == 0 else "#" + slugify(heading.strip())),
                "x": " ".join(re.sub(r"(?<!\S)-{3,}(?!\S)", " ", plain(fill(content))).split()),
            })
    assert order, "brak tematów pomocy"
    write("instrukcja/index.html", "help_index.html", title="Instrukcja użytkownika",
          everyday=[t for t in topics if not t.admin_only], admin=[t for t in topics if t.admin_only],
          search_index=search_index, section="instrukcja")

    # Dla administratora: dokumenty z docs/.
    docs_link = repo_link(ROOT / "docs")
    for src, slug, title, summary, _icon in ADMIN_DOCS:
        md = (ROOT / "docs" / src).read_text(encoding="utf-8")
        _, body, toc = render(md, link_url=lambda u: docs_link(u, "../"))
        write(f"administracja/{slug}.html", "doc.html", title=title, summary=summary, body=body, toc=toc,
              source=f"{REPO_URL}/blob/main/docs/{src}", section="administracja")

    # Strona główna: sekcje z README.
    sections = readme_sections()
    readme_link = repo_link(ROOT)

    def readme_html(name, cut=None):
        text = sections[name]
        if cut:
            text = text.split(cut, 1)[0]
        text = re.sub(r"```mermaid.*?```\s*", "", text, flags=re.S)
        _, html, _ = render(text, link_url=lambda u: readme_link(u, ""))
        return html

    write("index.html", "index.html", title="Ekranis: ekrany informacyjne pod jedną kontrolą",
          features=readme_html("Co potrafi", cut="<table>"), how=readme_html("Jak to działa"),
          requirements=readme_html("Wymagania"), gallery=GALLERY, topics=topics[:6],
          site_url=SITE_URL, section="start")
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
    count = build(args.out.resolve())
    files = sum(1 for p in args.out.rglob("*") if p.is_file())
    print(f"Strona gotowa: {args.out} (tematów instrukcji: {count}, plików: {files})")


if __name__ == "__main__":
    main()
